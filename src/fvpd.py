"""
fvpd.py — Core analysis library.

Every statistical routine used by the pipeline lives here so that the runner
scripts stay thin and each function can be tested independently.

Import from a script or a notebook:

    import sys; sys.path.insert(0, "src")
    import fvpd
    df = fvpd.load_dataset("data/my_data.csv")
    table2 = fvpd.moderation_table(df)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402


# ===========================================================================
# LOADING
# ===========================================================================
def _norm(name) -> str:
    """Normalise a column name for tolerant matching."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


# Legacy column names accepted so earlier feature files still load unchanged.
_ALIASES = {
    "participantid": ("speakerid", "code", "id"),
    "phq9total":     ("phq9",),
    "ageband":       ("age",),
    "sex":           ("gender",),
    "bfiopenness":          ("openness", "o"),
    "bficonscientiousness": ("conscientiousness", "c"),
    "bfiextraversion":      ("extraversion", "e"),
    "bfiagreeableness":     ("agreeableness", "a"),
    "bfineuroticism":       ("neuroticism", "n"),
}


def read_table(path: str | Path) -> pd.DataFrame:
    """
    Read CSV or Excel.

    Workbooks may hold documentation sheets alongside the data, and the header
    is not always on the first row, so every sheet is tried at each of the
    first three header rows and the one carrying a recognisable participant
    identifier is used.
    """
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xls"):
        wanted = _norm(C.COLUMN_MAP["participant_id"])
        candidates = {wanted} | set(_ALIASES.get(wanted, ()))
        sheets = pd.ExcelFile(path).sheet_names
        for sheet in sheets:
            for header_row in (0, 1, 2):
                try:
                    df = pd.read_excel(path, sheet_name=sheet, header=header_row)
                except Exception:
                    continue
                if any(_norm(c) in candidates for c in df.columns):
                    if sheet != sheets[0] or header_row:
                        print(f"  Reading sheet '{sheet}' (header row {header_row + 1})")
                    return df
        return pd.read_excel(path, sheet_name=sheets[0], header=0)
    if path.suffix.lower() in (".tsv", ".txt"):
        return pd.read_csv(path, sep="\t")
    return pd.read_csv(path)


def find_column(df: pd.DataFrame, wanted: str) -> str | None:
    """Locate a column by tolerant name matching."""
    lookup = {_norm(c): c for c in df.columns}
    key = _norm(wanted)
    if key in lookup:
        return lookup[key]
    # tolerate legacy names so older feature files still load
    for alias in _ALIASES.get(key, ()):
        if alias in lookup:
            return lookup[alias]
    for norm, original in lookup.items():
        if norm.startswith(key) and len(key) > 1:
            return original
    return None


def _require(df: pd.DataFrame, wanted: str, label: str) -> str:
    col = find_column(df, wanted)
    if col is None:
        raise SystemExit(
            f"\nERROR: could not find the {label} column.\n"
            f"  Looked for: '{wanted}' (set in config.py COLUMN_MAP)\n"
            f"  Available:  {list(df.columns)}\n"
            f"  Fix: edit COLUMN_MAP in config.py to match your file.\n"
        )
    return col


