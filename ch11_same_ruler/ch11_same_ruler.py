"""11장 실습: 한 산업의 사전을 여러 나라에 같은 규칙·같은 노력으로 만들고, 다른 것은 기록해 공시한다.

같은 규칙: 씨앗 3개 → 관련 검색어(인기 10 + 급상승 5) → 시험 상한 안에서 혼자 받기 → 양수 주 비율 판정(단독 20%, 뭉치 2%)
같은 노력: 나라마다 씨앗 수·시험 상한·판정 문턱을 같게 두고, 감수는 같은 양식(OK / NOT OK / 이유)으로 받는다.
공시: 나라마다 후보 수, 시험 수, 판정 수, 감수에서 뺀 수, 감수자 수와 일치도, 인터넷 이용률, 구글 점유율을 한 표에 적는다.

사용:
  python ch11_same_ruler.py --pull                 # 세 나라 받기 + 분석 (요청 사이 8초, 15분쯤)
  python ch11_same_ruler.py --pull --geo JP        # 한 나라만 받기
  python ch11_same_ruler.py                        # 받아 둔 data/ 로 분석만
감수: 분석을 한 번 돌리면 review/<GEO>_template.csv 가 생긴다. 감수자마다 복사해 판정(OK/NOT)과 이유를 적고
      review/<GEO>.csv 로 합쳐 두면(열: 후보, 감수자, 판정, 이유) 다음 분석에서 다수결과 일치도를 계산한다.
"""
import argparse, os, sys, time, re, json, itertools
import pandas as pd
import numpy as np

# 나라별 씨앗. 토픽이 있으면 토픽 ID(/m/…)를, 없으면 그 나라 말의 검색어를 쓴다.
SEEDS = {
    "BR": ["kimchi", "tteokbokki", "comida coreana"],
    "US": ["kimchi", "tteokbokki", "korean food"],
    "JP": ["キムチ", "トッポギ", "韓国料理"],
}
ISO3 = {"BR": "BRA", "US": "USA", "JP": "JPN", "GB": "GBR", "IN": "IND", "DE": "DEU", "FR": "FRA", "MX": "MEX", "ID": "IDN", "VN": "VNM"}
SHARE_DEFAULT = {"US": .87, "GB": .92, "JP": .76, "VN": .94, "SA": .96, "TW": .90, "PH": .95, "DE": .89,
                 "IN": .98, "BR": .95, "ID": .95, "CA": .90, "FR": .90, "MX": .95, "HK": .85}   # StatCounter 2024 (ch01과 같음)
TOP, RISING = 10, 5          # 씨앗마다 받는 관련 검색어 수
TEST_CAP = 30                # 나라마다 시험하는 후보 상한 (같은 노력)
UPPER, LOWER = 0.20, 0.02
DUP_CORR, EVENT_TOP4 = 0.90, 0.50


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
            return pd.DataFrame(columns=kws) if df is None or df.empty else df.drop(columns=["isPartial"], errors="ignore")[kws]
        except TooManyRequestsError:
            print("  429: 잠시 쉬고 다시", file=sys.stderr); time.sleep(60 * (k + 1))
        except Exception as e:
            print("  오류:", safe_error(e), file=sys.stderr); time.sleep(10)
    return None


