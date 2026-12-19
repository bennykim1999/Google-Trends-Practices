"""10 장 실습: 검색어 25개로 사다리를 올라 크기를 재고, 10배 규칙으로 묶은 뒤 낱말별 값과 비교한다.

구글 트렌드는 한 번에 5개까지만 한 눈금으로 비교한다. 25개의 크기를 한 눈금에 놓으려면
기준어(anchor) 하나를 매 묶음에 끼워 넣고, 기준어 대비 비율로 크기를 적는다(사다리).
기준어보다 100배 넘게 작은 말은 0으로 뭉개지므로 더 작은 기준어로 한 칸 내려가 다시 잰다.

사용:
  python ch10_ladder.py --pull            # (1) 사다리 비교 받기 + (2) 낱말별 혼자 받기 → data/
  python ch10_ladder.py                   # 받아 둔 data/로 분석만
옵션:
  --geo BR  --timeframe "today 5-y"  --anchor kimchi  --pause 8
"""
import argparse, os, sys, time, math, re
import pandas as pd
import numpy as np

TERMS = [  # 브라질 × 한국 음식. 첫 말이 기준어(중간 크기로 고른다). 10장 앞 실습의 21개 + 큰 말 4개
    "kimchi", "tteokbokki", "comida coreana", "topokki", "comidas coreanas",
    "receita kimchi", "kimchi coreano", "o que é kimchi", "kimchi jjigae", "how to make kimchi",
    "kimpa", "tteokbokki near me", "kimchi pancake", "queria morrer mas no céu não tem tteokbokki",
    "loja de comida coreana", "restaurante de comida coreana", "mukeunji", "comida coreana comprar",
    "como fazer tteokbokki", "tempero pronto para kimchi", "kimchi coral island",
    "bibimbap", "soju", "ramen coreano", "kimbap",
]
MIN_MEAN = 2.0       # 묶음 안에서 평균이 이보다 작으면 '그 기준어로는 못 잰다'
MAX_RUNGS = 4


def safe_error(e):
    s = str(e); s = re.sub(r"key=[^&\s]+", "key=***", s); return re.sub(r"https?://\S+", "<url>", s)


def gt_compare(pt, kws, geo, timeframe):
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
    return pd.DataFrame(columns=kws)


