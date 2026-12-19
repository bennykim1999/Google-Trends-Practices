"""12장 실습: 사전으로 측정 단위를 만들고, 신뢰도·구성 타당도·준거 타당도를 확인한 뒤 모형 하나를 세운다.

입력 (data/):
  pull_<GEO>_<날짜>_<표시>.csv   같은 칸을 다른 날 혼자 받은 주간 계열들 (9·10·11장에서 받은 것을 복사해 둔다)
  sizes_<GEO>.csv               10장 사다리의 크기 (term, size). 없으면 크기 가중은 건너뛴다
  exports_<GEO>.csv             준거: 월별 수출액 (열: month, value). 없으면 준거 단계는 건너뛴다
사용:
  python ch12_measure.py --geo BR
  python ch12_measure.py --geo BR --solo topokki "receita kimchi" "kimchi coreano" "o que é kimchi" --bundle "kimchi jjigae" "how to make kimchi" "tteokbokki near me"
"""
import argparse, glob, os, re, sys
import numpy as np
import pandas as pd

ALIAS = {"kimchi receita": "receita kimchi", "kimchi o que é": "o que é kimchi"}   # 어순만 다른 같은 말


def load_pulls(geo, out):
    pulls = {}
    for f in sorted(glob.glob(os.path.join(out, f"pull_{geo}_*.csv"))):
        d = pd.read_csv(f, index_col=0, parse_dates=True).fillna(0)
        d.index = pd.to_datetime(d.index).normalize()
        d = d.rename(columns=ALIAS)
        d = d.loc[:, ~d.columns.duplicated()]
        pulls[os.path.basename(f)[len(f"pull_{geo}_"):-4]] = d
    if not pulls:
        sys.exit(f"data/pull_{geo}_*.csv 가 없습니다.")
    return pulls


def to_normal100(s):
    """평소=100: 5년 중앙값(양수 주)을 100으로 둔다. 모두 0이면 0."""
    med = np.median(s[s > 0]) if (s > 0).any() else 0
    return s / med * 100 if med > 0 else s * 0