def load_dataset(features_path, personality_path=None,
                 recompute_dvs: bool = False) -> pd.DataFrame:
    """
    Load and merge study data into the internal analysis format.

    features_path     file with participant IDs and AU columns (and possibly
                      everything else)
    personality_path  optional second file with depression, traits and
                      demographics; omit if one file holds everything
    recompute_dvs     recompute DFI/PAS/BAD from AU columns even if the file
                      already contains them
    """
    feats = read_table(features_path)
    id_f = _require(feats, C.COLUMN_MAP["participant_id"], "participant identifier")
    feats = feats[feats[id_f].notna()].copy().rename(columns={id_f: "participant_id"})

    if personality_path and Path(personality_path).resolve() != Path(features_path).resolve():
        pers = read_table(personality_path)
        id_p = _require(pers, C.COLUMN_MAP["participant_id"], "participant identifier")
        pers = pers[pers[id_p].notna()].copy().rename(columns={id_p: "participant_id"})
        dupes = [c for c in pers.columns if c in feats.columns and c != "participant_id"]
        merged = feats.merge(pers.drop(columns=dupes), on="participant_id", how="inner")
        if merged.empty:
            raise SystemExit(
                "\nERROR: no participants matched between the two files.\n"
                "  The identifier columns contain no shared values.\n"
            )
    else:
        merged = feats

    out = pd.DataFrame({"participant_id": merged["participant_id"].astype(str)})
    out["depression"] = merged[_require(merged, C.COLUMN_MAP["depression"], "depression score")].astype(float)
    age_raw = merged[_require(merged, C.COLUMN_MAP["age"], "age")]
    midpoints = getattr(C, "AGE_BAND_MIDPOINTS", None)
    if midpoints and not pd.api.types.is_numeric_dtype(age_raw):
        mapped = age_raw.astype(str).str.strip().map(midpoints)
        unknown = sorted(set(age_raw.astype(str).str.strip()[mapped.isna()]))
        if unknown:
            raise SystemExit(
                f"\nERROR: age values not recognised as bands: {unknown}\n"
                f"  Known bands: {list(midpoints)}\n"
                f"  Add them to AGE_BAND_MIDPOINTS in config.py, or supply "
                f"exact age in years.\n")
        out["age"] = mapped.astype(float)
        out.attrs["age_is_banded"] = True
        print("  Age supplied as bands; band midpoints are used as the covariate.")
        print("  NOTE: descriptive statistics for age therefore describe the")
        print("  midpoints, NOT the sample. Report true sample age separately.")
    else:
        out["age"] = age_raw.astype(float)
        out.attrs["age_is_banded"] = False

    sex_col = _require(merged, C.COLUMN_MAP["sex"], "sex/gender")
    sex = merged[sex_col].astype(str).str.strip().str.upper()
    out["sex"] = sex.str[0]
    out["sex_male"] = (sex.str[0] == C.MALE_CODE.upper()[0]).astype(float)

    for code in C.TRAITS:
        wanted = C.COLUMN_MAP[C.TRAIT_KEYS[code]]
        out[code] = merged[_require(merged, wanted, f"{C.TRAIT_LABELS[code]} score")].astype(float)

    for au in C.AU_COLUMNS:
        col = find_column(merged, au)
        if col is None:
            raise SystemExit(
                f"\nERROR: action unit column '{au}' not found.\n"
                f"  The pipeline needs all {len(C.AU_COLUMNS)} AU columns.\n"
                f"  Available: {list(merged.columns)}\n"
            )
        out[au] = merged[col].astype(float)

    # Carry through pre-computed DV columns if the file already has them, so
    # that results reproduce exactly rather than being recomputed from AU
    # values that may have been rounded on export. Pass recompute_dvs=True to
    # force recomputation.
    for dv, aliases in (("DFI", ["DFI"]), ("PAS", ["PAS"]), ("BAD", ["BAD", "FEV"])):
        for alias in aliases:
            col = find_column(merged, alias)
            if col is not None:
                out[f"_stored_{dv}"] = merged[col].astype(float)
                break

    before = len(out)
    out = out.dropna().reset_index(drop=True)
    if len(out) < before:
        print(f"  Dropped {before - len(out)} rows with missing values")
    if len(out) < 20:
        raise SystemExit(f"\nERROR: only {len(out)} complete cases. Too few to analyse.\n")

    result = add_constructs(out, recompute_dvs=recompute_dvs)
    result.attrs["age_is_banded"] = out.attrs.get("age_is_banded", False)
    return result


def add_constructs(df: pd.DataFrame, recompute_dvs: bool = False) -> pd.DataFrame:
    """
    Attach DFI, PAS and BAD, plus mean-centred predictors.

    If the source file already contained these columns they are used as-is,
    unless recompute_dvs=True. Recomputing from AU means that were rounded on
    export introduces small differences from previously published values.
    """
    out = df.copy()
    out.attrs.update(df.attrs)
    au = out[C.AU_COLUMNS].astype(float)

    computed = {
        "DFI": au[C.DFI_AUS].mean(axis=1),
        "PAS": 1.0 - au[C.PAS_AUS].mean(axis=1),
        "BAD": au.std(axis=1, ddof=C.BAD_DDOF),
    }
    for dv, values in computed.items():
        stored = f"_stored_{dv}"
        if not recompute_dvs and stored in out.columns and out[stored].notna().all():
            out[dv] = out[stored]
        else:
            out[dv] = values

    out["depression_c"] = out["depression"] - out["depression"].mean()
    for code in C.TRAITS:
        out[f"{code}_c"] = out[code] - out[code].mean()
    return out


