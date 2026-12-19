"""8장 실습: 다섯 해를 한 줄로 잇기.
한 검색어를 30개월짜리 창 세 개(6개월씩 겹침)로 주간으로 받아 이어 붙이고,
같은 6년을 한 번에 받은 월간 값과 견준다.

실행:
  cd ch08_stitch_windows && python ch08_stitch_windows.py                 # kimchi, US
  python ch08_stitch_windows.py --term "kimchi jjigae" --geo BR          # 저신호 계열로 다시
출력: data/stitched_<term>_<geo>.csv, data/fig_<term>_<geo>.png, 화면에 배율과 비교 수치
"""
import argparse, os, sys, time, datetime as dt
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CAP = (1 / 3, 3.0)     # 배율 상한
MIN_NONZERO = 8        # 겹치는 주 가운데 0이 아닌 값이 이만큼 있어야 배율을 계산


def gt(term, geo, timeframe, path, pause=8, tries=4):
    if os.path.exists(path):
        s = pd.read_csv(path, parse_dates=["date"]).set_index("date")["value"]; return s
    from pytrends.request import TrendReq
    pt = TrendReq(hl="en-US", tz=540)
    for k in range(tries):
        try:
            pt.build_payload([term], geo=geo, timeframe=timeframe)
            df = pt.interest_over_time()
            if df.empty:                                   # 구글이 '자료 없음'을 준 창: 0으로 채워 두고 기록한다
                a_, b_ = timeframe.split(" ")
                idx = pd.date_range(a_, b_, freq="W-SUN")
                s = pd.Series(0.0, index=idx, name="value"); s.index.name = "date"
                s.to_csv(path); print("자료 없음(0으로 채움):", os.path.basename(path), timeframe)
                time.sleep(pause); return s
            s = df[term].rename("value"); s.index.name = "date"
            s.to_csv(path); print("받음:", os.path.basename(path), len(s), "행", "(" + timeframe + ")")
            time.sleep(pause); return s
        except Exception as e:
            w = pause * 2 ** k; print(f"실패({str(e)[:40]}), {w}초 뒤 다시"); time.sleep(w)
    sys.exit("구글 트렌드를 못 받았습니다. 화면에서 받은 CSV 를 같은 이름으로 넣으세요.")


def ratio_of(prev, new):
    """겹치는 주의 비율 중앙값. 0이 아닌 값이 모자라면 None."""
    j = pd.concat([prev.rename("p"), new.rename("n")], axis=1, join="inner")
    j = j[(j.p > 0) & (j.n > 0)]
    if len(j) < MIN_NONZERO:
        return None, len(j), np.nan
    r = (j.p / j.n).median()
    return r, len(j), (j.p.sum() / j.n.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--term", default="kimchi"); ap.add_argument("--geo", default="US"); ap.add_argument("--dir", default="data")
    a = ap.parse_args(); os.makedirs(a.dir, exist_ok=True)
    tag = f"{a.term.replace(' ', '_')}_{a.geo}"
    end = dt.date.today() - dt.timedelta(days=7)
    # 30개월 창 세 개, 6개월씩 겹침: [-72,-42], [-48,-18], [-24,0]  (5년 미만이라 주간으로 온다)
    def ym(m): return (pd.Timestamp(end) - pd.DateOffset(months=m)).date()
    wins = [(ym(72), ym(42)), (ym(48), ym(18)), (ym(24), end)]
    parts = [gt(a.term, a.geo, f"{s} {e}", f"{a.dir}/win{i+1}_{tag}.csv") for i, (s, e) in enumerate(wins)]
    long = gt(a.term, a.geo, f"{wins[0][0]} {end}", f"{a.dir}/long6y_{tag}.csv")      # 6년 한 번에 → 월간

    # 이어 붙이기: 첫 창을 기준으로 뒤 창에 배율을 곱한다
    stitched = parts[0].copy(); log = []
    for i in range(1, len(parts)):
        r, n, rsum = ratio_of(stitched, parts[i])
        note = ""
        if r is None:
            r, note = 1.0, f"0이 아닌 겹침 {n}개 < {MIN_NONZERO}, 배율 1 (겹침 늘려 다시 받거나 묶음으로)"
        elif not (CAP[0] <= r <= CAP[1]):
            note = f"상한에 걸림 ({r:.2f} → {min(max(r, CAP[0]), CAP[1]):.2f})"; r = min(max(r, CAP[0]), CAP[1])
        scaled = parts[i] * r
        log.append(dict(창=i + 1, 겹침주=n, 비율중앙값=round(r, 3), 합비율=round(rsum, 3) if rsum == rsum else None, 비고=note))
        # 겹치는 주는 기준(앞) 값을 두고, 새 주만 붙인다
        stitched = pd.concat([stitched, scaled[~scaled.index.isin(stitched.index)]])
    stitched = stitched.sort_index()
    print("\n배율 기록"); print(pd.DataFrame(log).to_string(index=False))

    # 6년 월간과 비교: 이어 붙인 주간을 월 평균으로, 둘 다 자기 최대를 100으로 다시 맞춰 모양만 견준다
    m = stitched.resample("MS").mean(); L = long.copy()
    j = pd.concat([m.rename("stitched"), L.rename("long")], axis=1, join="inner").dropna()
    if j.long.max() == 0 or j.stitched.max() == 0:
        print("\n6년 월간 또는 이어 붙인 계열이 모두 0이라 비교할 수 없습니다. 저신호 계열은 9장의 묶음으로 간다.")
        stitched.rename("value").to_csv(f"{a.dir}/stitched_{tag}.csv"); return
    j["stitched_n"] = j.stitched / j.stitched.max() * 100; j["long_n"] = j.long / j.long.max() * 100
    print(f"\n6년 월간과 비교: 겹치는 달 {len(j)}  상관 {j.stitched.corr(j.long):.3f}  "
          f"최대 차이(각각 100으로 맞춘 뒤) {(j.stitched_n - j.long_n).abs().max():.1f}점  "
          f"가장 어긋난 달 {(j.stitched_n - j.long_n).abs().idxmax().date()}")
    # 창 경계에서의 어긋남
    for i, (s, e) in enumerate(wins[1:], start=2):
        b = pd.Timestamp(s) + pd.DateOffset(months=3)
        near = (j.stitched_n - j.long_n).abs().loc[b - pd.DateOffset(months=2): b + pd.DateOffset(months=2)]
        if len(near): print(f"  창 {i} 경계 부근({b.date()} ±2개월) 평균 차이 {near.mean():.1f}점")

    stitched.rename("value").to_csv(f"{a.dir}/stitched_{tag}.csv")
    fig, ax = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    for i, p in enumerate(parts): ax[0].plot(p.index, p.values, lw=.8, label=f"window {i+1} (raw)")
    ax[0].legend(fontsize=7); ax[0].set_title(f"{a.term} / {a.geo}: three 30-month windows as received (each has its own 100)", fontsize=9, loc="left")
    ax[1].plot(stitched.index, stitched.values, lw=.8, color="#1f4e79", label="stitched weekly (ratio median, cap 1/3-3)")
    ax[1].plot(j.index, j.long / j.long.max() * stitched.max(), lw=1.5, color="#c0504d", alpha=.7, label="6-year monthly, one request (rescaled)")
    ax[1].legend(fontsize=7); ax[1].grid(alpha=.3); ax[0].grid(alpha=.3)
    fig.tight_layout(); fig.savefig(f"{a.dir}/fig_{tag}.png", dpi=150); print("저장:", f"{a.dir}/fig_{tag}.png")


if __name__ == "__main__":
    main()