def pull(a, out, geos):
    from pytrends.request import TrendReq
    pt = TrendReq(hl="en-US", tz=540)
    os.makedirs(out, exist_ok=True)
    for geo in geos:
        seeds = SEEDS[geo]; rows, cands = [], []
        print(f"\n[{geo}] 씨앗 {seeds}")
        for s in seeds:
            rq = gt(pt, [s], geo, a.timeframe, "related"); time.sleep(a.pause)
            if not rq or s not in rq:
                print("  관련 검색어 없음:", s); continue
            for kind, n in (("top", TOP), ("rising", RISING)):
                d = rq[s].get(kind)
                if d is None or d.empty: continue
                for _, r in d.head(n).iterrows():
                    rows.append(dict(seed=s, kind=kind, query=r["query"], value=r["value"])); cands.append(r["query"])
        pd.DataFrame(rows).to_csv(os.path.join(out, f"{geo}_related.csv"), index=False)
        seen, uniq = set(), []
        for c in cands:
            if c not in seen and c not in seeds and c not in a.exclude:
                seen.add(c); uniq.append(c)
        n_all = len(uniq)
        # 같은 노력: 상한까지만 시험하되, 씨앗마다 돌아가며 하나씩 뽑는다(라운드 로빈).
        # 씨앗 순서대로 자르면 셋째 씨앗의 후보가 통째로 빠진다(2026-12-19 실측에서 확인).
        by_seed = {sd: [] for sd in seeds}
        for r_ in rows:
            if r_["query"] in uniq and r_["query"] not in by_seed[r_["seed"]]:
                by_seed[r_["seed"]].append(r_["query"])
        picked, taken = [], set()
        while len(picked) < min(TEST_CAP, n_all):
            moved = False
            for sd in seeds:
                while by_seed[sd] and by_seed[sd][0] in taken: by_seed[sd].pop(0)
                if by_seed[sd] and len(picked) < TEST_CAP:
                    q = by_seed[sd].pop(0); picked.append(q); taken.add(q); moved = True
            if not moved: break
        uniq = picked
        print(f"  후보 {n_all}개, 시험 {len(uniq)}개 (상한 {TEST_CAP})")
        single = {}
        for t in seeds + uniq:
            df = gt(pt, [t], geo, a.timeframe); time.sleep(a.pause)
            single[t] = df[t] if df is not None and not df.empty else pd.Series(dtype=float)
            print(f"  혼자: {t:36s} 양수 주 {(single[t] > 0).sum() if len(single[t]) else '자료 없음'}")
        pd.DataFrame(single).to_csv(os.path.join(out, f"{geo}_single.csv"))
        json.dump({"candidates_total": n_all, "tested": len(uniq), "untested": [c for c in cands if c not in uniq and c not in seeds and c not in a.exclude]}, open(os.path.join(out, f"{geo}_meta.json"), "w"))


def worldbank(geos):
    try:
        import urllib.request
        codes = ";".join(ISO3[g] for g in geos if g in ISO3)
        url = f"https://api.worldbank.org/v2/country/{codes}/indicator/IT.NET.USER.ZS?date=2015:2024&format=json&per_page=500"
        data = json.load(urllib.request.urlopen(url, timeout=60))[1]
        rev = {v: k for k, v in ISO3.items()}; out = {}
        for d in data:
            if d["value"] is not None:
                g = rev[d["countryiso3code"]]
                if g not in out or int(d["date"]) > out[g][0]: out[g] = (int(d["date"]), round(d["value"], 1))
        return {g: f"{v[1]} ({v[0]})" for g, v in out.items()}
    except Exception as e:
        print("세계은행 자료를 못 받았습니다:", safe_error(e)); return {}


def judge(df, seeds, exclude):
    df = df.fillna(0); cands = [c for c in df.columns if c not in seeds and c not in exclude]
    rows = []
    for c in cands:
        s = df[c]; p = (s > 0).mean()
        corr = max(s.corr(df[k]) for k in seeds if df[k].std() > 0) if s.std() > 0 else np.nan
        cls = "단독" if p >= UPPER else ("뭉치" if p >= LOWER else "제외")
        last = s.values[-52:]; top4 = np.sort(last)[-4:].sum() / max(last.sum(), 1)
        flag = []
        if corr >= DUP_CORR: flag.append(f"중복 {corr:.2f}")
        if top4 >= EVENT_TOP4 and (s > 0).sum() > 4: flag.append(f"사건어 {top4*100:.0f}%")
        rows.append(dict(후보=c, 양수주=int((s > 0).sum()), 비율=round(p * 100, 1), 씨앗상관=round(corr, 2), 판정=cls, 비고="; ".join(flag)))
    return pd.DataFrame(rows).sort_values("비율", ascending=False)


