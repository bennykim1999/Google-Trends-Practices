"""14장 실습: 시도별 검색 점유율로 대선 결과 읽기 (2022 → 2025).

이 장의 세 교훈 가운데 둘을 한 실습에서 밟는다.
  첫째 교훈 (검색은 여론이 아니라 주의를 잰다): 열세 후보도 검색되므로 검색 점유율은 득표보다 50% 쪽에 눌린다. 그 눌림을 잰다.
  둘째 교훈 (거짓말할 이유가 없다): 준거는 설문이 아니라 실제 표(중앙선관위 개표결과)다.
  기준 모형 (13장 첫째 교훈): 2022년 결과 + 전국 변화(균등 스윙)로 2025년을 맞힌 뒤, 선거 전 검색이 무엇을 보태는지 본다.

  (1) 2022: 선거 전 4주 시도별 검색 점유율 vs 득표 점유율
  (2) 2025: 같은 비교
  (3) 변화끼리: 2022→2025 득표 변화 vs 검색 변화 (시도별 표심 이동을 검색이 따라갔나)
  (4) 기준 모형 vs 기준 + 검색: 17개 시도 하나씩 빼고 맞히기(LOO), 평균 절대 오차
  (5) 창을 바꿔 보기: 선거 전 1주 / 4주 / 8주

사용:
  python ch14_politics.py --pull      # 2022·2025 선거 전 1·4·8주의 시도별 관심도(두 후보 비교 모드). 요청 6번
  python ch14_politics.py             # 분석
  python ch14_politics.py --pull --three   # 2025년 세 후보(이재명·김문수·이준석)를 비교 모드로 함께 받기, 요청 3번
  python ch14_politics.py --three          # (6) 세 후보 점유율로 다시 보기: 두 후보 점유율의 몫이 측정 방식의 부산물인가
  python ch14_politics.py --build-results 개표결과_20250603.csv   # 선관위 원자료에서 data/results3_2025.csv 다시 만들기
옵션: --weeks 4 (본 분석 창)  --pause 8
준거: data/results_2022.csv (region, 이재명, 윤석열), data/results_2025.csv (region, 이재명, 김문수)
      중앙선관위 개표결과(공공데이터포털 15025528)의 후보 줄만 더해 시도별 득표율(%)로 만든 것. 저장소에 들어 있다.
"""
import argparse, os, sys, time, re, glob
import numpy as np
import pandas as pd

ELECTIONS = {"2022": dict(date="2022-03-09", cands=["이재명", "윤석열"]),
             "2025": dict(date="2025-06-03", cands=["이재명", "김문수"])}
THREE = ["이재명", "김문수", "이준석"]                 # --three: 2025년 세 후보
WINDOWS = [1, 4, 8]


def safe_error(e):
    s = str(e); s = re.sub(r"key=[^&\s]+", "key=***", s); return re.sub(r"https?://\S+", "<url>", s)


def short_region(name):
    n = str(name).strip()
    for a, b in (("충청북도", "충북"), ("충청남도", "충남"), ("전라북도", "전북"), ("전북특별자치도", "전북"), ("전라남도", "전남"),
                 ("경상북도", "경북"), ("경상남도", "경남"), ("강원특별자치도", "강원"), ("강원도", "강원"), ("제주특별자치도", "제주"),
                 ("세종특별자치시", "세종")):
        if n.startswith(a): return b
    for k in ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "경기"):
        if n.startswith(k): return k
    return n[:2]