def make_units(d, solo, bundle, sizes):
    """세 방식의 측정 단위(주간). 반환: DataFrame[단순평균, 크기가중, 뭉치포함]"""
    solo = [t for t in solo if t in d.columns]
    bundle = [t for t in bundle if t in d.columns]
    N = pd.DataFrame({t: to_normal100(d[t]) for t in solo})
    units = {}
    units["단순평균"] = N.mean(axis=1)
    if sizes is not None and all(t in sizes for t in solo):
        w = pd.Series({t: sizes[t] for t in solo}); w = w / w.sum()
        units["크기가중"] = (N * w).sum(axis=1)
    if bundle:
        B = d[bundle].sum(axis=1)
        units["뭉치포함"] = pd.concat([N, to_normal100(B).rename("뭉치")], axis=1).mean(axis=1)
    # 월간으로 묶은 뒤 평소=100: 0이 많은 말의 주간 들쭉날쭉을 달 단위에서 누른다
    Nm = pd.DataFrame({t: to_normal100(d[t].resample("MS").mean()) for t in solo})
    units["월간평균"] = Nm.mean(axis=1).reindex(d.index, method="ffill")
    return pd.DataFrame(units), solo, bundle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--geo", default="BR")
    ap.add_argument("--solo", nargs="*", default=["topokki", "receita kimchi", "kimchi coreano", "o que é kimchi"])
    ap.add_argument("--bundle", nargs="*", default=["kimchi jjigae", "how to make kimchi", "tteokbokki near me"])
    ap.add_argument("--construct", nargs="*", default=["comida coreana"], help="같은 개념의 다른 계열(수렴)")
    ap.add_argument("--discriminant", nargs="*", default=["comida japonesa"], help="다른 개념의 계열(변별)")
    ap.add_argument("--ref", default=None, help="기준 pull 표시 (기본: 가장 최근)")
    ap.add_argument("--drop-last", type=int, default=2)
    ap.add_argument("--out", default="data")
    a = ap.parse_args()

    pulls = load_pulls(a.geo, a.out)
    names = list(pulls)
    ref = a.ref or names[-1]
    sizes = None
    sf = os.path.join(a.out, f"sizes_{a.geo}.csv")
    if os.path.exists(sf):
        sz = pd.read_csv(sf, index_col=0); sizes = sz["size"].to_dict()
    print(f"[{a.geo}] 받은 날짜별 파일 {len(pulls)}개: {names}  기준 pull = {ref}")

    # ---------- 단계 1. 측정 단위 세 방식 (기준 pull) ----------
    d = pulls[ref].iloc[:-a.drop_last] if a.drop_last else pulls[ref]
    U, solo, bundle = make_units(d, a.solo, a.bundle, sizes)
    print(f"\n(1) 측정 단위 (단독 {solo}, 뭉치 {bundle})")
    print("    세 방식의 상관:\n", U.corr().round(3).to_string())
    M = U.resample("MS").mean()
    pk = M.idxmax()
    print("    월간 최대 달과 값:", {k: (pk[k].strftime("%Y-%m"), round(M[k].max(), 0)) for k in M})
    pre = M[M.index < "2026-01-01"]
    print("    2026년 이전 월간 표준편차(평소=100 기준):", pre.std().round(1).to_dict())
    print("    2026-06~09 평균 / 2025 평균:", {k: round(M.loc["2026-06":"2026-09", k].mean() / M.loc["2025", k].mean(), 2) for k in M})
    U.to_csv(os.path.join(a.out, f"units_{a.geo}.csv")); M.to_csv(os.path.join(a.out, f"units_monthly_{a.geo}.csv"))

    # ---------- 단계 2. 반복 신뢰도 (여러 pull) ----------
    print("\n(2) 반복 신뢰도: 받은 날이 다른 자료로 같은 단위를 만들어 견준다")
    series = {}
    for n, dd in pulls.items():
        dd = dd.iloc[:-a.drop_last] if a.drop_last else dd
        if not all(t in dd.columns for t in solo):
            missing = [t for t in solo if t not in dd.columns]
            print(f"    {n}: 단독 말이 빠져 있어 제외 ({missing})"); continue
        u, _, _ = make_units(dd, solo, bundle, sizes)
        series[n] = u
    for method in U.columns:
        X = pd.concat({n: s[method] for n, s in series.items() if method in s}, axis=1).dropna()
        if X.shape[1] < 2: continue
        c = X.corr().values[np.triu_indices(X.shape[1], 1)]
        mad = (X.max(axis=1) - X.min(axis=1)).mean()
        print(f"    {method}: pull {X.shape[1]}개, 겹치는 주 {len(X)}, 쌍별 상관 최소 {c.min():.3f} 평균 {c.mean():.3f}, 주별 최대-최소 평균 {mad:.1f}점")
    # 낱말 하나의 신뢰도와 견주기
    for t in solo[:2] + bundle[:1]:
        X = pd.concat({n: to_normal100(dd[t]) for n, dd in pulls.items() if t in dd.columns}, axis=1).dropna()
        if X.shape[1] >= 2:
            c = X.corr().values[np.triu_indices(X.shape[1], 1)]
            print(f"    낱말 {t!r}: 쌍별 상관 최소 {c.min():.3f} 평균 {c.mean():.3f}, 주별 최대-최소 평균 {(X.max(axis=1)-X.min(axis=1)).mean():.1f}점")

    # ---------- 단계 3. 구성 타당도 (수렴·변별) ----------
    print("\n(3) 구성 타당도: 같은 개념의 다른 계열(수렴)과 다른 개념(변별)")
    Mm = M.copy()
    for t in a.construct + a.discriminant:
        if t in d.columns:
            Mm[t] = to_normal100(d[t]).resample("MS").mean()
    for method in U.columns:
        row = {}
        for t in a.construct + a.discriminant:
            if t in Mm:
                lvl = Mm[method].corr(Mm[t]); yoy = Mm[method].pct_change(12).corr(Mm[t].pct_change(12))
                row[t] = f"수준 {lvl:.2f} / 전년비 {yoy:.2f}"
        print(f"    {method}: {row}")

    # ---------- 단계 4. 준거 타당도 (수출) ----------
    ef = os.path.join(a.out, f"exports_{a.geo}.csv")
    if not os.path.exists(ef):
        print(f"\n(4)(5) 준거 자료 {ef} 가 없어 건너뜁니다. 열 month(YYYY-MM), value 로 저장하면 됩니다."); return
    E = pd.read_csv(ef); E["month"] = pd.to_datetime(E["month"]); E = E.set_index("month")["value"].sort_index()
    J = M.join(E.rename("수출"), how="inner")
    print(f"\n(4) 준거 타당도: 수출 월별 자료 {len(E)}달, 겹치는 달 {len(J)}")
    for method in U.columns:
        lv = J[method].corr(J["수출"])
        yo = J[method].pct_change(12).corr(J["수출"].pct_change(12))
        lead = {k: round(J[method].shift(k).corr(J["수출"]), 2) for k in range(0, 4)}
        leady = {k: round(J[method].pct_change(12).shift(k).corr(J["수출"].pct_change(12)), 2) for k in range(0, 4)}
        print(f"    {method}: 수준 상관 {lv:.2f}, 전년비 변화율 상관 {yo:.2f}; 검색이 k달 앞설 때 수준 {lead}, 전년비 {leady}")

    # ---------- 단계 5. 모형 ----------
    try:
        import statsmodels.api as sm
    except ImportError:
        print("(5) statsmodels 가 없어 모형은 건너뜁니다: pip install statsmodels"); return
    print("\n(5) 모형: log(수출) ~ 측정 단위 + 월 더미 + 추세 (수준), 그리고 전년비 변화율끼리")
    y = np.log(J["수출"]); X0 = pd.get_dummies(J.index.month, prefix="m", drop_first=True).set_index(J.index).astype(float)
    X0["trend"] = np.arange(len(J))
    base = sm.OLS(y, sm.add_constant(X0)).fit()
    for method in U.columns:
        X1 = X0.copy(); X1["unit"] = J[method] / 100
        m = sm.OLS(y, sm.add_constant(X1)).fit()
        dy = J["수출"].pct_change(12)
        out = []
        for lag in (0, 1):
            dx = J[method].pct_change(12).shift(lag); ok = dy.notna() & dx.notna()
            m2 = sm.OLS(dy[ok], sm.add_constant(dx[ok])).fit()
            out.append(f"k={lag}: 계수 {m2.params.iloc[1]:.3f} (p={m2.pvalues.iloc[1]:.3f}) R² {m2.rsquared:.3f}")
        print(f"    {method}: 수준 모형 계수 {m.params['unit']:.3f} (p={m.pvalues['unit']:.3f}), R² {base.rsquared:.3f}→{m.rsquared:.3f}; 전년비 모형 " + " / ".join(out))


if __name__ == "__main__":
    main()