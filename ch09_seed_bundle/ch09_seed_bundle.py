"""9장 실습: 씨앗 검색어 3개로 후보를 받고, 양수 주 비율로 단독(20%)·뭉치(2%)·제외를 나눠 뭉치 계열을 만든다.

사용:
  python ch09_seed_bundle.py --pull                 # (1) 씨앗마다 관련 검색어 받기 (2) 후보+씨앗을 혼자 받기 → data/
  python ch09_seed_bundle.py                        # 받아 둔 data/ 로 분석만
  python ch09_seed_bundle.py --exclude "walmart near me" "kimchi coral island"   # 감수에서 뺀 말
  python ch09_seed_bundle.py --candidates my_list.txt                            # 후보 목록을 직접 줄 때(한 줄에 하나)
옵션: --geo BR  --timeframe "today 5-y"  --seeds kimchi tteokbokki "comida coreana"  --pause 8  --top 10 --rising 5
손으로 받은 CSV를 쓰려면 gt_csv/<후보이름>.csv (구글 트렌드 multiTimeline.csv 를 이름만 바꾼 것) 로 두고 --manual 을 붙인다.
"""
import argparse, os, sys, time, re, glob
import pandas as pd
import numpy as np

UPPER, LOWER = 0.20, 0.02        # 단독 / 뭉치 문턱 (양수 주 비율)
DUP_CORR = 0.90                  # 씨앗과 상관이 이 이상이면 '같은 사건의 변형' 표시
EVENT_TOP4 = 0.50                # 최근 52주 중 큰 4주의 합이 절반을 넘으면 사건어


def safe_error(e):
    s = str(e); s = re.sub(r"key=[^&\s]+", "key=***", s); return re.sub(r"https?://\S+", "<url>", s)


def gt(pt, kws, geo, timeframe, what="iot"):
    from pytrends.exceptions import TooManyRequestsError
    for k in range(3):
        try:
            pt.build_payload(kws, geo=geo, timeframe=timeframe)
            if what == "related":
                return pt.related_queries()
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
    pt = TrendReq(hl="en-US", tz=540)
    os.makedirs(out, exist_ok=True)
    stamp = time.strftime("%Y%m%d")
    # (1) 후보 받기
    if a.candidates:
        cands = [l.strip() for l in open(a.candidates, encoding="utf-8") if l.strip()]
        print("후보 목록 파일:", len(cands), "개")
    else:
        rows, cands = [], []
        for s in a.seeds:
            rq = gt(pt, [s], a.geo, a.timeframe, "related"); time.sleep(a.pause)
            if not rq or s not in rq:
                print("관련 검색어 없음:", s); continue
            for kind, n in (("top", a.top), ("rising", a.rising)):
                d = rq[s].get(kind)
                if d is None or d.empty:
                    continue
                for _, r in d.head(n).iterrows():
                    rows.append(dict(seed=s, kind=kind, query=r["query"], value=r["value"]))
                    cands.append(r["query"])
            got = {k: sum(1 for r in rows if r["seed"] == s and r["kind"] == k) for k in ("top", "rising")}
            print(f"씨앗 {s}: 인기 {got['top']}개, 급상승 {got['rising']}개")
        pd.DataFrame(rows).to_csv(os.path.join(out, f"related_{stamp}.csv"), index=False)
    seen, uniq = set(), []
    for c in cands:
        if c not in seen and c not in a.seeds and c not in a.exclude:
            seen.add(c); uniq.append(c)
    print(f"후보 {len(uniq)}개 (중복·씨앗·제외 뺀 뒤)")
    # (2) 씨앗 + 후보를 하나씩 혼자 받기
    single = {}
    for t in list(a.seeds) + uniq:
        df = gt(pt, [t], a.geo, a.timeframe); time.sleep(a.pause)
        single[t] = df[t] if df is not None and not df.empty else pd.Series(dtype=float)
        print(f"  혼자: {t:40s} 양수 주 {(single[t] > 0).sum() if len(single[t]) else '자료 없음'}")
    pd.DataFrame(single).to_csv(os.path.join(out, f"single_{stamp}.csv"))
    print("저장:", out)


def load_manual(a):
    series = {}
    for f in glob.glob("gt_csv/*.csv"):
        name = os.path.basename(f)[:-4]
        s = pd.read_csv(f, skiprows=2); s.columns = ["week", "value"]
        s["value"] = pd.to_numeric(s["value"].astype(str).str.replace("<1", "0"), errors="coerce").fillna(0)
        series[name] = s.set_index(pd.to_datetime(s["week"]))["value"]
    return pd.DataFrame(series)


def latest(out, prefix):
    fs = sorted(f for f in os.listdir(out) if f.startswith(prefix) and f.endswith(".csv"))
    return os.path.join(out, fs[-1]) if fs else None


