"""15장 실습: 구글 독감 트렌드가 실패한 자리에서 ARGO가 바꾼 세 가지를 직접 해 보기 (미국 독감, 2014~2019).

  독감 현재 예측: 검색만(독감 트렌드식) / 공식 자료만 / 공식 자료 + 검색(ARGO식)을 매주 표본 밖에서 견준다
  바꾼 세 가지: (1) 후보를 작게 두고 매주 다시 고른다(LASSO, 2년 창)  (2) 공식 자료의 과거 값을 함께 쓴다
                (3) 매주 '지난주까지의 자료로 이번 주를 맞혔나'를 기록한다

사용:
  python ch15_flu_argo.py --pull      # 공식 자료(CDC ILINet, Delphi Epidata API, 키 없음) + 검색어 18개를 하나씩 혼자 받기
  python ch15_flu_argo.py             # 분석
옵션: --window 104 (재적합 창, 주)  --test-start 2016-10-01  --lag 1 (공식 자료가 몇 주 늦게 나오나)  --pause 8
준거: CDC ILINet 전국 가중 독감 유사 질환 비율(wILI, %). Delphi Epidata fluview 엔드포인트에서 받는다.
"""
import argparse, os, sys, time, re, glob, json, datetime as dt
import numpy as np
import pandas as pd

TF_A = "2014-10-05 2019-09-28"          # 5년 안: 구글이 주별로 준다. 코로나 전 다섯 철
TERMS_A = ["flu", "influenza", "flu symptoms", "fever", "cough", "sore throat", "body aches", "chills",
           "tamiflu", "flu treatment", "influenza a", "influenza b", "how long does the flu last",
           "flu contagious", "flu incubation period", "flu vs cold", "flu shot", "flu vaccine"]
#  'flu shot', 'flu vaccine' 은 10월 접종 홍보에 오르는 말이다. 일부러 넣었다: 다시 고르는 절차가 이 말을 떨어뜨리는지 본다


def safe_error(e):
    s = str(e); s = re.sub(r"key=[^&\s]+", "key=***", s); return re.sub(r"https?://\S+", "<url>", s)


# ---------------------------------------------------------------- 공식 자료 (Delphi Epidata, 키 없음)
def epiweek_start(ew):
    """MMWR 주(YYYYWW)의 시작 일요일. 1주는 1월 4일이 든 주."""
    y, w = divmod(int(ew), 100)
    jan4 = dt.date(y, 1, 4); start1 = jan4 - dt.timedelta(days=(jan4.weekday() + 1) % 7)
    return pd.Timestamp(start1 + dt.timedelta(weeks=w - 1))


def pull_ili(data):
    import requests
    url = "https://api.delphi.cmu.edu/epidata/fluview/"
    r = requests.get(url, params=dict(regions="nat", epiweeks="201401-202052"), timeout=60)
    j = r.json()
    if j.get("result") != 1:
        sys.exit(f"Delphi 응답: {j.get('message')}")
    d = pd.DataFrame(j["epidata"])[["epiweek", "wili", "ili", "num_patients"]]
    d["week"] = d["epiweek"].map(epiweek_start)
    d.sort_values("week").to_csv(os.path.join(data, "ili_us.csv"), index=False)
    print(f"CDC ILINet (Delphi): {len(d)}주, {d['week'].min().date()} ~ {d['week'].max().date()}, wILI {d['wili'].min():.2f}~{d['wili'].max():.2f}%")


def gt_single(pt, t, geo, tf):
    from pytrends.exceptions import TooManyRequestsError
    for k in range(3):
        try:
            pt.build_payload([t], geo=geo, timeframe=tf); df = pt.interest_over_time()
            return df[t] if df is not None and not df.empty else pd.Series(dtype=float)
        except TooManyRequestsError:
            print("  429: 잠시 쉬고 다시", file=sys.stderr); time.sleep(60 * (k + 1))
        except Exception as e:
            print("  오류:", safe_error(e), file=sys.stderr); time.sleep(10)
    return pd.Series(dtype=float)


