"""1장 실습 3단계: 15개국 'Korean drama' 토픽을 겹쳐 그리고, 검색 이용자 몫을 계산해 나란히 그린다.

자료는 모두 원격에서 받는다. data/ 는 비어 있어도 된다.
  구글 트렌드   pytrends(비공식)로 나라별 토픽 /m/0740gt 를 2004-현재 월간으로 받아 data/kdrama_XX.csv 에 저장한다.
                이미 파일이 있으면 다시 받지 않는다(구글이 막으면 받은 데까지 저장되고, 다시 실행하면 이어서 받는다).
  세계은행     API 에서 바로 받는다. 막히면 data/worldbank.csv 를 넣는다.
  StatCounter  (선택) data/statcounter_XX.csv 가 있으면 연도별 값, 없으면 스크립트의 2024년 고정값.

실행:
  cd ch01_long_history && python ch01_kdrama_15c.py              # 15개국 전부
  python ch01_kdrama_15c.py --countries US,IN,JP               # 몇 나라만
  python ch01_kdrama_15c.py --no-fetch                         # 받지 않고 data/ 에 있는 것만 그린다
"""
import argparse, glob, json, os, sys, time, urllib.request
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ISO3 = {"US": "USA", "GB": "GBR", "JP": "JPN", "VN": "VNM", "SA": "SAU", "TW": "TWN", "PH": "PHL",
        "DE": "DEU", "IN": "IND", "BR": "BRA", "ID": "IDN", "CA": "CAN", "FR": "FRA", "MX": "MEX", "HK": "HKG"}
# StatCounter 가 없을 때 쓰는 구글 점유율 고정값 (2024년 연간, 소수). 받은 뒤 고치면 된다.
SHARE_DEFAULT = {"US": .87, "GB": .92, "JP": .76, "VN": .94, "SA": .96, "TW": .90, "PH": .95, "DE": .89,
                 "IN": .98, "BR": .95, "ID": .95, "CA": .90, "FR": .90, "MX": .95, "HK": .85}
# 세계은행에 없는 대만: TWNIC 연도별 인터넷 이용률(%)을 여기 적는다. 비어 있으면 대만은 오른쪽 그림에서 빠진다.
TAIWAN_NET = {}   # 예: {2004: 61.0, 2010: 71.5, 2016: 79.7, 2020: 88.0, 2024: 90.0}


TOPIC = "/m/0740gt"          # Korean drama 토픽
COUNTRIES = ["US", "GB", "JP", "VN", "SA", "TW", "PH", "DE", "IN", "BR", "ID", "CA", "FR", "MX", "HK"]


def fetch_gt(dirpath, countries, pause=8, tries=4):
    """구글 트렌드를 pytrends 로 받아 data/kdrama_XX.csv 로 저장한다. 있는 파일은 건너뛴다."""
    try:
        from pytrends.request import TrendReq
    except ImportError:
        sys.exit("pytrends 가 없습니다: pip install pytrends")
    pt = TrendReq(hl="en-US", tz=540) #, retries=2, backoff_factor=1)
    for cc in countries:
        f = os.path.join(dirpath, f"kdrama_{cc}.csv")
        if os.path.exists(f):
            continue
        for k in range(tries):
            try:
                pt.build_payload([TOPIC], geo=cc, timeframe="all")
                df = pt.interest_over_time()
                if df.empty:
                    print(cc, ": 자료 없음"); break
                out = df[[TOPIC]].rename(columns={TOPIC: "value"})
                with open(f, "w", encoding="utf-8") as fh:        # 구글 트렌드 CSV 와 같은 꼴(안내 2줄)로 저장
                    fh.write("Category: All categories\n\n")
                    out.to_csv(fh, index_label="Month")
                print(cc, ": 받음", len(out), "개월  (받은 날짜", time.strftime("%Y-%m-%d"), ")")
                break
            except Exception as e:
                wait = pause * (2 ** k)
                print(cc, f": 실패({str(e)[:60]}), {wait}초 뒤 다시")
                time.sleep(wait)
        time.sleep(pause)


def read_gt(path):
    s = pd.read_csv(path, skiprows=2)
    s.columns = ["month", "value"]
    s["value"] = pd.to_numeric(s["value"].astype(str).str.replace("<1", "0.5"), errors="coerce").fillna(0)
    s["month"] = pd.to_datetime(s["month"])
    return s.set_index("month")["value"]


