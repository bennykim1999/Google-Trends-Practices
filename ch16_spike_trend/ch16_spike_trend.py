"""16장 실습: 두 번의 급등은 바닥을 올렸는가 (한국 드라마 검색, 미국·일본·브라질·인도네시아).

본문의 물음 하나를 끝까지 따라간다. "2020년 초 영화 한 편의 수상, 2021년 가을 드라마 한 편의 흥행이 한국 콘텐츠 검색을
수십 배로 밀어 올렸고, 몇 달 뒤 값은 내려왔지만 사건 전의 바닥으로는 돌아가지 않았다." 정말 그런가, 그리고 그것이 관심의 변화인가.

  1단계  급등 재기 (주간 2018~2022): 사건마다 기준선, 배율, 오르는 데 걸린 주, 반감 주, 복귀 주
  2단계  급등 뒤 바닥 (주간): 사건 뒤 6~12개월의 바닥 ÷ 1년 앞 같은 철의 바닥. 같은 분야(Anime), 분야 밖(Weather)과 견줌
  3단계  20년의 바닥 (월간 2004~현재): 사건 달을 걷어낸 13개월 이동 중앙값, 비교어에 대한 비
  4단계  무엇이 바뀌었나: 비교어 / 인터넷 이용률(세계은행 API) / 구글 집계 변경일(2011·2016·2022년 1월, Chow 검정)

사용:
  python ch16_spike_trend.py --pull     # 토픽 확인 + 4개국 × 3토픽 × (주간 2018~2022, 월간 2004~) = 24번 + 세계은행
  python ch16_spike_trend.py            # 1~4단계
옵션: --countries US JP BR ID  --pause 8
"""
import argparse, os, sys, time, re, glob, json
import numpy as np
import pandas as pd

TOPICS = {"kdrama": ("Korean drama", "korean drama"),   # (찾을 말, 토픽을 못 찾을 때 쓸 검색어)
          "anime": ("Anime", "anime"),
          "weather": ("Weather", "weather")}
LABEL = {"kdrama": "한국 드라마", "anime": "애니메이션(같은 분야)", "weather": "날씨(분야 밖)"}
EVENTS = {"기생충 수상": "2020-02-09", "오징어 게임 공개": "2021-09-19"}       # 사건 주(일요일 시작)
TF_WEEKLY = "2018-01-07 2022-12-31"                                           # 5년 안이라 주별. 두 사건과 앞뒤 1년이 다 들어간다
GOOGLE_BREAKS = ["2011-01-01", "2016-01-01", "2022-01-01"]                    # 구글 트렌드 그래프의 집계 변경 표시. 그래프에서 확인한다
WB = {"US": "USA", "JP": "JPN", "BR": "BRA", "ID": "IDN", "IN": "IND", "MX": "MEX", "TH": "THA", "VN": "VNM"}


def safe_error(e):
    s = str(e); s = re.sub(r"key=[^&\s]+", "key=***", s); return re.sub(r"https?://\S+", "<url>", s)


# ---------------------------------------------------------------- 받기
def gt(pt, kw, geo, tf):
    from pytrends.exceptions import TooManyRequestsError
    for k in range(3):
        try:
            pt.build_payload([kw], geo=geo, timeframe=tf); df = pt.interest_over_time()
            return df[kw] if df is not None and not df.empty else pd.Series(dtype=float)
        except TooManyRequestsError:
            print("  429: 잠시 쉬고 다시", file=sys.stderr); time.sleep(60 * (k + 1))
        except Exception as e:
            print("  오류:", safe_error(e), file=sys.stderr); time.sleep(10)
    return pd.Series(dtype=float)


def resolve_topic(pt, word, fallback):
    try:
        sug = pt.suggestions(word)
        for s in sug[:5]: print(f"    제안: {s.get('title')} | {s.get('type')} | {s.get('mid')}")
        for s in sug:
            if s.get("title", "").lower() == word.lower() and s.get("mid"):
                return s["mid"], f"{s.get('title')} ({s.get('type')})"
    except Exception as e:
        print("    제안 실패:", safe_error(e))
    return fallback, f"{fallback} (토픽 못 찾음: 검색어로 받음)"


