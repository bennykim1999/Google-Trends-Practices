"""4장 실습: 구글 트렌드의 잘못된 사용.
  실습 4-1  2012~2013년 독감철의 CDC 실제값, 구글 독감 트렌드 당시 추정치, 'flu' 검색을 한 그림에 겹친다.
  실습 4-22  2004~2008년 'high school basketball' 검색이 독감 곡선과 얼마나 닮았는지, 계절을 빼면 어떻게 되는지 본다.

자료는 모두 코드가 받는다. data/ 에 저장하고, 있으면 다시 받지 않는다.
  CDC 독감 유사 질환 비율(wILI), 구글 독감 트렌드 추정치 : 카네기멜런 델파이 Epidata API
  'flu', 'high school basketball' 검색                      : 구글 트렌드 (pytrends, 비공식)

실행:
  cd ch04_google_flu_trends && python ch04_google_flu_trends.py
출력: data/fig1_2013.png, data/fig2_hsb.png, data/season_2012_13.csv, data/season_2004_08.csv, 화면에 기록표 값
"""
import argparse, json, os, sys, time, urllib.request
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DELPHI = "https://api.delphi.cmu.edu/epidata"


def ew2date(ew):
    """CDC 역학 주 번호(예 201301) -> 그 주가 시작하는 일요일 날짜."""
    y, w = divmod(int(ew), 100)
    jan4 = pd.Timestamp(year=y, month=1, day=4)
    start = jan4 - pd.Timedelta(days=(jan4.weekday() + 1) % 7)
    return start + pd.Timedelta(weeks=w - 1)


def delphi(endpoint, params, path, tries=3):
    """델파이 API 를 받아 CSV 로 저장. 파일이 있으면 그것을 읽는다."""
    if os.path.exists(path):
        return pd.read_csv(path)
    url = f"{DELPHI}/{endpoint}/?" + "&".join(f"{k}={v}" for k, v in params.items())
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                j = json.load(r)
            if j.get("result") != 1:
                sys.exit(f"델파이 응답 오류: {j.get('message')}")
            df = pd.DataFrame(j["epidata"]); df.to_csv(path, index=False)
            print("델파이 받음:", os.path.basename(path), len(df), "행")
            return df
        except Exception as e:
            print(f"델파이 실패({str(e)[:50]}), 다시 {k + 1}/{tries}"); time.sleep(5)
    sys.exit(f"델파이를 못 받았습니다. 브라우저에서 {url} 을 열어 JSON 을 {path} 옆에 저장해 두세요.")


