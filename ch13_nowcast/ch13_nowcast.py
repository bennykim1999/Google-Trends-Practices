"""13장 실습: 실업급여 검색으로 구직급여 신규 신청자를 먼저 읽기 (바리언의 네 원칙을 한국 자료로).

  (1) 묶음 만들기        말 하나씩 혼자 받은 계열을 같은 무게로 더해 A(실업급여)·B(구직)·C(소비) 묶음을 만든다   [둘째 교훈]
  (2) 준거와 나란히      구직급여 신규 신청자(월)와 전년 동월 로그 차분 상관, 같은 달과 검색 1개월 앞               [넷째 교훈]
  (3) 기준 모형에 더하기  지난달·12개월 전·경기선행지수 기준 모형 vs 검색 A(1개월 앞)를 더한 모형                  [첫째 교훈]
  (4) 표본 밖 판정        2023년부터 한 달씩 굴림 예측, MAPE: 단순 / 기준 / 검색 추가, 검색의 몫, 도움·해가 된 달   [셋째 교훈]
  (5) 뒤집어 보기        말 하나 빼기(묶음의 안정성), 말 하나만 쓰기(표본 안 상관 vs 표본 밖 MAPE), 코로나 구간 제외

사용:
  python ch13_nowcast.py --pull            # 구글 트렌드에서 묶음의 말을 하나씩 혼자 받아 data/single_KR_<날짜>.csv 로 저장 (두 번 받아 두면 평균)
  python ch13_nowcast.py                   # data/ 의 검색 계열 + 준거로 분석
옵션: --geo KR  --timeframe "2016-01-01 2026-12-31" (5년을 넘는 기간은 구글이 월별로 준다. 주별이 필요하면 8장처럼 창을 나눠 받는다)  --pause 8  --drop-last 1  --norm mean|median  --start 2023-01-01  --no-cli

준거 자료(독자가 받아 둔다):
  data/ui_claims_monthly.csv   열: month, claims     (고용노동부 고용행정통계 '구직급여 신규 신청자', KOSIS)
  data/cli_monthly.csv         열: month, cli        (통계청 경기선행지수; 없으면 --no-cli 로 기준 모형에서 뺀다)
  month 는 2017-01 또는 2017-01-01 꼴. 열 이름이 달라도 첫 날짜 열과 첫 숫자 열을 쓴다.
손으로 받은 CSV를 쓰려면 gt_csv/<말>.csv (구글 트렌드 multiTimeline.csv 를 이름만 바꾼 것) 로 두고 --manual 을 붙인다.
(선택) 네이버 데이터랩 주간 CSV를 data/naver_A.csv (열: date, 말별 값) 로 두면 묶음 A를 네이버로 바꾼 MAPE도 찍는다.
"""
import argparse, os, sys, time, re, glob
import numpy as np
import pandas as pd

GROUPS = {
    "A_실업급여": ["실업급여", "실업급여 신청", "실업급여 조건", "고용보험 실업급여", "구직급여"],
    "B_구직":    ["구직", "채용", "취업", "일자리", "알바"],
    "C_소비":    ["신차", "자동차 구매"],
}
COVID = ("2020-02-01", "2021-06-30")      # 뒤집어 보기에서 빼 볼 구간


def safe_error(e):
    s = str(e); s = re.sub(r"key=[^&\s]+", "key=***", s); return re.sub(r"https?://\S+", "<url>", s)


# ---------------------------------------------------------------- 받기
def gt(pt, kws, geo, timeframe):
    from pytrends.exceptions import TooManyRequestsError
    for k in range(3):
        try:
            pt.build_payload(kws, geo=geo, timeframe=timeframe)
            df = pt.interest_over_time()
            if df is None or df.empty:
                return pd.DataFrame(columns=kws)
            return df.drop(columns=["isPartial"], errors="ignore")[kws]
        except TooManyRequestsError:
            print("  429: 잠시 쉬고 다시", file=sys.stderr); time.sleep(60 * (k + 1))
        except Exception as e:
            print("  오류:", safe_error(e), file=sys.stderr); time.sleep(10)
    return None