def pull(a, data):
    from pytrends.request import TrendReq
    os.makedirs(data, exist_ok=True); stamp = time.strftime("%Y%m%d")
    pt = TrendReq(hl="en-US", tz=540)
    tj = os.path.join(data, "topics.json")
    if os.path.exists(tj):
        mids = json.load(open(tj)); print("토픽:", mids)
    else:
        mids = {}
        for key, (word, fb) in TOPICS.items():
            print(f"[토픽] {word}"); mids[key] = resolve_topic(pt, word, fb); time.sleep(a.pause)
            print(f"    → {mids[key][0]} {mids[key][1]}")
        json.dump(mids, open(tj, "w"), ensure_ascii=False, indent=1)
    for c in a.countries:
        for tag, tf in (("weekly", TF_WEEKLY), ("monthly", "all")):
            M = {}
            for key, (mid, _) in mids.items():
                M[key] = gt(pt, mid, c, tf); time.sleep(a.pause)
                print(f"[{c}] {tag:7s} {key:8s}: {len(M[key])}개, 0 아닌 값 {(M[key] > 0).sum() if len(M[key]) else 0}")
            pd.DataFrame(M).to_csv(os.path.join(data, f"{tag}_{c}_{stamp}.csv"))
    import requests
    rows = []
    for c in a.countries:
        url = f"https://api.worldbank.org/v2/country/{WB.get(c, c)}/indicator/IT.NET.USER.ZS"
        for k in range(4):
            try:
                j = requests.get(url, params=dict(format="json", per_page=100, date="2000:2025"), timeout=30).json()
                rows += [dict(country=c, year=int(x["date"]), pct=x["value"]) for x in j[1] if x["value"] is not None]; break
            except Exception as e:
                print(f"  세계은행 {c} 실패({k + 1}):", safe_error(e)); time.sleep(5 * (k + 1))
    if rows:
        pd.DataFrame(rows).sort_values(["country", "year"]).to_csv(os.path.join(data, "worldbank_internet_users.csv"), index=False)
        print(f"세계은행 인터넷 이용률 {len(rows)}줄")
    print("저장:", data)


def latest(data, pattern):
    f = sorted(glob.glob(os.path.join(data, pattern)))
    return pd.read_csv(f[-1], index_col=0, parse_dates=True).astype(float) if f else None