def pull(args, out):
    from pytrends.request import TrendReq
    pt = TrendReq(hl="en-US", tz=540)
    os.makedirs(out, exist_ok=True)
    stamp = time.strftime("%Y%m%d")
    # (1) 사다리: 기준어 + 4개씩 비교
    anchor = args.anchor or TERMS[0]
    others = [t for t in TERMS if t != anchor]
    rungs = [(anchor, others, 1.0)]       # (기준어, 이 기준어로 잴 말들, 기준어의 바탕 눈금 배율)
    rows, done, rung_no = [], set(), 0
    while rungs and rung_no < MAX_RUNGS:
        rung_no += 1
        anc, todo, factor = rungs.pop(0)
        too_small, too_big = [], []
        print(f"[사다리 {rung_no}단] 기준어 {anc} (배율 {factor:.4g}) 로 {len(todo)}개 재기")
        for i in range(0, len(todo), 4):
            batch = todo[i:i + 4]
            df = gt_compare(pt, [anc] + batch, args.geo, args.timeframe)
            time.sleep(args.pause)
            if df.empty:
                print("  결과 없음:", batch); continue
            df.to_csv(os.path.join(out, f"ladder_r{rung_no}_{i//4+1}_{stamp}.csv"))
            am = df[anc].mean()
            for t in batch:
                tm = df[t].mean()
                status = "ok"
                if am < MIN_MEAN and tm >= MIN_MEAN:
                    status = "anchor_too_small"; too_big.append(t)
                elif tm < MIN_MEAN:
                    status = "too_small"; too_small.append(t)
                size = (tm / am) * factor if am > 0 else float("nan")
                rows.append(dict(term=t, rung=rung_no, anchor=anc, anchor_mean=round(am, 2),
                                 term_mean=round(tm, 2), size=round(size, 4), status=status))
                print(f"  {t:28s} 평균 {tm:6.2f} / 기준 {am:6.2f} → 크기 {size:8.4f}  {status}")
                if status == "ok": done.add(t)
        # 다음 단: 너무 작은 말들은 '이번 단에서 잰 말 가운데 가장 작은 ok'를 새 기준어로
        if too_small:
            cand = [r for r in rows if r["rung"] == rung_no and r["status"] == "ok"]
            if cand:
                nxt = min(cand, key=lambda r: r["size"])
                rungs.append((nxt["term"], too_small, nxt["size"]))
                print(f"  → 아래 단 기준어: {nxt['term']} (크기 {nxt['size']:.4g}), 다시 잴 말 {len(too_small)}개")
            else:
                print("  → 아래 단 기준어를 못 찾음. 남은 말:", too_small)
        if too_big:
            big = too_big[0]
            r_big = [r for r in rows if r["term"] == big and r["rung"] == rung_no][0]
            rungs.append((big, [t for t in too_big if t != big] + [anc], r_big["size"]))
            print(f"  → 위 단 기준어: {big} (크기 {r_big['size']:.4g})")
    pd.DataFrame(rows).to_csv(os.path.join(out, f"ladder_log_{stamp}.csv"), index=False)
    # (2) 낱말별 혼자 받기
    sing = {}
    for t in TERMS:
        df = gt_compare(pt, [t], args.geo, args.timeframe); time.sleep(args.pause)
        sing[t] = df[t] if not df.empty else pd.Series(dtype=float)
        print(f"  혼자: {t:28s} 양수 주 {(sing[t] > 0).sum() if len(sing[t]) else 0}")
    pd.DataFrame(sing).to_csv(os.path.join(out, f"single_{stamp}.csv"))
    print("저장:", out)


def latest(out, prefix):
    fs = sorted(f for f in os.listdir(out) if f.startswith(prefix) and f.endswith(".csv"))
    return os.path.join(out, fs[-1]) if fs else None