def pull(a, out):
    from pytrends.request import TrendReq
    pt = TrendReq(hl="ko", tz=540)
    os.makedirs(out, exist_ok=True)
    stamp = time.strftime("%Y%m%d")
    single = {}
    for g, terms in GROUPS.items():
        for t in terms:
            df = gt(pt, [t], a.geo, a.timeframe); time.sleep(a.pause)
            single[t] = df[t] if df is not None and not df.empty else pd.Series(dtype=float)
            n = (single[t] > 0).sum() if len(single[t]) else "자료 없음"
            print(f"  혼자: [{g}] {t:14s} 양수 주 {n}")
    path = os.path.join(out, f"single_{a.geo}_{stamp}.csv")
    pd.DataFrame(single).to_csv(path)
    print("저장:", path, "(둘째 마당 규칙대로 다른 날 한 번 더 받아 두면 평균해서 쓴다)")


def read_manual(folder):
    cols = {}
    for g, terms in GROUPS.items():
        for t in terms:
            p = os.path.join(folder, f"{t}.csv")
            if not os.path.exists(p):
                print("  없음:", p); continue
            s = pd.read_csv(p, skiprows=2); s.columns = ["week", "v"]
            s["v"] = pd.to_numeric(s["v"].astype(str).str.replace("<1", "0"), errors="coerce").fillna(0)
            cols[t] = s.set_index(pd.to_datetime(s["week"]))["v"]
    return pd.DataFrame(cols)


def load_search(a, data):
    if a.manual:
        S = read_manual("gt_csv"); files = ["gt_csv/"]
    else:
        files = sorted(glob.glob(os.path.join(data, f"single_{a.geo}_*.csv")))
        if not files:
            sys.exit("검색 계열이 없다. --pull 로 받거나 gt_csv/ 에 두고 --manual")
        pulls = [pd.read_csv(f, index_col=0, parse_dates=True) for f in files]
        S = sum(p.reindex(pulls[0].index) for p in pulls) / len(pulls)       # 받은 날이 여럿이면 평균
    if a.drop_last:
        S = S.iloc[:-a.drop_last]
    print(f"검색 계열: {[os.path.basename(f) for f in files]}, 주 {len(S)}개, 말 {S.shape[1]}개, 마지막 주 {S.index[-1].date()}")
    return S