def worldbank(dirpath, codes):
    """세계은행 인터넷 이용률(%). 파일이 있으면 파일, 없으면 API."""
    f = os.path.join(dirpath, "worldbank.csv")
    out = {}
    if os.path.exists(f):
        wb = pd.read_csv(f, skiprows=4).set_index("Country Code")
        for cc, c3 in codes.items():
            if c3 in wb.index:
                y = wb.loc[c3, [str(v) for v in range(2004, 2025)]].astype(float)
                out[cc] = pd.Series(y.values, index=[int(v) for v in y.index])
        return out
    url = ("https://api.worldbank.org/v2/country/" + ";".join(codes.values())
           + "/indicator/IT.NET.USER.ZS?date=2004:2024&format=json&per_page=1000")
    
    data = None
    for k in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = json.load(r)[1]
            break
        except Exception as e:
            print(f"세계은행 API 실패({str(e)[:40]}), 다시 시도 {k + 1}/3")
            time.sleep(5)
    if data is None:
        print("세계은행 자료 없이 왼쪽 그림만 그립니다. data/worldbank.csv 를 넣으면 오른쪽도 나옵니다.")
        return {}
            
    rev = {v: k for k, v in codes.items()}
    rows = [(rev[d["countryiso3code"]], int(d["date"]), d["value"]) for d in data if d["countryiso3code"] in rev and d["value"] is not None]
    df = pd.DataFrame(rows, columns=["cc", "year", "pct"])
    for cc, g in df.groupby("cc"):
        out[cc] = g.set_index("year")["pct"].sort_index()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data")
    ap.add_argument("--out", default=None)
    ap.add_argument("--countries", default=",".join(COUNTRIES), help="쉼표로 구분한 나라 코드")
    ap.add_argument("--no-fetch", action="store_true", help="원격으로 받지 않고 data/ 의 파일만 쓴다")
    a = ap.parse_args()
    os.makedirs(a.dir, exist_ok=True)
    if not a.no_fetch:
        fetch_gt(a.dir, [c.strip().upper() for c in a.countries.split(",")])
    out = a.out or os.path.join(a.dir, "ch01_kdrama_15c.png")

    # 1) 구글 트렌드 나라별 파일
    files = sorted(glob.glob(os.path.join(a.dir, "kdrama_*.csv")))
    if not files:
        sys.exit(f"{a.dir} 에 kdrama_XX.csv 가 하나도 없습니다. 구글이 막았으면 잠시 뒤 다시 실행하거나, 화면에서 받은 CSV 를 넣으세요.")
    gt = pd.DataFrame({os.path.basename(f).split("_")[1][:2].upper(): read_gt(f) for f in files})
    print("구글 트렌드:", list(gt.columns), gt.index.min().date(), "~", gt.index.max().date())

    # 2) 인터넷 이용률 (연 → 월)
    codes = {cc: ISO3[cc] for cc in gt.columns if cc in ISO3 and cc != "TW"}
    wbd = worldbank(a.dir, codes)
    if "TW" in gt.columns and TAIWAN_NET:
        wbd["TW"] = pd.Series(TAIWAN_NET)
    net = {}
    for cc, y in wbd.items():
        y = y.copy(); y.index = pd.to_datetime([f"{v}-01-01" for v in y.index])
        net[cc] = y.resample("MS").ffill() / 100
    net = pd.DataFrame(net).reindex(gt.index).ffill().bfill()

    # 3) 구글 점유율 (StatCounter 파일이 있으면 연도별, 없으면 고정값)
    share = {}
    for cc in gt.columns:
        f = os.path.join(a.dir, f"statcounter_{cc}.csv")
        if os.path.exists(f):
            sc = pd.read_csv(f); sc["Date"] = pd.to_datetime(sc["Date"])
            share[cc] = sc.set_index("Date")["Google"] / 100
        else:
            share[cc] = pd.Series(SHARE_DEFAULT.get(cc, .9), index=gt.index)
    share = pd.DataFrame(share).reindex(gt.index).bfill().ffill()
    fixed = [cc for cc in gt.columns if not os.path.exists(os.path.join(a.dir, f"statcounter_{cc}.csv"))]
    if fixed:
        print("StatCounter 파일이 없어 고정 점유율을 쓴 나라:", fixed)

    # 4) 검색 이용자 몫
    user_share = (net * share.reindex(columns=net.columns)).dropna(axis=1, how="all")

    # 5) 그림
    fig, ax = plt.subplots(1, 2, figsize=(14, 5))
    gt.rolling(12).mean().plot(ax=ax[0], legend=False, lw=1)
    ax[0].set_title("Korean drama topic, 2004~ (12-month average, each country 0~100)")
    user_share.plot(ax=ax[1], legend=False, lw=1)
    ax[1].set_title("Search-user share = internet users x Google share")
    for x in ax: x.grid(alpha=.3)
    fig.legend(gt.columns, ncol=8, loc="lower center", fontsize=8)
    plt.tight_layout(rect=[0, 0.08, 1, 1]); plt.savefig(out, dpi=150)
    gt.to_csv(os.path.join(a.dir, "gt_15c_monthly.csv")); user_share.to_csv(os.path.join(a.dir, "user_share_monthly.csv"))
    print("저장:", out)


if __name__ == "__main__":
    main()