def gtrends(terms, geo, timeframe, path, tries=4, pause=10):
    """구글 트렌드를 pytrends 로 받아 CSV 로 저장. 파일이 있으면 그것을 읽는다."""
    if os.path.exists(path):
        df = pd.read_csv(path, parse_dates=["date"]).set_index("date")
        return df
    try:
        from pytrends.request import TrendReq
    except ImportError:
        sys.exit("pytrends 가 없습니다: pip install pytrends")
    pt = TrendReq(hl="en-US", tz=540)
    for k in range(tries):
        try:
            pt.build_payload(terms, geo=geo, timeframe=timeframe)
            df = pt.interest_over_time()
            if df.empty:
                sys.exit(f"구글 트렌드 자료 없음: {terms} {timeframe}")
            df = df[terms]; df.index.name = "date"; df.to_csv(path)
            print("구글 트렌드 받음:", os.path.basename(path), len(df), "행")
            time.sleep(pause)
            return df
        except Exception as e:
            w = pause * (2 ** k); print(f"구글 트렌드 실패({str(e)[:50]}), {w}초 뒤 다시"); time.sleep(w)
    sys.exit("구글 트렌드를 못 받았습니다. 화면에서 받은 CSV 를 data/ 에 같은 이름으로 넣으세요.")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default="data"); a = ap.parse_args()
    D = a.dir; os.makedirs(D, exist_ok=True)

    # ---------- 실습 1 ----------
    cdc = delphi("fluview", {"regions": "nat", "epiweeks": "201240-201320"}, f"{D}/cdc_2012_13.csv")
    gft = delphi("gft", {"locations": "nat", "epiweeks": "201240-201320"}, f"{D}/gft_2012_13.csv")
    flu = gtrends(["flu"], "US", "2012-09-30 2013-05-18", f"{D}/gt_flu_daily_2012_13.csv")

    cdc["week"] = cdc.epiweek.map(ew2date); cdc = cdc.set_index("week")
    gft["week"] = gft.epiweek.map(ew2date); gft = gft.set_index("week"); gft["gft"] = gft["num"] / 1000
    daily = flu["flu"]
    wk = daily.resample("W-SAT").mean(); wk.index = wk.index - pd.Timedelta(days=6)   # 일요일 시작 주로
    S = cdc[["wili"]].join(gft[["gft"]]).join(wk.rename("gt_flu")); S["ratio"] = S.gft / S.wili
    S.to_csv(f"{D}/season_2012_13.csv")
    pk = S.gft.idxmax()
    print("\n[실습 1] 2012~2013년 독감철")
    print(f"  구글 추정 정점 {pk.date()}: 추정 {S.gft[pk]:.2f}%  실제 {S.wili[pk]:.2f}%  배율 {S.ratio[pk]:.2f}")
    print(f"  12~2월 평균 배율 {S.loc['2012-12-02':'2013-02-24', 'ratio'].mean():.2f}   10~11월 평균 배율 {S.loc['2012-09-30':'2012-11-25', 'ratio'].mean():.2f}")
    print(f"  'flu' 일간 검색 정점 {daily.idxmax().date()} = {int(daily.max())}")
    print(f"  실제 정점 {S.wili.idxmax().date()} {S.wili.max():.2f}%")

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(S.index, S.wili, color="#1f4e79", lw=2, label="CDC ILI (%)")
    ax.plot(S.index, S.gft, color="#c0504d", lw=2, ls="--", label="Google Flu Trends estimate (%)")
    ax2 = ax.twinx(); ax2.plot(wk.index, wk.values, color="#888", lw=1, label="Google Trends 'flu' (weekly mean, 0-100)")
    ax.set_ylim(0, 11); ax2.set_ylim(0, 110); ax.axvline(pd.Timestamp("2013-01-09"), color="#f2c14e", lw=6, alpha=.5)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper left"); ax.grid(alpha=.3)
    ax.set_title("2012-13 flu season, US: actual vs estimate vs search", fontsize=10, loc="left")
    fig.tight_layout(); fig.savefig(f"{D}/fig1_2013.png", dpi=150)

    # ---------- 실습 2 ----------
    cdc2 = delphi("fluview", {"regions": "nat", "epiweeks": "200401-200812"}, f"{D}/cdc_2004_08.csv")
    g2 = gtrends(["high school basketball", "flu"], "US", "2004-01-04 2008-03-22", f"{D}/gt_hsb_flu_2004_08.csv")
    g2 = g2.rename(columns={"high school basketball": "hsb"})
    cdc2["week"] = cdc2.epiweek.map(ew2date)
    E = g2.join(cdc2.set_index("week")["wili"], how="inner")
    E["woy"] = E.index.isocalendar().week.values
    for c in ["hsb", "flu", "wili"]:
        E[c + "_ds"] = E[c] - E.groupby("woy")[c].transform("mean")
    E.to_csv(f"{D}/season_2004_08.csv")
    print("\n[실습 2] 2004~2008년, 주 수", len(E))
    print(f"  수준 상관: 고교 농구 {E.hsb.corr(E.wili):.2f}  'flu' {E.flu.corr(E.wili):.2f}")
    print(f"  계절 제거 뒤: 고교 농구 {E.hsb_ds.corr(E.wili_ds):.2f}  'flu' {E.flu_ds.corr(E.wili_ds):.2f}")
    for y in [2005, 2006, 2007, 2008]:
        s = E.loc[f"{y}-01-01":f"{y}-04-30"]
        print(f"  {y} 독감 정점 {s.wili.idxmax().date()}  고교 농구 정점 {s.hsb.idxmax().date()}  간격 {(s.hsb.idxmax() - s.wili.idxmax()).days // 7}주")
    for d in ["2004-10-10", "2005-10-09"]:
        if pd.Timestamp(d) in E.index:
            print(f"  {d} 'flu' 검색 {int(E.loc[d, 'flu'])}  실제 환자 {E.loc[d, 'wili']:.2f}%")

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(E.index, E.wili, color="#1f4e79", lw=2, label="CDC ILI (%)")
    ax2 = ax.twinx()
    ax2.plot(E.index, E.hsb, color="#2e8b57", lw=1.3, label="'high school basketball'")
    ax2.plot(E.index, E.flu, color="#c0504d", lw=1, alpha=.7, label="'flu'")
    ax.set_ylim(0, 7); ax2.set_ylim(0, 110)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper left"); ax.grid(alpha=.3)
    ax.set_title(f"2004-08, US: basketball season overlaps flu season (r = {E.hsb.corr(E.wili):.2f})", fontsize=10, loc="left")
    fig.tight_layout(); fig.savefig(f"{D}/fig2_hsb.png", dpi=150)
    print(f"\n저장: {D}/fig1_2013.png, {D}/fig2_hsb.png")


if __name__ == "__main__":
    main()