def analyze(args, out):
    logf, singf = latest(out, "ladder_log_"), latest(out, "single_")
    if not logf or not singf:
        sys.exit("data/에 ladder_log_*.csv 와 single_*.csv 가 없습니다. --pull 로 먼저 받으세요.")
    log = pd.read_csv(logf)
    single = pd.read_csv(singf, index_col=0, parse_dates=True).fillna(0)
    anchor = args.anchor or TERMS[0]
    # 말마다 마지막으로 'ok'였던 단의 크기를 쓴다
    ok = log[log.status == "ok"].sort_values("rung").groupby("term").last()
    sizes = ok["size"].to_dict(); sizes[anchor] = 1.0
    rung = ok["rung"].to_dict(); rung[anchor] = 0
    unresolved = [t for t in TERMS if t not in sizes]
    pos = {t: round((single[t] > 0).mean() * 100, 1) if t in single else float("nan") for t in TERMS}

    print("\n(1) 사다리로 잰 크기 (기준어 =", anchor, "= 1)")
    tab = pd.DataFrame({"size": pd.Series(sizes), "rung": pd.Series(rung), "pos_share_single": pd.Series(pos)})
    tab = tab.dropna(subset=["size"]).sort_values("size", ascending=False)
    tab["tier"] = tab["size"].apply(lambda s: int(math.floor(math.log10(s))) if s > 0 else -9)
    print(tab.round(4).to_string())
    if unresolved:
        print("크기를 못 잰 말:", unresolved)
    print("크기 범위: 최대/최소 =", round(tab["size"].max() / tab["size"].min(), 1), "배")

    print("\n(2) 10배 규칙으로 묶기 (10^k ≤ 크기 < 10^(k+1) 이 한 층)")
    for k, g in tab.groupby("tier"):
        print(f"  층 {k:+d} (크기 {10**k:g}~{10**(k+1):g}): {len(g)}개  {', '.join(g.index)}")

    # 공통 눈금 계열: 혼자 받은 계열(각자 100)을 크기로 다시 재서 더한다
    # 혼자 계열의 평균을 size에 맞추면 공통 눈금이 된다: common = single * (size / mean(single))
    common = {}
    for t in tab.index:
        s = single[t].astype(float)
        common[t] = s * (tab.loc[t, "size"] / s.mean()) if s.mean() > 0 else s * 0
    common = pd.DataFrame(common)

    print("\n(3) 뭉치와 낱말 비교")
    rows = []
    for k, g in tab.groupby("tier"):
        members = list(g.index)
        if len(members) < 2:
            continue
        b = common[members].sum(axis=1)
        share = (common[members].sum() / common[members].sum().sum() * 100).round(1)
        corr = {t: round(b.corr(single[t]), 3) for t in members}
        print(f"  층 {k:+d} 뭉치({len(members)}개): 양수 주 {(b>0).mean()*100:.1f}% "
              f"(낱말 최대 {max(pos[t] for t in members):.1f}%), 가장 큰 몫 {share.idxmax()} {share.max()}%, "
              f"뭉치와 상관 최대 {max(corr, key=corr.get)} {max(corr.values())}, 최소 {min(corr, key=corr.get)} {min(corr.values())}")
        for t in members:
            rows.append(dict(tier=k, term=t, size=tab.loc[t, "size"], share_pct=share[t], corr_with_bundle=corr[t], pos_share_single=pos[t]))
    # 비교용: 규칙 없이 25개를 다 더한 뭉치
    b_all = common.sum(axis=1); share_all = (common.sum() / common.sum().sum() * 100).round(1)
    top = share_all.idxmax()
    print(f"  (비교) 규칙 없이 전부 더한 뭉치: {top} 의 몫 {share_all.max()}%, 그 말과 상관 {b_all.corr(single[top]):.3f}; "
          f"가장 작은 말 {share_all.idxmin()} 의 몫 {share_all.min()}%")
    # 비교용: 혼자 계열(각자 100)을 그냥 더한 뭉치
    b_raw = single[tab.index].sum(axis=1)
    print(f"  (비교) 각자 100인 채로 더한 뭉치: 가장 큰 말 {top} 과 상관 {b_raw.corr(single[top]):.3f}, "
          f"가장 작은 말 {share_all.idxmin()} 과 상관 {b_raw.corr(single[share_all.idxmin()]):.3f}")
    pd.DataFrame(rows).to_csv(os.path.join(out, "bundles.csv"), index=False)
    tab.to_csv(os.path.join(out, "sizes.csv"))

    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        fig, ax = plt.subplots(2, 1, figsize=(10, 7))
        ax[0].barh(tab.index[::-1], tab["size"][::-1]); ax[0].set_xscale("log")
        ax[0].set_title(f"ladder sizes ({anchor} = 1), {args.geo}"); ax[0].tick_params(labelsize=7)
        for k, g in tab.groupby("tier"):
            if len(g) >= 2:
                b = common[list(g.index)].sum(axis=1); ax[1].plot(b.index, b / b.max() * 100, label=f"tier {k:+d} bundle ({len(g)})")
        ax[1].plot(b_all.index, b_all / b_all.max() * 100, "k--", lw=1, label="all 25 summed")
        ax[1].legend(fontsize=7); ax[1].set_title("bundles by tier (each rescaled to 100)")
        fig.tight_layout(); fig.savefig(os.path.join(out, "fig_ladder.png"), dpi=130)
        print("그림:", os.path.join(out, "fig_ladder.png"))
    except Exception as e:
        print("그림 생략:", safe_error(e))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true")
    ap.add_argument("--geo", default="BR")
    ap.add_argument("--timeframe", default="today 5-y")
    ap.add_argument("--anchor", default=None)
    ap.add_argument("--pause", type=float, default=8)
    ap.add_argument("--out", default="data")
    a = ap.parse_args()
    if a.pull:
        pull(a, a.out)
    analyze(a, a.out)