def pull(a, data):
    from pytrends.request import TrendReq
    from pytrends.exceptions import TooManyRequestsError
    pt = TrendReq(hl="ko", tz=540); os.makedirs(data, exist_ok=True); stamp = time.strftime("%Y%m%d")
    jobs = {"2025": dict(date=ELECTIONS["2025"]["date"], cands=THREE, prefix="region3")} if a.three else \
           {yr: dict(E, prefix="region") for yr, E in ELECTIONS.items()}
    for yr, E in jobs.items():
        end = pd.Timestamp(E["date"]) - pd.Timedelta(days=1)
        for w in WINDOWS:
            start = end - pd.Timedelta(weeks=w) + pd.Timedelta(days=1)
            tf = f"{start:%Y-%m-%d} {end:%Y-%m-%d}"
            for k in range(3):
                try:
                    pt.build_payload(E["cands"], geo="KR", timeframe=tf)
                    r = pt.interest_by_region(resolution="REGION", inc_low_vol=True); break
                except TooManyRequestsError:
                    print("  429: 잠시 쉬고 다시", file=sys.stderr); time.sleep(60 * (k + 1)); r = None
                except Exception as e:
                    print("  오류:", safe_error(e), file=sys.stderr); time.sleep(10); r = None
            time.sleep(a.pause)
            if r is None or r.empty: print(f"[{yr}] {w}주 ({tf}): 자료 없음"); continue
            r.to_csv(os.path.join(data, f"{E['prefix']}_{yr}_w{w}_{stamp}.csv"))
            print(f"[{yr}] {w}주 ({tf}): {len(r)}개 지역")
    print("저장:", data)


def load_search(data, yr, w):
    f = sorted(glob.glob(os.path.join(data, f"region_{yr}_w{w}_[0-9]*.csv")))
    if not f: return None
    R = pd.read_csv(f[-1], index_col=0); c1, c2 = ELECTIONS[yr]["cands"]
    R.index = [short_region(i) for i in R.index]
    R = R[(R[c1] + R[c2]) > 0]
    return (R[c1] / (R[c1] + R[c2]) * 100).rename("검색")


def load_votes(data, yr):
    p = os.path.join(data, f"results_{yr}.csv")
    if not os.path.exists(p): return None
    V = pd.read_csv(p).set_index("region"); c1, c2 = ELECTIONS[yr]["cands"]
    return (V[c1] / (V[c1] + V[c2]) * 100).rename("득표")          # 두 후보 사이의 점유율


SIDO = {"강원": "강원", "경기": "경기", "경상남": "경남", "경상북": "경북", "광주": "광주", "대구": "대구", "대전": "대전", "부산": "부산",
        "서울": "서울", "세종": "세종", "울산": "울산", "인천": "인천", "전라남": "전남", "전북": "전북", "전라북": "전북", "제주": "제주",
        "충청남": "충남", "충청북": "충북"}


def build_results(path, data, cands=THREE):
    """선관위 개표결과 CSV(공공데이터포털 15025528, 세로 꼴)에서 시도별 후보 득표율(유효투표 대비 %)을 만든다."""
    for enc in ("cp949", "utf-8-sig", "euc-kr"):
        try: d = pd.read_csv(path, encoding=enc, dtype=str); break
        except UnicodeDecodeError: continue
    for c in ["구시군명", "읍면동명", "투표구명"]:
        d = d[~d[c].fillna("").str.contains(r"합계|소계|^계$")]           # 합계 줄을 겹쳐 세지 않는다
    d["v"] = pd.to_numeric(d["득표수"].astype(str).str.replace(",", ""), errors="coerce")
    c = d[~d["후보자"].fillna("").str.strip().str.contains(r"선거인수|투표수|무효|기권|^계$")].copy()   # 후보 줄만
    c["region"] = c["시도명"].map(lambda x: next((v for k, v in SIDO.items() if str(x).startswith(k)), None))
    valid = c.groupby("region")["v"].sum()
    out = pd.DataFrame({n: c[c["후보자"].str.contains(n)].groupby("region")["v"].sum() / valid * 100 for n in cands}).round(2)
    out.index.name = "region"; p = os.path.join(data, "results3_2025.csv"); out.to_csv(p)
    print("후보 줄의 이름들:", sorted(c["후보자"].str.strip().unique())); print(out.to_string()); print("저장:", p)


