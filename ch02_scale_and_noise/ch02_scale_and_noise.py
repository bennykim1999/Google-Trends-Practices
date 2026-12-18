"""2장 실습: 흔들림과 눈금. 같은 검색어를 창 길이를 달리해 받아 해상도·배율·날마다의 차이를 확인한다.

두 가지 방식으로 쓸 수 있다.
  (가) 화면에서 받은 CSV 를 data/ 에 둔다:
        kimchi_US_1y.csv, kimchi_US_3y.csv, kimchi_US_6y.csv          (창 길이 셋)
        kimchi_US_1y_YYYYMMDD.csv  ...  (같은 1년 창을 다른 날 받은 것, 둘 이상)
  (나) 코드로 받는다(pytrends, 비공식):
        python ch02_scale_and_noise.py --pull        # 오늘 날짜로 세 창을 받아 data/ 에 저장. 사흘 연속 실행한다
        python ch02_scale_and_noise.py               # 분석. (가)와 (나)의 파일을 모두 읽는다

출력: (1) 파일별 행 간격(해상도)  (2) 겹치는 주의 1년 vs 3년 상관과 배율  (3) 날마다의 차이(전체 평균, 마지막 주)
"""
import argparse, glob, os, re, sys, time, datetime as dt
import numpy as np
import pandas as pd

TERM, GEO = "kimchi", "US"
WINDOWS = {"1y": "today 12-m", "3y": None, "6y": None}     # 3y, 6y 는 맞춤 기간으로 만든다


def read_gt(path):
    s = pd.read_csv(path, skiprows=2)
    s.columns = ["date", "value"]
    s["value"] = pd.to_numeric(s["value"].astype(str).str.replace("<1", "0.5"), errors="coerce").fillna(0)
    s["date"] = pd.to_datetime(s["date"])
    return s.set_index("date")["value"]


def pull(dirpath, pause=10):
    try:
        from pytrends.request import TrendReq
    except ImportError:
        sys.exit("pytrends 가 없습니다: pip install pytrends")
    pt = TrendReq(hl="en-US", tz=540)
    today = dt.date.today()
    frames = {"1y": "today 12-m",
              "3y": f"{today - dt.timedelta(days=365*3)} {today}",
              "6y": f"{today - dt.timedelta(days=365*6)} {today}"}
    for k, tf in frames.items():
        f = os.path.join(dirpath, f"{TERM}_{GEO}_{k}_{today:%Y%m%d}.csv")
        if os.path.exists(f):
            print(k, ": 오늘 받은 파일이 이미 있음"); continue
        for t in range(4):
            try:
                pt.build_payload([TERM], geo=GEO, timeframe=tf)
                df = pt.interest_over_time()
                out = df[[TERM]].rename(columns={TERM: "value"})
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(f"Category: All categories\n\n")
                    out.to_csv(fh, index_label="Week")
                print(k, ": 받음", len(out), "행 ->", os.path.basename(f)); break
            except Exception as e:
                w = pause * (2 ** t); print(k, f": 실패({str(e)[:50]}), {w}초 뒤 다시"); time.sleep(w)
        time.sleep(pause)


def analyze(dirpath):
    files = sorted(glob.glob(os.path.join(dirpath, f"{TERM}_{GEO}_*.csv")))
    if not files:
        sys.exit(f"{dirpath} 에 {TERM}_{GEO}_*.csv 가 없습니다. --pull 로 받거나 화면에서 받은 CSV 를 넣으세요.")
    series = {os.path.basename(f)[:-4]: read_gt(f) for f in files}

    # (1) 해상도: 행 간격
    print("\n(1) 파일별 행 간격(일)")
    for name, s in series.items():
        gap = s.index.to_series().diff().dt.days.dropna()
        print(f"  {name:32s} 행 {len(s):4d}  간격 중앙값 {gap.median():5.1f}일  (첫 {s.index[0].date()} ~ 끝 {s.index[-1].date()})")

    # 창 길이별 대표 파일 하나씩 (날짜 꼬리가 있으면 가장 최근 것)
    def pick(win):
        c = [n for n in series if re.search(rf"_{win}(_\d{{8}})?$", n)]
        return sorted(c)[-1] if c else None
    n1, n3, n6 = pick("1y"), pick("3y"), pick("6y")

    # (2) 겹치는 주의 상관과 배율
    print("\n(2) 겹치는 주의 상관과 배율")
    if n1 and n3:
        a, b = series[n1], series[n3]
        j = pd.concat([a.rename("y1"), b.rename("y3")], axis=1, join="inner")
        if len(j) >= 8:
            r = j.y1.corr(j.y3)
            ratio = j.y1.sum() / j.y3.sum()                 # 7장의 합 비율
            print(f"  {n1} vs {n3}: 겹치는 주 {len(j)}개, 상관 {r:.3f}, 배율(1년합/3년합) {ratio:.3f}")
            print(f"  각 파일의 100인 주: 1년 {a.idxmax().date()}, 3년 {b.idxmax().date()}")
        else:
            print("  겹치는 주가 적습니다(날짜 정렬 확인).")
    if n3 and n6:
        a, b = series[n3], series[n6]
        bm = a.resample("MS").mean()                        # 3년 주간을 월 평균으로
        j = pd.concat([bm.rename("y3m"), b.rename("y6")], axis=1, join="inner").dropna()
        if len(j) >= 6:
            print(f"  {n3}(월 평균) vs {n6}: 겹치는 달 {len(j)}개, 상관 {j.y3m.corr(j.y6):.3f}, 배율 {j.y3m.sum()/j.y6.sum():.3f}")

    # (3) 날마다의 차이: 같은 창을 다른 날 받은 파일들
    print("\n(3) 같은 창을 다른 날 받은 값의 차이")
    for win in ["1y", "3y", "6y"]:
        pulls = sorted(n for n in series if re.search(rf"_{win}_\d{{8}}$", n))
        base = [n for n in series if re.fullmatch(rf"{TERM}_{GEO}_{win}", n)]
        names = base + pulls
        if len(names) < 2:
            continue
        M = pd.concat([series[n].rename(n) for n in names], axis=1, join="inner")
        diffs = M.diff(axis=1).iloc[:, 1:].abs()
        print(f"  {win}: 파일 {len(names)}개, 겹치는 행 {len(M)}")
        print(f"     행별 차이 평균 {diffs.values.mean():.2f}점, 최대 {diffs.values.max():.0f}점")
        print(f"     마지막 행({M.index[-1].date()}) 값: {M.iloc[-1].round(0).tolist()}  차이 {diffs.iloc[-1].mean():.1f}점")
        print(f"     마지막 행을 뺀 평균 차이 {diffs.iloc[:-1].values.mean():.2f}점")
        print(f"     파일 사이 상관 최소 {M.corr().values[np.triu_indices(len(names), 1)].min():.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data")
    ap.add_argument("--pull", action="store_true", help="오늘 날짜로 세 창을 받아 저장")
    a = ap.parse_args()
    os.makedirs(a.dir, exist_ok=True)
    if a.pull:
        pull(a.dir)
    analyze(a.dir)


if __name__ == "__main__":
    main()