def _recentre(df: pd.DataFrame) -> pd.DataFrame:
    """
    Recompute mean-centred predictors only.

    Used inside bootstrap loops: the DVs are already built and do not change
    under resampling, but the centring constants do, so only those are redone.
    Roughly 15x faster than rebuilding every construct per resample.
    """
    out = df.copy()
    out["depression_c"] = out["depression"] - out["depression"].mean()
    for code in C.TRAITS:
        out[f"{code}_c"] = out[code] - out[code].mean()
    return out


# ===========================================================================
# RELIABILITY
# ===========================================================================
def cronbach_alpha(items: pd.DataFrame) -> float:
    """Cronbach's alpha for a set of items (columns)."""
    X = np.asarray(items, dtype=float)
    k = X.shape[1]
    if k < 2:
        return float("nan")
    total_var = X.sum(axis=1).var(ddof=1)
    if total_var == 0:
        return float("nan")
    return float(k / (k - 1) * (1 - X.var(axis=0, ddof=1).sum() / total_var))


def composite_reliability(df: pd.DataFrame) -> pd.DataFrame:
    """Internal consistency of the AU composites."""
    rows = []
    for name, aus in (("DFI", C.DFI_AUS), ("PAS", C.PAS_AUS), ("BAD", C.AU_COLUMNS)):
        items = df[aus].astype(float)
        corr = items.corr().values
        off = corr[np.triu_indices(len(aus), 1)]
        rows.append({
            "Composite": name,
            "n_items": len(aus),
            "Cronbach_alpha": round(cronbach_alpha(items), 3),
            "mean_inter_item_r": round(float(off.mean()), 3),
            "min_inter_item_r": round(float(off.min()), 3),
            "max_inter_item_r": round(float(off.max()), 3),
        })
    return pd.DataFrame(rows)


def component_correlations(df: pd.DataFrame) -> pd.DataFrame:
    """Correlations of each composite's components with each other and depression."""
    rows = []
    for name, aus in (("DFI", C.DFI_AUS), ("PAS", C.PAS_AUS)):
        for au in aus:
            r, p = stats.pearsonr(df["depression"], df[au].astype(float))
            rows.append({"Composite": name, "AU": au, "Label": C.AU_LABELS[au],
                         "r_with_depression": round(float(r), 3), "p": round(float(p), 4)})
    for i, a in enumerate(C.PAS_AUS):
        for b in C.PAS_AUS[i + 1:]:
            r, p = stats.pearsonr(df[a].astype(float), df[b].astype(float))
            rows.append({"Composite": "PAS", "AU": f"{a} x {b}", "Label": "inter-component",
                         "r_with_depression": round(float(r), 3), "p": round(float(p), 4)})
    return pd.DataFrame(rows)


# ===========================================================================
# DESCRIPTIVES
# ===========================================================================
def descriptives(df: pd.DataFrame) -> pd.DataFrame:
    """
    Descriptive statistics.

    When age was supplied as bands, the age row describes the BAND MIDPOINTS
    used as a regression covariate, not the ages of the sample. The label says
    so, because reporting midpoint statistics as sample demographics would
    misstate the sample. True sample age must come from the exact-age record.
    """
    age_label = ("Age (band midpoint, covariate — NOT sample age)"
                 if df.attrs.get("age_is_banded") else "Age (years)")
    spec = [(age_label, "age"), ("Depression score", "depression")]
    spec += [(C.TRAIT_LABELS[t], t) for t in C.TRAITS]
    spec += [(f"{dv} ({C.DV_LABELS[dv]})", dv) for dv in C.DVS]
    rows = []
    for label, col in spec:
        v = df[col].astype(float)
        rows.append({
            "Variable": label,
            "M": round(float(v.mean()), 3), "SD": round(float(v.std(ddof=1)), 3),
            "Min": round(float(v.min()), 3), "Max": round(float(v.max()), 3),
            "Skewness": round(float(stats.skew(v, bias=False)), 3),
        })
    return pd.DataFrame(rows)