def three_way(a, data, v22):
    print(f"\n(6) 세 후보 점유율로 다시 보기 (2025, 선거 전 {a.weeks}주)")
    f = sorted(glob.glob(os.path.join(data, f"region3_2025_w{a.weeks}_[0-9]*.csv")))
    rp = os.path.join(data, "results3_2025.csv")
    if not f: print("  검색 자료 없음: python ch14_politics.py --pull --three"); return
    if not os.path.exists(rp): print("  득표 없음: data/results3_2025.csv (--build-results 로 만든다)"); return
    S = pd.read_csv(f[-1], index_col=0); S.index = [short_region(i) for i in S.index]
    S = S[S[THREE].sum(axis=1) > 0]; S = S[THREE].div(S[THREE].sum(axis=1), axis=0) * 100
    V = pd.read_csv(rp, index_col=0)[THREE]; V = V.div(V.sum(axis=1), axis=0) * 100     # 세 후보 사이의 점유율
    J = S.add_prefix("검색_").join(V.add_prefix("득표_"), how="inner")
    print(f"  시도 {len(J)}. 후보마다 검색 점유율 vs 득표 점유율:")
    for n in THREE:
        x, y = J[f"검색_{n}"], J[f"득표_{n}"]
        print(f"    {n}: 검색 {x.min():.0f}~{x.max():.0f}%, 득표 {y.min():.1f}~{y.max():.1f}%, 상관 {x.corr(y):.2f}, 순위 상관 {x.corr(y, method='spearman'):.2f}, 기울기 {np.polyfit(y, x, 1)[0]:.2f}")
    # 2022 두 후보 점유율을 기준으로 2025 이재명 '세 후보 점유율'을 맞히기
    T = J.join(v22.rename("득표22"), how="inner")
    T["득표25"] = T["득표_이재명"]
    m1, e1 = loo_mae(T, ["득표22"])
    m2, e2 = loo_mae(T, ["득표22", "검색_이재명"])
    m3, _ = loo_mae(T, ["득표22", "검색_이준석"])
    m4, _ = loo_mae(T, ["득표22", "검색_이재명", "검색_이준석"])
    print(f"  2025 이재명 세 후보 점유율 맞히기 (LOO 평균 절대 오차, %p):")
    print(f"    기준: ~ 2022                     {m1:.2f}")
    print(f"    기준 + 이재명 검색 점유율         {m2:.2f}   몫 {(m1 - m2) / m1 * 100:+.0f}%")
    print(f"    기준 + 이준석 검색 점유율         {m3:.2f}   몫 {(m1 - m3) / m1 * 100:+.0f}%")
    print(f"    기준 + 둘 다                      {m4:.2f}   몫 {(m1 - m4) / m1 * 100:+.0f}%")
    rng = np.random.default_rng(0); hits = 0
    for _ in range(1000):
        U = T.copy(); U["검색_이재명"] = rng.permutation(U["검색_이재명"].values); hits += loo_mae(U, ["득표22", "검색_이재명"])[0] <= m2
    print(f"    뒤섞기 검정 (이재명 검색): {hits / 1000:.3f}")
    # 두 후보 점유율의 몫이 이준석 표에서 왔는지: 두 후보 점유율 잔차 ~ 이준석 득표
    v2 = (V["이재명"] / (V["이재명"] + V["김문수"]) * 100).rename("두후보25")
    R = pd.concat([v22.rename("득표22"), v2, V["이준석"].rename("이준석득표"), J["검색_이준석"]], axis=1).dropna()
    X = np.column_stack([np.ones(len(R)), R["득표22"]]); b = np.linalg.lstsq(X, R["두후보25"], rcond=None)[0]
    R["잔차"] = R["두후보25"] - X @ b
    print(f"  두 후보 점유율 기준 모형의 잔차와의 상관: 이준석 득표 {R['잔차'].corr(R['이준석득표']):.2f}, 이준석 검색 {R['잔차'].corr(R['검색_이준석']):.2f}")
    print(f"  이준석 검색 점유율 vs 이준석 득표 점유율: 상관 {J['검색_이준석'].corr(J['득표_이준석']):.2f}")
    J.join(R[["잔차"]]).to_csv(os.path.join(data, f"p14_three_w{a.weeks}.csv"))


def compare(s, v, label):
    J = pd.concat([s, v], axis=1).dropna()
    slope = np.polyfit(J["득표"], J["검색"], 1)[0]
    mae = (J["검색"] - J["득표"]).abs().mean()
    win = ((J["검색"] > 50) == (J["득표"] > 50)).sum()
    print(f"  {label}: 시도 {len(J)}, 상관 {J['검색'].corr(J['득표']):.2f}, 순위 상관 {J['검색'].corr(J['득표'], method='spearman'):.2f}, "
          f"평균 절대 차이 {mae:.1f}%p, 이긴 후보 맞힘 {win}/{len(J)}, 기울기 {slope:.2f} (1보다 작을수록 50%에 눌림)")
    return J


