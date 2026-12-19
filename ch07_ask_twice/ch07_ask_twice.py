"""7장 실습: 같은 질문을 두 번 묻는다.
검색어 20개(검색량이 큰 말, 중간 말, 희소한 말을 섞음)를 사흘 연속 받아
  (1) 날마다 값이 얼마나 다른지 (검색량에 따라 흔들림이 어떻게 다른지)
  (2) 두 번 받아 평균한 값이 세 번째 값과 얼마나 가까운지
  (3) 막 끝난 주의 값이 2주 뒤에 얼마나 내려가는지
를 본다.

실행:
  python ch07_ask_twice.py --pull       # 오늘 날짜로 20개를 받아 data/pull_YYYYMMDD.csv 로 저장. 사흘 연속, 그리고 2주 뒤 한 번 더
  python ch07_ask_twice.py              # 분석 (pull 파일이 둘 이상이면 (1)(2), 2주 이상 떨어진 파일이 있으면 (3))
"""
import argparse, glob, os, sys, time, datetime as dt
import numpy as np
import pandas as pd

#GEO = "US"
TIMEFRAME = "today 12-m"          # 지난 12개월, 주간
# 검색량이 큰 말 / 중간 말 / 희소한 말. 나라를 바꾸면 말도 바꾼다.
#TERMS = ["kimchi", "korean drama", "bts", "korean food", "tteokbokki", "k-pop", "squid game", "bibimbap",
#         "korean skincare", "korean bbq", "samgyetang", "jjajangmyeon", "makgeolli", "hanbok", "korean webtoon",
#         "naengmyeon", "dalgona", "gochujang recipe", "hotteok", "sundubu jjigae"]
GEO = "BR"
TERMS = ["kimchi", "tteokbokki", "comida coreana", "topokki", "comidas coreanas", "receita kimchi",
         "kimchi coreano", "o que é kimchi",                                   # 이상 30% 이상(9장 실측)
         "kimchi jjigae", "how to make kimchi", "kimpa",                       # 10~30%
         "tteokbokki near me", "kimchi pancake", "queria morrer mas no céu não tem tteokbokki",
         "loja de comida coreana", "mukeunji", "restaurante de comida coreana",
         "comida coreana comprar", "como fazer tteokbokki", "kimchi coral island"]   # 10% 이하

def pull(dirpath, pause=6):
    try:
        from pytrends.request import TrendReq
    except ImportError:
        sys.exit("pytrends 가 없습니다: pip install pytrends")
    f = os.path.join(dirpath, f"pull_{dt.date.today():%Y%m%d}.csv")
    if os.path.exists(f):
        print("오늘 받은 파일이 이미 있습니다:", f); return
    pt = TrendReq(hl="en-US", tz=540)
    cols = {}
    for t in TERMS:
        for k in range(4):
            try:
                pt.build_payload([t], geo=GEO, timeframe=TIMEFRAME)       # 한 말씩 혼자 받는다
                df = pt.interest_over_time()
                cols[t] = df[t] if not df.empty else pd.Series(dtype=float)
                print(f"{t:22s} 받음 {len(cols[t])}행"); break
            except Exception as e:
                w = pause * (2 ** k); print(f"{t}: 실패({str(e)[:40]}), {w}초 뒤 다시"); time.sleep(w)
        time.sleep(pause)
    out = pd.DataFrame(cols); out.index.name = "week"
    out.to_csv(f); print("저장:", f)