def severity_distribution(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for lo, hi, label in C.SEVERITY_BANDS:
        n = int(((df["depression"] >= lo) & (df["depression"] <= hi)).sum())
        rows.append({"Band": label, "n": n, "Percent": round(100 * n / len(df), 1)})
    return pd.DataFrame(rows)


def trait_correlations(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for code in C.TRAITS:
        r, p = stats.pearsonr(df["depression"], df[code].astype(float))
        rows.append({"Trait": C.TRAIT_LABELS[code],
                     "r_with_depression": round(float(r), 3), "p": round(float(p), 4)})
    return pd.DataFrame(rows)


# ===========================================================================
# MODERATION
# ===========================================================================
def fit_steps(df: pd.DataFrame, dv: str, trait: str):
    """Fit the nested Step 1 (no interaction) and Step 2 (interaction) models."""
    y = df[dv].astype(float)
    step1_X = sm.add_constant(pd.DataFrame({
        "depression": df["depression_c"],
        "trait": df[f"{trait}_c"],
        "sex_male": df["sex_male"],
        "age": df["age"],
    }, index=df.index))
    step1 = sm.OLS(y, step1_X).fit()

    step2_X = step1_X.copy()
    step2_X["interaction"] = df["depression_c"] * df[f"{trait}_c"]
    step2 = sm.OLS(y, step2_X).fit()
    return step1, step2


def benjamini_hochberg(pvals: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR-adjusted q-values."""
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    q = np.empty(n, dtype=float)
    running = 1.0
    for rank in range(n - 1, -1, -1):
        idx = order[rank]
        running = min(running, p[idx] * n / (rank + 1))
        q[idx] = running
    return np.minimum(q, 1.0)


def moderation_table(df: pd.DataFrame) -> pd.DataFrame:
    """All DV x trait moderation models with CIs and multiplicity corrections."""
    rows = []
    for dv in C.DVS:
        for trait in C.TRAITS:
            s1, s2 = fit_steps(df, dv, trait)
            ci = s2.conf_int(alpha=C.ALPHA).loc["interaction"]
            dr2 = float(s2.rsquared - s1.rsquared)
            rows.append({
                "DV": dv,
                "Trait": trait,
                "Trait_label": C.TRAIT_LABELS[trait],
                "b_depression": round(float(s2.params["depression"]), 5),
                "b_trait": round(float(s2.params["trait"]), 5),
                "b_interaction": round(float(s2.params["interaction"]), 5),
                "SE": round(float(s2.bse["interaction"]), 5),
                "CI_lower": round(float(ci.iloc[0]), 5),
                "CI_upper": round(float(ci.iloc[1]), 5),
                "t": round(float(s2.tvalues["interaction"]), 3),
                "p_uncorrected": float(s2.pvalues["interaction"]),
                "R2_step1": round(float(s1.rsquared), 4),
                "R2_step2": round(float(s2.rsquared), 4),
                "delta_R2": round(dr2, 4),
                "f2": round(dr2 / (1 - s2.rsquared), 4) if s2.rsquared < 1 else np.nan,
                "p_depression_main": round(float(s2.pvalues["depression"]), 5),
                "p_sex": round(float(s2.pvalues["sex_male"]), 4),
                "p_age": round(float(s2.pvalues["age"]), 4),
            })

    out = pd.DataFrame(rows)
    n_tests = len(out)
    out["q_BH"] = np.round(benjamini_hochberg(out["p_uncorrected"].values), 4)
    out["p_bonferroni"] = np.round(np.minimum(out["p_uncorrected"] * n_tests, 1.0), 4)
    out["p_uncorrected"] = np.round(out["p_uncorrected"], 4)
    out["sig_uncorrected"] = np.where(
        out["p_uncorrected"] < C.ALPHA, "*",
        np.where(out["p_uncorrected"] < C.PROBE_THRESHOLD, "(trend)", "ns"))
    out["survives_BH"] = out["q_BH"] < C.ALPHA
    out["survives_Bonferroni"] = out["p_bonferroni"] < C.ALPHA
    return out


# ===========================================================================
# SIMPLE SLOPES AND JOHNSON-NEYMAN
# ===========================================================================
def conditional_effect(model, w: float, alpha: float = C.ALPHA):
    """Effect of depression at trait deviation w, with SE, t, p and CI."""
    V = model.cov_params()
    b = float(model.params["depression"] + model.params["interaction"] * w)
    var = (V.loc["depression", "depression"]
           + 2 * w * V.loc["depression", "interaction"]
           + w ** 2 * V.loc["interaction", "interaction"])
    se = float(np.sqrt(var))
    t = b / se
    p = float(2 * (1 - stats.t.cdf(abs(t), model.df_resid)))
    tcrit = stats.t.ppf(1 - alpha / 2, model.df_resid)
    return b, se, t, p, b - tcrit * se, b + tcrit * se


def simple_slopes(df: pd.DataFrame, dv: str, trait: str) -> pd.DataFrame:
    _, model = fit_steps(df, dv, trait)
    obs = df[trait].astype(float)
    mean_t, sd_t = obs.mean(), obs.std(ddof=1)
    rows = []
    for label, w in (("-1 SD", -sd_t), ("Mean", 0.0), ("+1 SD", sd_t)):
        b, se, t, p, lo, hi = conditional_effect(model, w)
        rows.append({
            "DV": dv, "Trait": C.TRAIT_LABELS[trait], "Level": label,
            "Trait_value": round(float(mean_t + w), 2),
            "slope": round(b, 5), "SE": round(se, 5),
            "CI_lower": round(lo, 5), "CI_upper": round(hi, 5),
            "t": round(t, 3), "p": round(p, 4),
            "sig": "***" if p < .001 else "**" if p < .01 else "*" if p < .05 else "ns",
        })
    return pd.DataFrame(rows)


def jn_roots(model, mean_trait: float, alpha: float = C.ALPHA) -> list[float]:
    """Solve the Johnson-Neyman quadratic; returns raw trait values."""
    V = model.cov_params()
    tcrit = stats.t.ppf(1 - alpha / 2, model.df_resid)
    b1 = float(model.params["depression"])
    b3 = float(model.params["interaction"])
    a = b3 ** 2 - tcrit ** 2 * V.loc["interaction", "interaction"]
    b = 2 * (b1 * b3 - tcrit ** 2 * V.loc["depression", "interaction"])
    c = b1 ** 2 - tcrit ** 2 * V.loc["depression", "depression"]
    disc = b ** 2 - 4 * a * c
    if disc < 0 or a == 0:
        return []
    root = np.sqrt(disc)
    return sorted([float((-b + root) / (2 * a) + mean_trait),
                   float((-b - root) / (2 * a) + mean_trait)])


def johnson_neyman(df: pd.DataFrame, dv: str, trait: str,
                   n_boot: int = C.N_BOOTSTRAP, seed: int = C.RANDOM_SEED) -> pd.DataFrame:
    """
    Johnson-Neyman boundaries with a percentile bootstrap confidence interval.

    The bootstrap matters: the boundary is a sample estimate, and reporting it
    as a point value overstates how precisely a threshold can be located.
    """
    _, model = fit_steps(df, dv, trait)
    obs = df[trait].astype(float)
    roots = jn_roots(model, obs.mean())
    if not roots:
        return pd.DataFrame([{
            "DV": dv, "Trait": C.TRAIT_LABELS[trait], "Root": None,
            "Note": "No real solution in the parameter space",
        }])

    in_range = [r for r in roots if obs.min() <= r <= obs.max()]
    boot = np.array([])
    if in_range and n_boot:
        rng = np.random.default_rng(seed)
        vals = []
        idx = np.arange(len(df))
        for _ in range(n_boot):
            d = _recentre(df.iloc[rng.choice(idx, len(df), replace=True)].reset_index(drop=True))
            try:
                _, mb = fit_steps(d, dv, trait)
                rb = jn_roots(mb, d[trait].astype(float).mean())
                inr = [r for r in rb
                       if d[trait].min() <= r <= d[trait].max()]
                if inr:
                    vals.append(inr[0])
            except Exception:
                continue
        boot = np.array(vals)

    rows = []
    for i, root in enumerate(roots, start=1):
        within_obs = bool(obs.min() <= root <= obs.max())
        within_scale = bool(C.TRAIT_MIN <= root <= C.TRAIT_MAX)
        row = {
            "DV": dv, "Trait": C.TRAIT_LABELS[trait], "Root": i,
            "Trait_value": round(root, 3),
            "within_observed_range": within_obs,
            "within_scale_range": within_scale,
            "Note": ("" if within_obs else
                     "outside observed range" if within_scale else
                     f"OUTSIDE POSSIBLE SCALE RANGE ({C.TRAIT_MIN}-{C.TRAIT_MAX}) "
                     "— not interpretable"),
        }
        if within_obs:
            cut = int(np.ceil(root))
            above = obs >= cut
            row.update({
                "pct_below": round(float((obs <= root).mean()) * 100, 1),
                "pct_above": round(float((obs > root).mean()) * 100, 1),
                "integer_cutpoint": cut,
                "n_at_or_above": int(above.sum()),
                "mean_depression_above": round(float(df.loc[above, "depression"].mean()), 2),
                "sd_depression_above": round(float(df.loc[above, "depression"].std(ddof=1)), 2),
            })
            if len(boot) > 10:
                lo, hi = np.percentile(boot, [2.5, 97.5])
                row.update({
                    "boot_CI_lower": round(float(lo), 2),
                    "boot_CI_upper": round(float(hi), 2),
                    "pct_above_at_CI_lower": round(float((obs > lo).mean()) * 100, 1),
                    "pct_above_at_CI_upper": round(float((obs > hi).mean()) * 100, 1),
                    "n_valid_resamples": int(len(boot)),
                })
        rows.append(row)
    return pd.DataFrame(rows)


def bootstrap_delta_r2(df: pd.DataFrame, dv: str, trait: str,
                       n_boot: int = C.N_BOOTSTRAP, seed: int = C.RANDOM_SEED) -> dict:
    """Percentile bootstrap CI for the increment in R-squared."""
    s1, s2 = fit_steps(df, dv, trait)
    point = float(s2.rsquared - s1.rsquared)
    rng = np.random.default_rng(seed)
    idx = np.arange(len(df))
    vals = []
    for _ in range(n_boot):
        d = _recentre(df.iloc[rng.choice(idx, len(df), replace=True)].reset_index(drop=True))
        try:
            a, b = fit_steps(d, dv, trait)
            vals.append(float(b.rsquared - a.rsquared))
        except Exception:
            continue
    vals = np.array(vals)
    return {
        "DV": dv, "Trait": C.TRAIT_LABELS[trait],
        "delta_R2": round(point, 4),
        "boot_CI_lower": round(float(np.percentile(vals, 2.5)), 4),
        "boot_CI_upper": round(float(np.percentile(vals, 97.5)), 4),
        "n_resamples": int(len(vals)),
    }


# ===========================================================================
# SENSITIVITY (NOT post-hoc power)
# ===========================================================================
def power_at(n: int, f2: float, k: int = C.N_PREDICTORS, alpha: float = C.ALPHA) -> float:
    """Power of the single-df F test for the interaction term."""
    df2 = n - k - 1
    if df2 <= 0:
        return 0.0
    crit = stats.f.ppf(1 - alpha, 1, df2)
    return float(1 - stats.ncf.cdf(crit, 1, df2, f2 * n))


def n_for_power(f2: float, target: float = C.TARGET_POWER, cap: int = 50000) -> int | None:
    if f2 <= 0:
        return None
    for n in range(10, cap):
        if power_at(n, f2) >= target:
            return n
    return None


def minimum_detectable_f2(n: int, target: float = C.TARGET_POWER) -> float:
    """Smallest f2 this design could detect at the target power."""
    lo, hi = 1e-8, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if power_at(n, mid) < target:
            lo = mid
        else:
            hi = mid
    return hi


def sensitivity_analysis(df: pd.DataFrame, results: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """
    Design sensitivity plus replication planning.

    Post-hoc power computed from an observed effect is a monotone transform of
    the p-value and carries no information (Hoenig & Heisey, 2001, Am. Stat.
    55(1), 19-24). This reports the design-based question instead: what is the
    smallest effect this design could have detected?
    """
    n = len(df)
    f2_min = minimum_detectable_f2(n)
    summary = {
        "N": n,
        "n_predictors": C.N_PREDICTORS,
        "alpha": C.ALPHA,
        "target_power": C.TARGET_POWER,
        "minimum_detectable_f2": round(f2_min, 4),
    }
    for r2 in (0.30, 0.50):
        summary[f"min_detectable_delta_R2_at_R2_{r2:.2f}"] = round(f2_min * (1 - r2), 4)

    rows = []
    focus = results[results["p_uncorrected"] < C.PROBE_THRESHOLD]
    for _, row in focus.iterrows():
        f2 = float(row["f2"])
        for s in C.SHRINKAGE_SCENARIOS:
            rows.append({
                "DV": row["DV"], "Trait": row["Trait_label"],
                "delta_R2_observed": row["delta_R2"],
                "f2_observed": round(f2, 4),
                "power_at_current_N": round(power_at(n, f2), 3),
                "assumed_true_effect": f"{s:.0%} of observed",
                "N_required_for_power_80": n_for_power(f2 * s),
            })
    return summary, pd.DataFrame(rows)


# ===========================================================================
# SENSITIVITY ANALYSES REQUESTED BY REVIEWERS
# ===========================================================================
def individual_au_analysis(df: pd.DataFrame, trait: str) -> pd.DataFrame:
    """Repeat the moderation on each AU separately, to localise the effect."""
    rows = []
    for au in C.AU_COLUMNS:
        y = df[au].astype(float)
        X = sm.add_constant(pd.DataFrame({
            "depression": df["depression_c"], "trait": df[f"{trait}_c"],
            "sex_male": df["sex_male"], "age": df["age"],
            "interaction": df["depression_c"] * df[f"{trait}_c"],
        }, index=df.index))
        m = sm.OLS(y, X).fit()
        ci = m.conf_int().loc["interaction"]
        rows.append({
            "Trait": C.TRAIT_LABELS[trait], "AU": au, "Label": C.AU_LABELS[au],
            "b_interaction": round(float(m.params["interaction"]), 5),
            "SE": round(float(m.bse["interaction"]), 5),
            "CI_lower": round(float(ci.iloc[0]), 5),
            "CI_upper": round(float(ci.iloc[1]), 5),
            "t": round(float(m.tvalues["interaction"]), 3),
            "p": round(float(m.pvalues["interaction"]), 4),
            "R2": round(float(m.rsquared), 4),
        })
    return pd.DataFrame(rows).sort_values("p").reset_index(drop=True)


def nonlinearity_analysis(df: pd.DataFrame, dv: str, trait: str) -> dict:
    """Test the linearity assumption with quadratic and categorical models."""
    y = df[dv].astype(float)
    base = pd.DataFrame({
        "depression": df["depression_c"], "trait": df[f"{trait}_c"],
        "sex_male": df["sex_male"], "age": df["age"],
        "interaction": df["depression_c"] * df[f"{trait}_c"],
    }, index=df.index)
    linear = sm.OLS(y, sm.add_constant(base)).fit()

    quad = base.copy()
    quad["depression_sq"] = df["depression_c"] ** 2
    quad["interaction_sq"] = (df["depression_c"] ** 2) * df[f"{trait}_c"]
    quadratic = sm.OLS(y, sm.add_constant(quad)).fit()
    f_stat, f_p, f_df = quadratic.compare_f_test(linear)

    bands = pd.cut(df["depression"],
                   [b[0] - 1 for b in C.SEVERITY_BANDS] + [C.SEVERITY_BANDS[-1][1] + 1],
                   labels=[b[2] for b in C.SEVERITY_BANDS])
    dummies = pd.get_dummies(bands, drop_first=True).astype(float)
    dummies = dummies.loc[:, dummies.sum() > 0]

    cat_rows, joint = [], None
    cat_r2 = np.nan
    if len(dummies.columns):
        Xc = pd.DataFrame({"trait": df[f"{trait}_c"], "sex_male": df["sex_male"],
                           "age": df["age"]}, index=df.index)
        for col in dummies.columns:
            Xc[f"band_{col}"] = dummies[col].values
            Xc[f"band_{col}_x_trait"] = dummies[col].values * df[f"{trait}_c"].values
        cat = sm.OLS(y, sm.add_constant(Xc)).fit()
        cat_r2 = float(cat.rsquared)
        terms = [f"band_{c}_x_trait" for c in dummies.columns]
        ft = cat.f_test(", ".join(f"{t}=0" for t in terms))
        joint = {"F": round(float(np.ravel(ft.fvalue)[0]), 3),
                 "p": round(float(np.ravel(ft.pvalue)[0]), 4),
                 "df_num": len(terms), "df_denom": int(cat.df_resid)}
        for col in dummies.columns:
            k = f"band_{col}_x_trait"
            cat_rows.append({
                "Contrast": f"{col} vs reference",
                "b": round(float(cat.params[k]), 5),
                "SE": round(float(cat.bse[k]), 5),
                "t": round(float(cat.tvalues[k]), 3),
                "p": round(float(cat.pvalues[k]), 4),
            })

    return {
        "linear": {"b_interaction": round(float(linear.params["interaction"]), 5),
                   "p": round(float(linear.pvalues["interaction"]), 4),
                   "R2": round(float(linear.rsquared), 4),
                   "AIC": round(float(linear.aic), 2)},
        "quadratic": {"b_depression_sq": round(float(quadratic.params["depression_sq"]), 6),
                      "p_depression_sq": round(float(quadratic.pvalues["depression_sq"]), 4),
                      "p_interaction_sq": round(float(quadratic.pvalues["interaction_sq"]), 4),
                      "R2": round(float(quadratic.rsquared), 4),
                      "AIC": round(float(quadratic.aic), 2),
                      "nested_F": round(float(f_stat), 3),
                      "nested_p": round(float(f_p), 4),
                      "df": int(f_df)},
        "categorical": {"joint_test": joint, "contrasts": cat_rows,
                        "R2": round(cat_r2, 4) if cat_r2 == cat_r2 else None},
    }


def variance_decomposition(df: pd.DataFrame, dv: str) -> pd.DataFrame:
    """Show which predictors drive model fit, and test for overfitting."""
    y = df[dv].astype(float)
    blocks = {
        "Depression only": ["depression"],
        "Age + sex only": ["sex_male", "age"],
        "Depression + age + sex": ["depression", "sex_male", "age"],
    }
    full = pd.DataFrame({"depression": df["depression_c"],
                         "sex_male": df["sex_male"], "age": df["age"]}, index=df.index)
    rows = []
    for label, cols in blocks.items():
        m = sm.OLS(y, sm.add_constant(full[cols])).fit()
        rows.append({"DV": dv, "Predictors": label,
                     "R2": round(float(m.rsquared), 4),
                     "adj_R2": round(float(m.rsquared_adj), 4)})
    r, p = stats.pearsonr(df["depression"], y)
    rows.append({"DV": dv, "Predictors": "bivariate r(depression, DV)",
                 "R2": round(float(r), 4), "adj_R2": round(float(p), 6)})
    return pd.DataFrame(rows)


def cross_validated_r2(df: pd.DataFrame, dv: str, trait: str,
                       folds: int = C.CV_FOLDS, seed: int = 42) -> dict:
    """K-fold cross-validated R-squared, to test whether high fit is overfitting."""
    y = df[dv].astype(float).to_numpy()
    X = pd.DataFrame({
        "depression": df["depression_c"], "trait": df[f"{trait}_c"],
        "sex_male": df["sex_male"], "age": df["age"],
        "interaction": df["depression_c"] * df[f"{trait}_c"],
    }, index=df.index).to_numpy()
    X = np.column_stack([np.ones(len(X)), X])

    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(y))
    preds = np.empty(len(y))
    for f in range(folds):
        test = idx[f::folds]
        train = np.setdiff1d(idx, test)
        beta, *_ = np.linalg.lstsq(X[train], y[train], rcond=None)
        preds[test] = X[test] @ beta

    ss_res = float(((y - preds) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    in_sample = sm.OLS(y, X).fit().rsquared
    return {
        "DV": dv, "Trait": C.TRAIT_LABELS[trait],
        "in_sample_R2": round(float(in_sample), 4),
        "cross_validated_R2": round(1 - ss_res / ss_tot, 4),
        "shrinkage": round(float(in_sample) - (1 - ss_res / ss_tot), 4),
        "folds": folds,
    }


def covariate_summary(results: pd.DataFrame) -> pd.DataFrame:
    """How often sex and age reached significance across models."""
    rows = []
    for name, col in (("Sex (male)", "p_sex"), ("Age", "p_age")):
        sig = results[results[col] < C.ALPHA]
        rows.append({
            "Covariate": name,
            "n_significant": len(sig),
            "n_models": len(results),
            "p_min": round(float(results[col].min()), 4),
            "p_max": round(float(results[col].max()), 4),
            "models_significant": "; ".join(
                f"{r['DV']} x {r['Trait']}" for _, r in sig.iterrows()) or "none",
        })
    return pd.DataFrame(rows)


def family_wise_error(n_tests: int, alpha: float = C.ALPHA) -> float:
    return float(1 - (1 - alpha) ** n_tests)