def loo_mae(df, xcols, y="득표25"):
    errs = []
    for r in df.index:
        tr = df.drop(r); X = np.column_stack([np.ones(len(tr))] + [tr[c] for c in xcols])
        b = np.linalg.lstsq(X, tr[y], rcond=None)[0]
        x = np.r_[1, [df.loc[r, c] for c in xcols]]
        errs.append(abs(x @ b - df.loc[r, y]))
    return float(np.mean(errs)), pd.Series(errs, index=df.index)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true"); ap.add_argument("--weeks", type=int, default=4, choices=WINDOWS)
    ap.add_argument("--pause", type=float, default=8)
    ap.add_argument("--three", action="store_true"); ap.add_argument("--build-results")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__)); data = os.path.join(here, "data")
    if a.build_results: build_results(a.build_results, data); return
    if a.pull: pull(a, data); return
    if a.three:
        three_way(a, data, load_votes(data, "2022")); return

    v22, v25 = load_votes(data, "2022"), load_votes(data, "2025")
    s22, s25 = load_search(data, "2022", a.weeks), load_search(data, "2025", a.weeks)
    if s22 is None or s25 is None: sys.exit("검색 자료 없음: --pull")
    print(f"두 후보 사이의 이재명 점유율(%)로 본다. 검색 창: 선거 전 {a.weeks}주")

    print("\n(1) 2022년 대선: 시도별 검색 점유율 vs 득표 점유율")
    J22 = compare(s22, v22, "2022")
    print("\n(2) 2025년 대선: 같은 비교")
    J25 = compare(s25, v25, "2025")
    T = pd.DataFrame({"득표22": v22, "득표25": v25, "검색22": s22, "검색25": s25}).dropna()
    print("\n  시도별 표 (%):"); print(T.round(1).sort_values("득표25").to_string())

    print("\n(3) 변화끼리: 2022→2025 득표 변화 vs 검색 변화")
    T["득표변화"] = T["득표25"] - T["득표22"]; T["검색변화"] = T["검색25"] - T["검색22"]
    print(f"  전국(시도 단순 평균) 득표 변화 {T['득표변화'].mean():+.1f}%p, 검색 변화 {T['검색변화'].mean():+.1f}%p")
    print(f"  시도별 변화의 상관 {T['득표변화'].corr(T['검색변화']):.2f}, 순위 상관 {T['득표변화'].corr(T['검색변화'], method='spearman'):.2f}")
    print("  득표가 가장 많이 움직인 시도 넷:", ", ".join(f"{r} {T.loc[r, '득표변화']:+.1f} (검색 {T.loc[r, '검색변화']:+.1f})"
                                       for r in T["득표변화"].abs().sort_values(ascending=False).index[:4]))

    print(f"\n(4) 2025년 맞히기: 하나씩 빼고 맞힌 평균 절대 오차 ({len(T)}개 시도, %p. 구글 트렌드는 세종을 따로 주지 않는다)")
    swing = T["득표25"].mean() - T["득표22"].mean()
    m0 = (T["득표22"] + swing - T["득표25"]).abs().mean()
    m1, e1 = loo_mae(T, ["득표22"])
    m2, e2 = loo_mae(T, ["득표22", "검색25"])
    m3, e3 = loo_mae(T, ["득표22", "검색변화"])
    m4, _ = loo_mae(T, ["검색25"])
    print(f"  균등 스윙 (2022 + 전국 변화)        {m0:.2f}")
    print(f"  기준: 2025 ~ 2022                  {m1:.2f}")
    print(f"  기준 + 2025 선거 전 검색           {m2:.2f}   몫 {(m1 - m2) / m1 * 100:+.0f}%")
    print(f"  기준 + 검색 변화(2025-2022)        {m3:.2f}   몫 {(m1 - m3) / m1 * 100:+.0f}%")
    print(f"  (견줌) 검색만: 2025 ~ 2025 검색    {m4:.2f}")
    rng = np.random.default_rng(0); hits = 0; NP = 1000
    for _ in range(NP):                                   # 검색을 시도끼리 뒤섞어도 이만큼 줄어드나
        U = T.copy(); U["검색25"] = rng.permutation(U["검색25"].values)
        hits += loo_mae(U, ["득표22", "검색25"])[0] <= m2
    print(f"  뒤섞기 검정: 검색을 시도끼리 {NP}번 뒤섞었을 때 오차가 {m2:.2f} 이하로 나온 비율 {hits / NP:.3f}")
    gain = (e1 - e2).sort_values()
    print("  검색이 가장 도움이 된 시도:", ", ".join(f"{r} {gain[r]:+.2f}" for r in gain.index[::-1][:3]))
    print("  검색이 가장 해가 된 시도:  ", ", ".join(f"{r} {gain[r]:+.2f}" for r in gain.index[:3]))

    print("\n(5) 창을 바꿔 보기: 선거 전 1 / 4 / 8주")
    for w in WINDOWS:
        a22, a25 = load_search(data, "2022", w), load_search(data, "2025", w)
        if a22 is None or a25 is None: print(f"  {w}주: 자료 없음"); continue
        U = pd.DataFrame({"득표22": v22, "득표25": v25, "검색25": a25}).dropna()
        mw, _ = loo_mae(U, ["득표22", "검색25"])
        print(f"  {w}주: 2022 상관 {a22.corr(v22):.2f}, 2025 상관 {a25.corr(v25):.2f}, 기준+검색 LOO 오차 {mw:.2f} (기준 {m1:.2f})")

    T.to_csv(os.path.join(data, f"p14_regions_w{a.weeks}.csv"))
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        plt.rcParams["font.family"] = next((f for f in ["Malgun Gothic", "NanumGothic", "AppleGothic", "Noto Sans CJK KR", "Noto Sans CJK JP"]
                                            if f in {x.name for x in matplotlib.font_manager.fontManager.ttflist}), "DejaVu Sans")
        plt.rcParams["axes.unicode_minus"] = False
        if "DejaVu Sans" in list(plt.rcParams["font.family"]):
            import warnings; warnings.filterwarnings("ignore", message="Glyph")
            print("(한글 글꼴 없음: sudo apt-get install -y fonts-nanum && rm -rf ~/.cache/matplotlib)")
        fig, ax = plt.subplots(1, 2, figsize=(10, 4.4))
        for yr, col_v, col_s, mk in (("2022", "득표22", "검색22", "o"), ("2025", "득표25", "검색25", "s")):
            ax[0].scatter(T[col_v], T[col_s], marker=mk, label=yr, alpha=.8)
        for r in T.index: ax[0].annotate(r, (T.loc[r, "득표25"], T.loc[r, "검색25"]), fontsize=7)
        ax[0].plot([0, 100], [0, 100], "k--", lw=.8); ax[0].axhline(50, color="grey", lw=.5); ax[0].axvline(50, color="grey", lw=.5)
        ax[0].set_xlabel("이재명 득표 점유율 %"); ax[0].set_ylabel("이재명 검색 점유율 %"); ax[0].legend(fontsize=8)
        ax[0].set_title(f"시도별 득표와 검색 (선거 전 {a.weeks}주)", fontsize=10)
        ax[1].scatter(T["득표변화"], T["검색변화"])
        for r in T.index: ax[1].annotate(r, (T.loc[r, "득표변화"], T.loc[r, "검색변화"]), fontsize=7)
        ax[1].axhline(0, color="grey", lw=.5); ax[1].axvline(0, color="grey", lw=.5)
        ax[1].set_xlabel("득표 변화 2022→2025 (%p)"); ax[1].set_ylabel("검색 변화 (%p)"); ax[1].set_title("시도별 변화끼리", fontsize=10)
        fig.tight_layout(); fig.savefig(os.path.join(data, f"fig_ch14_w{a.weeks}.png"), dpi=150)
        print(f"\n저장: data/p14_regions_w{a.weeks}.csv, data/fig_ch14_w{a.weeks}.png")
    except Exception as e:
        print("그림 생략:", safe_error(e))


if __name__ == "__main__":
    main()