def analyze(dirpath):
    files = sorted(glob.glob(os.path.join(dirpath, "pull_*.csv")))
    if not files:
        sys.exit("data/pull_*.csv 가 없습니다. --pull 로 받으세요.")
    pulls = {os.path.basename(f)[5:13]: pd.read_csv(f, parse_dates=["week"]).set_index("week") for f in files}
    dates = sorted(pulls)
    print("받은 날:", dates)
    if len(dates) < 2:
        print("비교하려면 다른 날 받은 파일이 하나 더 필요합니다."); return

    # 공통 주만 (각 파일의 마지막 주는 미완성이므로 따로 다룬다)
    common = sorted(set.intersection(*[set(p.index) for p in pulls.values()]))
    last = common[-1]; body = [w for w in common if w != last]
    terms = [t for t in TERMS if all(t in p.columns for p in pulls.values())]

    # (1) 검색량(양수 주 비율)에 따른 날마다의 흔들림
    rows = []
    for t in terms:
        M = pd.DataFrame({d: pulls[d].loc[body, t] for d in dates})
        pos = (M.mean(axis=1) > 0).mean()
        diff = M.diff(axis=1).iloc[:, 1:].abs().values
        corrs = M.corr().values[np.triu_indices(len(dates), 1)]
        row = dict(검색어=t, 양수주비율=round(pos * 100, 1), 평균=round(M.values.mean(), 1),
                   날사이차이=round(np.nanmean(diff), 2), 최대차이=int(np.nanmax(diff)), 날사이상관=round(np.nanmin(corrs), 3))
        # (2) 두 번 평균 vs 세 번째
        if len(dates) >= 3:
            avg2 = M[dates[:2]].mean(axis=1); third = M[dates[2]]
            row["두번평균vs셋째_상관"] = round(avg2.corr(third), 3) if third.std() > 0 else np.nan
            row["두번평균vs셋째_차이"] = round((avg2 - third).abs().mean(), 2)
        # (3) 마지막 주의 값이 날마다 어떻게 바뀌나
        row["마지막주값"] = " / ".join(str(int(pulls[d].loc[last, t])) for d in dates)
        rows.append(row)
    R = pd.DataFrame(rows).sort_values("양수주비율", ascending=False)
    pd.set_option("display.width", 200); print("\n(1)(2) 검색어별 흔들림  (마지막 주 제외, 주 %d개)" % len(body)); print(R.to_string(index=False))

    strong = R[R.양수주비율 >= 30]; rare = R[R.양수주비율 <= 10]
    print(f"\n  양수 주 30% 이상 {len(strong)}개: 날 사이 상관 중앙값 {strong.날사이상관.median():.3f}, 차이 평균 {strong.날사이차이.mean():.2f}점")
    if len(rare):
        print(f"  양수 주 10% 이하 {len(rare)}개: 날 사이 상관 중앙값 {rare.날사이상관.median():.3f}, 차이 평균 {rare.날사이차이.mean():.2f}점")
    if "두번평균vs셋째_상관" in R:
        print(f"  두 번 평균 vs 셋째: 30% 이상 말 상관 중앙값 {strong['두번평균vs셋째_상관'].median():.3f}" +
              (f", 10% 이하 말 {rare['두번평균vs셋째_상관'].median():.3f}" if len(rare) else ""))

    # (3) 2주 뒤에 같은 주의 값이 얼마나 내려갔나
    later = [(a, b) for a in dates for b in dates if (dt.datetime.strptime(b, "%Y%m%d") - dt.datetime.strptime(a, "%Y%m%d")).days >= 14]
    if later:
        a, b = later[0]
        wk_a = pulls[a].index[-2]          # a 시점에 '막 끝난 주'(마지막 행은 미완성이므로 그 앞 주)
        print(f"\n(3) {a}에 막 끝난 주({wk_a.date()})의 값이 {b}에는")
        for t in terms:
            va, vb = pulls[a].loc[wk_a, t], pulls[b].loc[wk_a, t] if wk_a in pulls[b].index else np.nan
            print(f"  {t:22s} {int(va):3d} -> {vb:5.0f}   ({(vb - va):+.0f})")
    else:
        print("\n(3) 2주 이상 떨어진 두 파일이 아직 없습니다. 2주 뒤 --pull 을 한 번 더 하세요.")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default="data"); ap.add_argument("--pull", action="store_true")
    a = ap.parse_args(); os.makedirs(a.dir, exist_ok=True)
    if a.pull: pull(a.dir)
    analyze(a.dir)


if __name__ == "__main__":
    main()