def pull(a, data):
    from pytrends.request import TrendReq
    os.makedirs(data, exist_ok=True); stamp = time.strftime("%Y%m%d")
    pull_ili(data)
    pt = TrendReq(hl="en-US", tz=300)
    for name, terms, tf in (("A", TERMS_A, TF_A),):
        S = {}
        for t in terms:
            S[t] = gt_single(pt, t, "US", tf); time.sleep(a.pause)
            print(f"  [{name}] {t:28s} 양수 주 {(S[t] > 0).sum() if len(S[t]) else '자료 없음'}")
        pd.DataFrame(S).to_csv(os.path.join(data, f"search{name}_US_{stamp}.csv"))
    print("저장:", data)


def latest(data, prefix):
    f = sorted(glob.glob(os.path.join(data, f"{prefix}_[0-9]*.csv")))
    return pd.read_csv(f[-1], index_col=0, parse_dates=True) if f else None


# ---------------------------------------------------------------- 분석
def logit(p): p = np.clip(p / 100, 1e-4, 1 - 1e-4); return np.log(p / (1 - p))
def inv_logit(z): return 100 / (1 + np.exp(-z))


def lasso_fit(X, y):
    from sklearn.linear_model import LassoCV
    from sklearn.model_selection import TimeSeriesSplit
    mu, sd = X.mean(), X.std().replace(0, 1)
    m = LassoCV(cv=TimeSeriesSplit(5), alphas=np.logspace(-4, 0, 30), max_iter=20000).fit((X - mu) / sd, y)
    return m, mu, sd