def analyze(a, out):
    if a.manual:
        df = load_manual(a)
    else:
        f = latest(out, "single_")
        if not f:
            sys.exit("data/single_*.csv 가 없습니다. --pull 로 먼저 받으세요.")
        df = pd.read_csv(f, index_col=0, parse_dates=True)
    if a.drop_last:
        df = df.iloc[:-a.drop_last]            # 최근 주의 잠정값(7장)을 뺀다
    empty = [c for c in df.columns if df[c].isna().all()]
    df = df.fillna(0)
    seeds = [s for s in a.seeds if s in df.columns]
    cands = [c for c in df.columns if c not in seeds and c not in a.exclude]
    n = len(df)
    print(f"주 {n}개, 씨앗 {len(seeds)}개, 후보 {len(cands)}개", f"(자료 없음 {len(empty)}개: {empty})" if empty else "")

    rows = []
    for c in cands:
        s = df[c]; p = (s > 0).mean()
        corr = max(s.corr(df[k]) for k in seeds) if seeds and s.std() > 0 else np.nan
        cls = "단독" if p >= UPPER else ("뭉치" if p >= LOWER else "제외")
        last = s.values[-52:]
        top4 = np.sort(last)[-4:].sum() / max(last.sum(), 1)
        flag = []
        if corr >= DUP_CORR: flag.append(f"씨앗과 중복(상관 {corr:.2f})")
        if top4 >= EVENT_TOP4 and p > 0: flag.append(f"사건어(4주/52주 {top4*100:.0f}%)")
        rows.append(dict(후보=c, 양수주=int((s > 0).sum()), 비율=round(p * 100, 1), 씨앗상관=round(corr, 2),
                         판정=cls, 비고="; ".join(flag)))
    res = pd.DataFrame(rows).sort_values("비율", ascending=False)
    print("\n(1) 후보 판정 (단독 ≥ 20%, 뭉치 ≥ 2%, 제외 < 2%)")
    print(res.to_string(index=False))
    print("판정 수:", res.판정.value_counts().to_dict())

    members = res[res.판정 == "뭉치"].후보.tolist()
    if not members:
        print("\n뭉치로 판정된 말이 없습니다."); res.to_csv(os.path.join(out, "judgement.csv"), index=False); return
    B = df[members].sum(axis=1)
    print(f"\n(2) 뭉치 계열: {len(members)}개 낱말의 합")
    print("   구성:", members)
    print(f"   양수 주 {(B > 0).sum()} / {n} = {(B > 0).mean()*100:.1f}%  (낱말 최대 {res[res.판정=='뭉치'].비율.max()}%)")
    for name, s in [("뭉치", B)] + [(m, df[m]) for m in members]:
        med = np.median(s[s > 0]) if (s > 0).any() else np.nan
        print(f"   {name[:40]:40s} 기준값(양수 주 중앙값) {med:6.1f}  최대/기준 {s.max()/med if med else np.nan:5.1f}")
    share = df[members].div(B.replace(0, np.nan), axis=0).fillna(0)
    peak = B.idxmax()
    print(f"\n(3) 기여 기록: 뭉치 최대 주 {peak.date()} 뭉치값 {int(B[peak])}:",
          {k: f"{v*100:.0f}%" for k, v in share.loc[peak].items() if v > 0})
    dup = res[(res.판정 == "뭉치") & (res.씨앗상관 >= DUP_CORR)].후보.tolist()
    if dup:
        rest = [m for m in members if m not in dup]
        print(f"   씨앗과 중복인 뭉치 낱말 {len(dup)}개: {dup}")
        print(f"   이들을 평균 하나로 줄인 뭉치: 양수 주 {((df[rest].sum(axis=1) + df[dup].mean(axis=1)) > 0).mean()*100:.1f}%, "
              f"최대 주의 중복 몫 {share.loc[peak, dup].sum()*100:.0f}% → 줄인 뒤 {(df[dup].mean(axis=1)[peak] / (df[rest].sum(axis=1)[peak] + df[dup].mean(axis=1)[peak]))*100:.0f}%")
    res.to_csv(os.path.join(out, "judgement.csv"), index=False)
    pd.DataFrame({"bundle": B}).to_csv(os.path.join(out, "bundle.csv"))
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        ex = res[res.판정 == "뭉치"].후보.tolist()[:2]
        fig, ax = plt.subplots(len(ex) + 1, 1, figsize=(8, 2.2 * (len(ex) + 1)), sharex=True)
        for i, m in enumerate(ex):
            ax[i].plot(df.index, df[m], lw=1, color="#888"); ax[i].set_title(f"single word: {m} ({res.set_index('후보').loc[m,'비율']}% positive weeks)", fontsize=9, loc="left")
        ax[-1].plot(B.index, B, lw=1.2, color="#1f4e79"); ax[-1].set_title(f"bundle of {len(members)} words ({(B>0).mean()*100:.1f}% positive weeks)", fontsize=9, loc="left")
        for x in ax: x.grid(alpha=.3); x.set_ylim(bottom=0)
        fig.tight_layout(); fig.savefig(os.path.join(out, "bundle_chart.png"), dpi=130)
        print("그림:", os.path.join(out, "bundle_chart.png"))
    except Exception as e:
        print("그림 생략:", safe_error(e))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true")
    ap.add_argument("--manual", action="store_true", help="gt_csv/ 의 손으로 받은 CSV를 쓴다")
    ap.add_argument("--geo", default="BR")
    ap.add_argument("--timeframe", default="today 5-y")
    ap.add_argument("--seeds", nargs="+", default=["kimchi", "tteokbokki", "comida coreana"])
    ap.add_argument("--exclude", nargs="*", default=[], help="1차 감수에서 뺀 말")
    ap.add_argument("--candidates", default=None, help="후보 목록 파일(한 줄에 하나). 주면 관련 검색어를 받지 않는다")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--rising", type=int, default=5)
    ap.add_argument("--pause", type=float, default=8)
    ap.add_argument("--drop-last", type=int, default=0, help="최근 n주를 잠정값으로 보고 뺀다")
    ap.add_argument("--out", default="data")
    a = ap.parse_args()
    if a.pull:
        pull(a, a.out)
    analyze(a, a.out)