def read_monthly(path, name):
    """month, value 두 열. 열 이름이 달라도 첫 날짜 열과 첫 숫자 열을 쓴다. 2017.01 / 2017-01 / 2017년 1월 꼴을 받는다."""
    df = pd.read_csv(path, encoding="utf-8-sig", dtype=str)      # 2017.10 이 2017.1 로 읽히지 않게 글자로
    dcol = df.columns[0]
    m = (df[dcol].astype(str).str.replace("년", "-").str.replace("월", "").str.replace(".", "-").str.replace("/", "-")
         .str.replace(r"\s+", "", regex=True).str.rstrip("-"))
    idx = pd.to_datetime(m, errors="coerce", format="mixed").dt.to_period("M").dt.to_timestamp()
    vcol = next(c for c in df.columns[1:] if pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce").notna().mean() > 0.8)
    v = pd.to_numeric(df[vcol].astype(str).str.replace(",", ""), errors="coerce")
    s = pd.Series(v.values, index=idx, name=name).dropna().sort_index()
    print(f"{name}: {path} 열 '{vcol}', {s.index[0].date()} ~ {s.index[-1].date()}, {len(s)}달")
    return s


# ---------------------------------------------------------------- 계산
def make_groups(S, norm):
    out, weights = {}, {}
    for g, terms in GROUPS.items():
        cols = []
        for t in terms:
            if t not in S or S[t].sum() == 0:
                print(f"  [{g}] {t}: 자료 없음, 뺌"); continue
            s = S[t].astype(float)
            base = s.mean() if norm == "mean" else s[s > 0].median()
            cols.append((s / base).rename(t))
        W = pd.concat(cols, axis=1)
        out[g] = W.sum(axis=1)
        weights[g] = {t: f"양수주 {int((S[t] > 0).mean() * 100)}%, 묶음과 r {W[t].corr(out[g]):.2f}" for t in W.columns}
    return pd.DataFrame(out), weights


def yoy(s): return np.log(s.replace(0, np.nan)).diff(12)


def rolling(D, y, xcols, start):
    preds = {}
    for t in D.index[D.index >= pd.Timestamp(start)]:
        tr = D[D.index < t]
        import statsmodels.api as sm
        m = sm.OLS(tr[y], sm.add_constant(tr[xcols])).fit()
        preds[t] = float(m.predict(sm.add_constant(D.loc[[t], xcols], has_constant="add")).iloc[0])
    return pd.Series(preds)


def mape(pred_log, actual):
    a = actual.loc[pred_log.index]
    return float((np.abs(np.exp(pred_log) - a) / a).mean() * 100)


def evaluate(D, xbase, xaug, start):
    test = D[D.index >= start]
    pb, pa = rolling(D, "y", xbase, start), rolling(D, "y", xaug, start)
    pn = D["y1"].loc[test.index]
    r = dict(단순=mape(pn, D["claims"]), 기준=mape(pb, D["claims"]), 추가=mape(pa, D["claims"]))
    gain = (np.abs(np.exp(pb) - test["claims"]) - np.abs(np.exp(pa) - test["claims"]))
    return r, gain


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true"); ap.add_argument("--manual", action="store_true")
    ap.add_argument("--geo", default="KR"); ap.add_argument("--timeframe", default="2016-01-01 2026-12-31")
    ap.add_argument("--pause", type=float, default=8); ap.add_argument("--drop-last", type=int, default=1)
    ap.add_argument("--norm", choices=["mean", "median"], default="mean")
    ap.add_argument("--start", default="2023-01-01"); ap.add_argument("--no-cli", action="store_true")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__)); data = os.path.join(here, "data")
    if a.pull:
        pull(a, data); return
    import statsmodels.api as sm
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = next((f for f in ["Malgun Gothic", "NanumGothic", "AppleGothic", "Noto Sans CJK KR"]
                                        if f in {x.name for x in matplotlib.font_manager.fontManager.ttflist}), "DejaVu Sans")
    plt.rcParams["axes.unicode_minus"] = False
    if plt.rcParams["font.family"] == "DejaVu Sans":
        import warnings; warnings.filterwarnings("ignore", message="Glyph")
        print("(한글 글꼴 없음: 그림의 한글이 네모로 나온다. Codespaces: sudo apt-get install -y fonts-nanum && rm -rf ~/.cache/matplotlib)")

    S = load_search(a, data)

    # (1) 묶음
    print(f"\n(1) 묶음 만들기: 말마다 자기 {'평균' if a.norm == 'mean' else '양수 주 중앙값'}으로 나눈 뒤 더한다")
    G, weights = make_groups(S, a.norm)
    for g in G:
        print(f"    {g}: 말 {len(weights[g])}개")
        for t, w in weights[g].items():
            print(f"        {t:14s} {w}")
    print("    묶음끼리 주간 상관:\n" + G.corr().round(2).to_string())
    M = G.resample("MS").mean()
    M.to_csv(os.path.join(data, "groups_monthly.csv"))

    # (2) 준거
    cp = os.path.join(data, "ui_claims_monthly.csv")
    if not os.path.exists(cp):
        print("\n준거가 없다: data/ui_claims_monthly.csv (month, claims) 를 두면 (2) 부터 계산한다"); return
    Y = read_monthly(cp, "claims")
    D = pd.concat([M, Y], axis=1).dropna()
    print(f"\n(2) 준거와 나란히: 겹치는 달 {len(D)} ({D.index[0].date()} ~ {D.index[-1].date()}), 전년 동월 로그 차분 상관")
    corr = {}
    for g in G.columns:
        r0 = yoy(D[g]).corr(yoy(D["claims"])); r1 = yoy(D[g]).shift(1).corr(yoy(D["claims"]))
        lv = np.log(D[g]).corr(np.log(D["claims"]))
        corr[g] = (r0, r1)
        print(f"    {g}: 같은 달 r={r0:.2f}  검색 1개월 앞 r={r1:.2f}   (참고: 수준 로그 상관 {lv:.2f})")
    for t in GROUPS["A_실업급여"]:
        if t in S:
            m1 = S[t].resample("MS").mean().reindex(D.index)
            print(f"      말 하나 '{t}': 1개월 앞 r={yoy(m1).shift(1).corr(yoy(D['claims'])):.2f}")

    # (3) 기준 모형
    D["y"] = np.log(D["claims"]); D["y1"] = D["y"].shift(1); D["y12"] = D["y"].shift(12)
    xbase = ["y1", "y12"]
    clip = os.path.join(data, "cli_monthly.csv")
    if not a.no_cli and os.path.exists(clip):
        C = read_monthly(clip, "cli"); D["cli"] = np.log(C).reindex(D.index).shift(1); xbase.append("cli")
    else:
        print("    (경기선행지수 없음: 기준 모형은 지난달·12개월 전만)")
    for g in G.columns:
        D["s" + g[0]] = np.log(D[g]).shift(1)          # 검색, 1개월 앞
        D["s" + g[0] + "0"] = np.log(D[g])             # 검색, 같은 달 (발표 전에 쓸 수 있는 가장 최근 값)
    D = D.dropna(subset=xbase + ["y", "sA"])
    xaug = xbase + ["sA"]
    print(f"\n(3) 기준 모형에 더하기 (표본 전체 {len(D)}달, 검색은 1개월 앞 값)")
    mb = sm.OLS(D["y"], sm.add_constant(D[xbase])).fit(); ma = sm.OLS(D["y"], sm.add_constant(D[xaug])).fit()
    print(f"    기준 모형 R² {mb.rsquared:.3f} → 검색 추가 {ma.rsquared:.3f}; 검색 A 계수 {ma.params['sA']:.3f} (p={ma.pvalues['sA']:.3f})")
    for nm, col in (("묶음 A 같은 달", "sA0"), ("묶음 B 1개월 앞", "sB"), ("묶음 B 같은 달", "sB0")):
        mB = sm.OLS(D["y"], sm.add_constant(D[xbase + [col]])).fit()
        print(f"    (견줌) {nm}: R² {mB.rsquared:.3f}, 계수 {mB.params[col]:.3f} (p={mB.pvalues[col]:.3f})")

    # (4) 표본 밖
    start = pd.Timestamp(a.start)
    if (D.index >= start).sum() < 6:
        print(f"\n표본 밖 구간({a.start}~)이 6달이 안 된다. --start 를 앞당겨라"); return
    r, gain = evaluate(D, xbase, xaug, start)
    share = (r["기준"] - r["추가"]) / r["기준"] * 100
    print(f"\n(4) 표본 밖 판정: {a.start} 부터 {len(gain)}달 굴림 예측, MAPE")
    print(f"    단순 예측 {r['단순']:.1f}%  기준 모형 {r['기준']:.1f}%  검색 추가 {r['추가']:.1f}%   검색의 몫(오차 감소율) {share:+.1f}%")
    g_sorted = gain.sort_values()
    print("    검색이 가장 해가 된 달 (오차가 이만큼 늘었다, 명):");  print(g_sorted.head(3).round(0).to_string())
    print("    검색이 가장 도움이 된 달 (오차가 이만큼 줄었다, 명):"); print(g_sorted.tail(3).round(0).to_string())
    for nm, col in (("묶음 A 같은 달", "sA0"), ("묶음 B 1개월 앞", "sB"), ("묶음 B 같은 달", "sB0"), ("A+B 1개월 앞", ["sA", "sB"])):
        cols = col if isinstance(col, list) else [col]
        rB, _ = evaluate(D, xbase, xbase + cols, start)
        print(f"    (견줌) {nm}: MAPE {rB['추가']:.1f}%, 몫 {(rB['기준'] - rB['추가']) / rB['기준'] * 100:+.1f}%")

    # (5) 뒤집어 보기
    print("\n(5) 뒤집어 보기")
    print("    말 하나 빼기 (묶음 A에서 한 말을 뺀 뒤 MAPE):")
    termsA = [t for t in GROUPS["A_실업급여"] if t in S]
    rows = []
    for drop in termsA:
        keep = [t for t in termsA if t != drop]
        s = sum((S[t] / (S[t].mean() if a.norm == "mean" else S[t][S[t] > 0].median())) for t in keep)
        D2 = D.copy(); D2["sA"] = np.log(s.resample("MS").mean()).shift(1).reindex(D2.index)
        r2, _ = evaluate(D2.dropna(subset=["sA"]), xbase, xaug, start)
        rows.append((drop, r2["추가"]))
        print(f"      - '{drop}' 빼면 {r2['추가']:.1f}%")
    print("    말 하나만 쓰기 (표본 안 상관 vs 표본 밖 MAPE):")
    ins = D[D.index < start]
    for t in termsA:
        D2 = D.copy(); D2["sA"] = np.log(S[t].replace(0, np.nan).resample("MS").mean()).shift(1).reindex(D2.index)
        D2 = D2.dropna(subset=["sA"])
        r_in = (yoy(np.exp(D2.loc[D2.index < start, "sA"]))).corr(yoy(D2.loc[D2.index < start, "claims"]))
        r2, _ = evaluate(D2, xbase, xaug, start)
        print(f"      '{t}': 표본 안 전년비 상관 {r_in:.2f}, 표본 밖 MAPE {r2['추가']:.1f}%")
    Dc = D[(D.index < COVID[0]) | (D.index > COVID[1])]
    rc, _ = evaluate(Dc, xbase, xaug, start)
    print(f"    코로나 구간({COVID[0]}~{COVID[1]}) 빼고: 기준 {rc['기준']:.1f}%  검색 추가 {rc['추가']:.1f}%  몫 {(rc['기준'] - rc['추가']) / rc['기준'] * 100:+.1f}%")
    npath = os.path.join(data, "naver_A.csv")
    if os.path.exists(npath):
        N = pd.read_csv(npath, index_col=0, parse_dates=True)
        s = sum(N[c] / N[c].mean() for c in N.columns)
        D2 = D.copy(); D2["sA"] = np.log(s.resample("MS").mean()).shift(1).reindex(D2.index)
        rn, _ = evaluate(D2.dropna(subset=["sA"]), xbase, xaug, start)
        print(f"    (선택) 네이버 묶음 A로 바꾸면 MAPE {rn['추가']:.1f}%")

    # 그림
    fig, ax = plt.subplots(2, 1, figsize=(9, 7))
    ax[0].plot(D.index, D["A_실업급여"] / D["A_실업급여"].mean() * 100, label="검색 A (실업급여), 평균=100")
    ax[0].plot(D.index, D["B_구직"] / D["B_구직"].mean() * 100, label="검색 B (구직), 평균=100", alpha=.7)
    ax0 = ax[0].twinx(); ax0.plot(D.index, D["claims"] / 1000, "k--", label="구직급여 신규 신청자 (천 명)")
    ax[0].legend(loc="upper left", fontsize=8); ax0.legend(loc="upper right", fontsize=8)
    test = D[D.index >= start]; pb = rolling(D, "y", xbase, start); pa = rolling(D, "y", xaug, start)
    ax[1].plot(test.index, test["claims"] / 1000, "k-", label="실제")
    ax[1].plot(test.index, np.exp(pb) / 1000, label=f"기준 모형 MAPE {r['기준']:.1f}%")
    ax[1].plot(test.index, np.exp(pa) / 1000, label=f"검색 추가 MAPE {r['추가']:.1f}%")
    ax[1].set_ylabel("천 명"); ax[1].legend(fontsize=8); ax[1].set_title(f"표본 밖 굴림 예측 ({a.start}~)", fontsize=10)
    fig.tight_layout(); fig.savefig(os.path.join(data, "fig_nowcast.png"), dpi=150)
    D.to_csv(os.path.join(data, "panel.csv"))
    print("\n저장: data/groups_monthly.csv, data/panel.csv, data/fig_nowcast.png")


if __name__ == "__main__":
    main()