def practice_a(a, data):
    print("\n실습 15. 독감 현재 예측: 검색만 / 공식 자료만 / 공식 + 검색")
    ili = pd.read_csv(os.path.join(data, "ili_us.csv"), parse_dates=["week"]).set_index("week")["wili"]
    S = latest(data, "searchA_US")
    if S is None: sys.exit("검색 자료 없음: --pull")
    S.index = S.index.normalize()
    terms = [t for t in S.columns if (S[t] > 0).mean() >= 0.5]
    dropped = [t for t in S.columns if t not in terms]
    print(f"  검색어 {S.shape[1]}개 중 양수 주 50% 이상 {len(terms)}개 사용" + (f", 뺀 말: {dropped}" if dropped else ""))
    G = np.log1p(S[terms])
    D = pd.DataFrame({"y": logit(ili)}).join(G, how="inner")
    L = a.lag
    for k in (L, L + 1, L + 2, 52):                        # 공식 자료는 L주 늦게 나온다: 이번 주에 쓸 수 있는 가장 최근 값은 t-L
        D[f"ar{k}"] = D["y"].shift(k)
    D = D.dropna()
    AR = [f"ar{k}" for k in (L, L + 1, L + 2, 52)]
    test = D.index[D.index >= pd.Timestamp(a.test_start)]
    print(f"  공식 자료 {L}주 지연 가정, 재적합 창 {a.window}주, 표본 밖 {len(test)}주 ({test[0].date()} ~ {test[-1].date()})")

    preds = {k: {} for k in ["단순(지난 값)", "공식만(AR)", "검색만·고정(독감 트렌드식)", "검색만·매주 다시", "공식+검색(ARGO식)"]}
    chosen = []
    # 독감 트렌드식: 첫 창에서 한 번 맞추고 그대로. 검색어 평균 하나로 단순 회귀
    first = D[D.index < test[0]].iloc[-a.window:]
    gft_x = first[terms].mean(axis=1); b_gft = np.polyfit(gft_x, first["y"], 1)
    for t in test:
        tr = D[D.index < t].iloc[-a.window:]; x = D.loc[[t]]
        preds["단순(지난 값)"][t] = x[f"ar{L}"].iloc[0]
        b = np.linalg.lstsq(np.column_stack([np.ones(len(tr)), tr[AR]]), tr["y"], rcond=None)[0]
        preds["공식만(AR)"][t] = float(np.r_[1, x[AR].values[0]] @ b)
        preds["검색만·고정(독감 트렌드식)"][t] = float(np.polyval(b_gft, x[terms].mean(axis=1).iloc[0]))
        m, mu, sd = lasso_fit(tr[terms], tr["y"])
        preds["검색만·매주 다시"][t] = float(m.predict(((x[terms] - mu) / sd))[0])
        m2, mu2, sd2 = lasso_fit(tr[terms + AR], tr["y"])
        preds["공식+검색(ARGO식)"][t] = float(m2.predict(((x[terms + AR] - mu2) / sd2))[0])
        chosen.append(pd.Series(m2.coef_ != 0, index=terms + AR, name=t))
    truth = ili.loc[test]
    P = pd.DataFrame({k: inv_logit(pd.Series(v)) for k, v in preds.items()}); P["실제"] = truth
    P["철"] = [f"{d.year}-{str(d.year + 1)[2:]}" if d.month >= 10 else f"{d.year - 1}-{str(d.year)[2:]}" for d in P.index]

    print("\n  (1) 표본 밖 오차 (wILI %p): 매주 '지난주까지의 자료로 이번 주'를 맞힌 결과")
    rows = []
    for k in preds:
        e = P[k] - P["실제"]
        rows.append(dict(모형=k, RMSE=np.sqrt((e ** 2).mean()), MAE=e.abs().mean(), 상관=P[k].corr(P["실제"]),
                         과대추정_주=f"{(e > 0).sum()}/{len(e)}"))
    R = pd.DataFrame(rows).set_index("모형"); base = R.loc["공식만(AR)", "RMSE"]
    R["공식만 대비"] = ((base - R["RMSE"]) / base * 100).round(0).astype(int).astype(str) + "%"
    print(R.round(3).to_string())

    print("\n  (2) 철마다 RMSE")
    print(P.groupby("철").apply(lambda g: pd.Series({k: np.sqrt(((g[k] - g["실제"]) ** 2).mean()) for k in preds})).round(3).to_string())

    print("\n  (3) 봉우리: 철마다 가장 높은 주와 그 값")
    for s, g in P.groupby("철"):
        tp = g["실제"].idxmax()
        line = f"    {s}: 실제 {tp.date()} {g['실제'].max():.2f}%"
        for k in ["검색만·고정(독감 트렌드식)", "공식만(AR)", "공식+검색(ARGO식)"]:
            pk = g[k].idxmax(); line += f" | {k.split('(')[0]} {pk.date()} {g[k].max():.2f}"
        print(line)

    C = pd.DataFrame(chosen)
    print("\n  (4) ARGO식이 매주 고른 말: 고른 주의 비율 (높은 순)")
    share = C.mean().sort_values(ascending=False)
    print("    " + ", ".join(f"{t} {v:.0%}" for t, v in share.items()))
    for t in ("flu shot", "flu vaccine"):
        if t in share: print(f"    '{t}'(접종 홍보 말)을 고른 주: {share[t]:.0%}")
    P.to_csv(os.path.join(data, "p15a_predictions.csv")); C.to_csv(os.path.join(data, "p15a_selected.csv"))
    return P


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true"); ap.add_argument("--pause", type=float, default=8)
    ap.add_argument("--window", type=int, default=104); ap.add_argument("--test-start", default="2016-10-01")
    ap.add_argument("--lag", type=int, default=1)
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__)); data = os.path.join(here, "data")
    if a.pull: pull(a, data); return
    P = practice_a(a, data)
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        plt.rcParams["font.family"] = next((f for f in ["Malgun Gothic", "NanumGothic", "AppleGothic", "Noto Sans CJK KR", "Noto Sans CJK JP"]
                                            if f in {x.name for x in matplotlib.font_manager.fontManager.ttflist}), "DejaVu Sans")
        plt.rcParams["axes.unicode_minus"] = False
        if "DejaVu Sans" in list(plt.rcParams["font.family"]):
            import warnings; warnings.filterwarnings("ignore", message="Glyph")
        fig, ax = plt.subplots(figsize=(10, 4))
        ax.plot(P.index, P["실제"], "k-", lw=2, label="실제 (CDC wILI)")
        for k, st in (("검색만·고정(독감 트렌드식)", "--"), ("공식만(AR)", ":"), ("공식+검색(ARGO식)", "-")):
            ax.plot(P.index, P[k], st, label=k)
        ax.set_ylabel("wILI %"); ax.legend(fontsize=8); ax.set_title("표본 밖 매주 현재 예측", fontsize=10)
        fig.tight_layout(); fig.savefig(os.path.join(data, "fig_ch15.png"), dpi=150); print("\n저장: data/fig_ch15.png, data/p15a_*.csv")
    except Exception as e:
        print("그림 생략:", safe_error(e))


if __name__ == "__main__":
    main()