def review(geo, res):
    """review/<GEO>.csv: 후보, 감수자, 판정(OK/NOT), 이유. 다수결 OK만 남기고 일치도를 돌려준다."""
    os.makedirs("review", exist_ok=True)
    tpl = os.path.join("review", f"{geo}_template.csv")
    if not os.path.exists(tpl):
        pd.DataFrame({"후보": res.후보, "감수자": "", "판정": "", "이유": ""}).to_csv(tpl, index=False)
    f = os.path.join("review", f"{geo}.csv")
    if not os.path.exists(f):
        return res.assign(감수="(없음)"), dict(n_reviewers=0, agreement=np.nan, kappa=np.nan, removed=0)
    rv = pd.read_csv(f).dropna(subset=["판정"])
    rv["ok"] = rv.판정.astype(str).str.strip().str.upper().str.startswith("OK")
    piv = rv.pivot_table(index="후보", columns="감수자", values="ok", aggfunc="first")
    maj = piv.mean(axis=1) > 0.5
    agree = (piv.nunique(axis=1) == 1).mean() if piv.shape[1] > 1 else np.nan
    kappas = []
    for a_, b_ in itertools.combinations(piv.columns, 2):
        x = piv[[a_, b_]].dropna()
        if len(x) == 0: continue
        po = (x[a_] == x[b_]).mean(); pa, pb = x[a_].mean(), x[b_].mean(); pe = pa * pb + (1 - pa) * (1 - pb)
        kappas.append((po - pe) / (1 - pe) if pe < 1 else np.nan)
    res = res.assign(감수=res.후보.map(lambda c: "OK" if maj.get(c, True) else "NOT OK"))
    removed = int((res.감수 == "NOT OK").sum())
    return res, dict(n_reviewers=int(piv.shape[1]), agreement=round(agree * 100, 1) if agree == agree else np.nan,
                     kappa=round(float(np.nanmean(kappas)), 2) if kappas else np.nan, removed=removed)


def analyze(a, out, geos):
    wb = worldbank(geos); disc = []
    for geo in geos:
        f = os.path.join(out, f"{geo}_single.csv")
        if not os.path.exists(f):
            print(f"[{geo}] data 없음. --pull 로 먼저 받으세요."); continue
        df = pd.read_csv(f, index_col=0, parse_dates=True)
        if a.drop_last: df = df.iloc[:-a.drop_last]
        meta = json.load(open(os.path.join(out, f"{geo}_meta.json"))) if os.path.exists(os.path.join(out, f"{geo}_meta.json")) else {}
        seeds = [s for s in SEEDS[geo] if s in df.columns]
        empty = [c for c in df.columns if df[c].isna().all()]
        res = judge(df, seeds, a.exclude)
        res, rv = review(geo, res)
        print(f"\n[{geo}] 씨앗 {seeds}  후보 {meta.get('candidates_total','?')}  시험 {meta.get('tested', len(res))}  자료 없음 {len(empty)}")
        print(res.to_string(index=False))
        keep = res[res.감수 != "NOT OK"]
        cnt = keep.판정.value_counts().to_dict()
        members = keep[keep.판정 == "뭉치"].후보.tolist()
        B = df.fillna(0)[members].sum(axis=1) if members else pd.Series(dtype=float)
        bpos = round((B > 0).mean() * 100, 1) if len(B) else np.nan
        print(f"  감수 뒤: 단독 {cnt.get('단독',0)} / 뭉치 {cnt.get('뭉치',0)} / 제외 {cnt.get('제외',0)}; 뭉치 {len(members)}개 양수 주 {bpos}%; "
              f"감수자 {rv['n_reviewers']}명 일치 {rv['agreement']}% κ {rv['kappa']}, 감수로 뺀 말 {rv['removed']}")
        res.to_csv(os.path.join(out, f"{geo}_judgement.csv"), index=False)
        disc.append({"나라": geo, "씨앗": " / ".join(seeds), "후보 수": meta.get("candidates_total", "?"), "시험 수": meta.get("tested", len(res)),
                     "자료 없음": len(empty), "단독": cnt.get("단독", 0), "뭉치": cnt.get("뭉치", 0), "제외": cnt.get("제외", 0),
                     "감수로 뺀 말": rv["removed"], "감수자 수": rv["n_reviewers"], "감수 일치 %": rv["agreement"], "κ": rv["kappa"],
                     "뭉치 양수 주 %": bpos, "인터넷 이용률 % (연도)": wb.get(geo, "?"), "구글 점유율 2024": SHARE_DEFAULT.get(geo, "?"),
                     "판정 문턱": f"{int(UPPER*100)}/{int(LOWER*100)}%", "시험 상한": TEST_CAP})
    if disc:
        D = pd.DataFrame(disc).set_index("나라").T
        print("\n공시표 (같은 규칙·같은 노력, 다른 것은 적는다)"); print(D.to_string())
        D.to_csv(os.path.join(out, "disclosure.csv"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true")
    ap.add_argument("--geo", nargs="*", default=list(SEEDS.keys()))
    ap.add_argument("--timeframe", default="today 5-y")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--pause", type=float, default=8)
    ap.add_argument("--drop-last", type=int, default=0)
    ap.add_argument("--out", default="data")
    a = ap.parse_args()
    if a.pull: pull(a, a.out, a.geo)
    analyze(a, a.out, a.geo)