# ---------------------------------------------------------------- 1·2단계
def spike(s, ev):
    """사건 주 ev 둘레의 급등을 잰다. s 는 주간 계열."""
    ev = pd.Timestamp(ev)
    base = s[ev - pd.Timedelta(weeks=12): ev - pd.Timedelta(weeks=1)].median()
    win = s[ev - pd.Timedelta(weeks=2): ev + pd.Timedelta(weeks=12)]
    peak = win.idxmax(); pk = win.max()
    if not base or base <= 0: base = s[s > 0].quantile(.1)
    rise_start = next((d for d in s[ev - pd.Timedelta(weeks=8): peak].index if s[d] > base * 2), peak)
    after = s[peak:]
    half = next((i for i, v in enumerate(after) if v <= pk / 2), None)
    back = next((i for i, v in enumerate(after) if v <= base * 1.2), None)
    return dict(기준선=round(base, 1), 정점주=peak.date(), 배율=round(pk / base, 1),
                오르는주=int((peak - rise_start).days // 7), 반감주=half,
                복귀주=back if back is not None else "돌아오지 않음")


def floor_ratio(s, ev):
    """사건 뒤 26~52주 바닥(중앙값) ÷ 1년 앞 같은 철(사건 전 26주) 바닥. 계절을 맞춘 사후/사전."""
    ev = pd.Timestamp(ev)
    post = s[ev + pd.Timedelta(weeks=26): ev + pd.Timedelta(weeks=52)].median()
    pre = s[ev - pd.Timedelta(weeks=26): ev - pd.Timedelta(weeks=1)].median()
    return (post / pre) if pre and pre > 0 else np.nan


def step12(a, data):
    print("1단계. 급등 재기 (주간, 2018~2022)")
    R1, R2 = [], []
    for c in a.countries:
        W = latest(data, f"weekly_{c}_[0-9]*.csv")
        if W is None: print(f"  {c}: 자료 없음 (--pull)"); continue
        kd = W["kdrama"]
        for name, ev in EVENTS.items():
            r = spike(kd, ev); r.update(나라=c, 사건=name); R1.append(r)
            fr = {k: floor_ratio(W[k], ev) for k in W.columns}
            R2.append(dict(나라=c, 사건=name, **{f"{LABEL[k]}": round(v, 2) for k, v in fr.items()},
                           **{"분야 대비": round(fr["kdrama"] / fr["anime"], 2) if fr.get("anime") else np.nan,
                              "분야 밖 대비": round(fr["kdrama"] / fr["weather"], 2) if fr.get("weather") else np.nan}))
    if not R1: return
    T1 = pd.DataFrame(R1).set_index(["나라", "사건"]); print(T1.to_string())
    print("  오르는 주가 0~1이고 반감 주가 1~2면 바깥 충격(수상 소식, 공개일)의 모양, 오르는 주가 길고 반감이 늦으면 입소문의 모양")
    print("\n2단계. 급등 뒤 바닥: 사건 뒤 6~12개월 ÷ 1년 앞 같은 철 (1보다 크면 바닥이 올랐다)")
    T2 = pd.DataFrame(R2).set_index(["나라", "사건"]); print(T2.to_string())
    print("  '분야 대비'가 1보다 크면 애니메이션보다 더 올랐다, '분야 밖 대비'가 1보다 크면 날씨 검색(검색 전체의 흐름)보다 더 올랐다")
    T1.to_csv(os.path.join(data, "p16_spike.csv")); T2.to_csv(os.path.join(data, "p16_floor.csv"))


# ---------------------------------------------------------------- 3·4단계
def rolling_floor(s, window=13):
    return s.rolling(window, center=True, min_periods=7).median()


def chow(y, break_date):
    import statsmodels.api as sm
    y = y.dropna(); y = y[y > 0]
    t = np.arange(len(y)); d = (y.index >= pd.Timestamp(break_date)).astype(int)
    if d.sum() < 12 or (1 - d).sum() < 12: return np.nan
    X0 = sm.add_constant(t); X1 = sm.add_constant(np.column_stack([t, d, t * d]))
    r0 = sm.OLS(np.log(y.values), X0).fit(); r1 = sm.OLS(np.log(y.values), X1).fit()
    return round(((r0.ssr - r1.ssr) / 2) / (r1.ssr / (len(y) - 4)), 1)


def step34(a, data):
    print("\n3단계. 20년의 바닥 (월간, 2004~현재)")
    wb_p = os.path.join(data, "worldbank_internet_users.csv")
    wb = pd.read_csv(wb_p) if os.path.exists(wb_p) else None
    out, figs = [], {}
    for c in a.countries:
        M = latest(data, f"monthly_{c}_[0-9]*.csv")
        if M is None: continue
        M = M.iloc[:-1]
        kd = M["kdrama"]; f0 = rolling_floor(kd)
        ev = kd[(kd > f0 * 3) & (kd >= 10)].index                        # 바닥의 3배 넘는 달: 사람이 확인한다
        st = kd.copy()
        for m in ev: st.loc[m: m + pd.DateOffset(months=2)] = np.nan       # 사건 달과 그 뒤 두 달을 뺀다
        fl = rolling_floor(st)
        Y = pd.DataFrame({"바닥": fl.resample("YS").mean()})
        for k in ("anime", "weather"):
            Y[f"바닥/{k}"] = (fl / rolling_floor(M[k]).replace(0, np.nan)).resample("YS").mean()
        Y.index = Y.index.year
        for col in ("바닥/anime", "바닥/weather"):                         # 따로 받은 계열의 비는 수준이 아니라 변화만 뜻이 있다: 2010=1
            b = Y.loc[2010, col] if 2010 in Y.index else Y[col].dropna().iloc[0]
            Y[col] = Y[col] / b
        print(f"\n  [{c}] 사건 달(바닥의 3배 넘음, 사람이 확인): {[d.strftime('%Y-%m') for d in ev]}")
        print("  " + Y.loc[[y for y in (2005, 2010, 2015, 2019, 2021, 2023, 2025) if y in Y.index]].round(2).to_string().replace("\n", "\n  "))
        r = dict(나라=c)
        for y0, y1 in ((2010, 2019), (2019, 2025)):
            if y0 in Y.index and y1 in Y.index:
                r[f"바닥 {y0}→{y1}"] = round(Y.loc[y1, "바닥"] / Y.loc[y0, "바닥"], 2)
                r[f"분야 대비 {y0}→{y1}"] = round(Y.loc[y1, "바닥/anime"] / Y.loc[y0, "바닥/anime"], 2)
                r[f"분야 밖 대비 {y0}→{y1}"] = round(Y.loc[y1, "바닥/weather"] / Y.loc[y0, "바닥/weather"], 2)
        if wb is not None and c in set(wb.country):
            w = wb[wb.country == c].set_index("year")["pct"]; j = w.diff(5)
            r["인터넷 2010"] = round(w.get(2010, np.nan)); r["인터넷 최근"] = round(w.iloc[-1])
            r["5년에 20%p 넘게 오른 해"] = ",".join(str(x) for x in j[j > 20].index) or "-"
        for b in GOOGLE_BREAKS:
            r[f"Chow {b[:4]}"] = chow(st, b)
            r[f"날씨 Chow {b[:4]}"] = chow(M["weather"], b)                   # 분야 밖 말도 같은 날 끊기면 구글 쪽 변화다
        out.append(r); figs[c] = (kd, fl, ev)
        Y.to_csv(os.path.join(data, f"p16_floor20_{c}.csv"))
    if not out: return figs
    T = pd.DataFrame(out).set_index("나라")
    print("\n4단계. 무엇이 바뀌었나")
    print(T.T.to_string())
    print("  읽는 법: 바닥이 오르고 분야 대비·분야 밖 대비도 오르면 관심의 변화. 분야 대비만 1 근처면 영상 콘텐츠 전체의 성장.")
    print("  인터넷 이용률이 그 기간에 크게 올랐으면 이용자 구성의 변화가 섞인다. 날씨도 같은 날 끊기면(Chow 큼) 구글 쪽 변화.")
    T.to_csv(os.path.join(data, "p16_verdict.csv"))
    return figs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true"); ap.add_argument("--pause", type=float, default=8)
    ap.add_argument("--countries", nargs="+", default=["US", "JP", "BR", "ID"])
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__)); data = os.path.join(here, "data")
    if a.pull: pull(a, data); return
    tj = os.path.join(data, "topics.json")
    if os.path.exists(tj): print("토픽:", {k: v[1] for k, v in json.load(open(tj)).items()}, "\n")
    step12(a, data)
    figs = step34(a, data)
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        plt.rcParams["font.family"] = next((f for f in ["Malgun Gothic", "NanumGothic", "AppleGothic", "Noto Sans CJK KR", "Noto Sans CJK JP"]
                                            if f in {x.name for x in matplotlib.font_manager.fontManager.ttflist}), "DejaVu Sans")
        plt.rcParams["axes.unicode_minus"] = False
        if "DejaVu Sans" in list(plt.rcParams["font.family"]):
            import warnings; warnings.filterwarnings("ignore", message="Glyph")
            print("(한글 글꼴 없음: sudo apt-get install -y fonts-nanum && rm -rf ~/.cache/matplotlib)")
        cs = [c for c in a.countries if latest(data, f"weekly_{c}_[0-9]*.csv") is not None]
        fig, ax = plt.subplots(len(cs), 2, figsize=(11, 2.6 * len(cs)), squeeze=False)
        for i, c in enumerate(cs):
            W = latest(data, f"weekly_{c}_[0-9]*.csv")
            ax[i, 0].plot(W.index, W["kdrama"], color="k", lw=1)
            for name, ev in EVENTS.items():
                e = pd.Timestamp(ev)
                ax[i, 0].axvspan(e - pd.Timedelta(weeks=26), e, color="C0", alpha=.12)
                ax[i, 0].axvspan(e + pd.Timedelta(weeks=26), e + pd.Timedelta(weeks=52), color="C1", alpha=.15)
                ax[i, 0].axvline(e, color="r", lw=.8)
            ax[i, 0].set_title(f"{c} 한국 드라마 주간 (파랑: 사건 전 26주, 주황: 사건 뒤 26~52주)", fontsize=9)
            if c in figs:
                kd, fl, ev = figs[c]
                ax[i, 1].plot(kd.index, kd, color="grey", lw=.7); ax[i, 1].plot(fl.index, fl, color="C0", lw=2)
                ax[i, 1].scatter(ev, kd.loc[ev], color="r", s=10, zorder=3)
                for b in GOOGLE_BREAKS: ax[i, 1].axvline(pd.Timestamp(b), color="k", ls=":", lw=.6)
                ax[i, 1].set_title(f"{c} 월간 2004~ (파랑: 바닥, 점선: 구글 변경일)", fontsize=9)
        fig.tight_layout(); fig.savefig(os.path.join(data, "fig_ch16.png"), dpi=150); print("\n저장: data/fig_ch16.png, data/p16_*.csv")
    except Exception as e:
        print("그림 생략:", safe_error(e))


if __name__ == "__main__":
    main()
