"""
test_pipeline.py — Verify the pipeline is statistically correct.

These tests check the STATISTICS, not just that the code runs. Several verify
routines against closed-form results or against properties that must hold
mathematically, so a silent regression in the maths will fail the test.

USAGE (Windows cmd)
-------------------
    python tests\\test_pipeline.py

USAGE (macOS / Linux)
---------------------
    python tests/test_pipeline.py

With pytest installed:
    pytest tests/ -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import config as C  # noqa: E402
import fvpd  # noqa: E402


def make_test_data(n=200, seed=1, interaction_strength=0.0) -> pd.DataFrame:
    """
    Synthesise data with a KNOWN interaction, so recovery can be checked.

    Returns a frame in the pipeline's INTERNAL format, obtained by routing raw
    columns through the real loader — so the tests exercise the same code path
    that user data takes, rather than a parallel one that could drift.
    """
    rng = np.random.default_rng(seed)
    raw = pd.DataFrame({
        "Speaker ID": [f"T{i:04d}" for i in range(n)],
        "Age": rng.integers(18, 26, n),
        "Gender": rng.choice(["F", "M"], n),
        "PHQ-9": rng.integers(0, 28, n),
    })
    for code in C.TRAITS:
        raw[C.TRAIT_LABELS[code]] = rng.integers(3, 16, n)

    dep_c = raw["PHQ-9"] - raw["PHQ-9"].mean()
    neu_c = raw["Neuroticism"] - raw["Neuroticism"].mean()
    signal = 0.01 * dep_c + interaction_strength * dep_c * neu_c

    for au in C.AU_COLUMNS:
        raw[au] = np.clip(0.4 + signal + rng.normal(0, 0.08, n), 0, 1)

    tmp = ROOT / "outputs" / f"_test_tmp_{seed}_{n}.csv"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    raw.to_csv(tmp, index=False)
    try:
        return fvpd.load_dataset(str(tmp))
    finally:
        tmp.unlink(missing_ok=True)


# ===========================================================================
PASSED, FAILED = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSED.append(name)
        print(f"  PASS  {name}")
    else:
        FAILED.append((name, detail))
        print(f"  FAIL  {name}  {detail}")


# ===========================================================================
def test_construct_definitions():
    print("\n[1] Construct definitions")
    df = make_test_data(50)
    au = df[C.AU_COLUMNS].astype(float)

    expected_dfi = au[C.DFI_AUS].mean(axis=1)
    check("DFI = mean of its four AUs",
          np.allclose(df["DFI"], expected_dfi))

    expected_pas = 1 - au[C.PAS_AUS].mean(axis=1)
    check("PAS = 1 - mean(AU06, AU12)",
          np.allclose(df["PAS"], expected_pas))

    expected_bad = au.std(axis=1, ddof=1)
    check("BAD uses the sample SD (ddof=1)",
          np.allclose(df["BAD"], expected_bad))

    check("BAD differs from the population SD (ddof=0)",
          not np.allclose(df["BAD"], au.std(axis=1, ddof=0)),
          "ddof choice has no effect — check the implementation")

    check("Predictors are mean-centred",
          abs(df["depression_c"].mean()) < 1e-10
          and abs(df["N_c"].mean()) < 1e-10)


def test_interaction_recovery():
    print("\n[2] Interaction recovery")
    null = make_test_data(300, seed=2, interaction_strength=0.0)
    res_null = fvpd.moderation_table(null)
    p_null = float(res_null[(res_null.DV == "PAS") &
                            (res_null.Trait == "N")]["p_uncorrected"].iloc[0])
    check("No interaction detected when none was simulated",
          p_null > 0.05, f"p = {p_null:.4f}")

    real = make_test_data(300, seed=3, interaction_strength=0.002)
    res_real = fvpd.moderation_table(real)
    row = res_real[(res_real.DV == "PAS") & (res_real.Trait == "N")].iloc[0]
    check("Simulated interaction is detected",
          row["p_uncorrected"] < 0.05, f"p = {row['p_uncorrected']:.4f}")
    check("Recovered coefficient has the correct sign",
          row["b_interaction"] < 0,
          f"b = {row['b_interaction']} (PAS inverts the AU signal)")


def test_delta_r2():
    print("\n[3] Increment in R-squared")
    df = make_test_data(200, seed=4, interaction_strength=0.001)
    res = fvpd.moderation_table(df)
    row = res[(res.DV == "PAS") & (res.Trait == "N")].iloc[0]
    check("delta_R2 = R2(step2) - R2(step1)",
          abs(row["delta_R2"] - (row["R2_step2"] - row["R2_step1"])) < 1e-4)
    check("delta_R2 is non-negative",
          bool((res["delta_R2"] >= -1e-9).all()))
    expected_f2 = row["delta_R2"] / (1 - row["R2_step2"])
    check("f2 = delta_R2 / (1 - R2_full)",
          abs(row["f2"] - expected_f2) < 1e-3)


def test_multiplicity():
    print("\n[4] Multiplicity corrections")
    p = np.array([0.001, 0.01, 0.02, 0.03, 0.05, 0.2, 0.5, 0.9])
    q = fvpd.benjamini_hochberg(p)
    check("BH q-values are >= raw p-values", bool((q >= p - 1e-12).all()))
    check("BH q-values are monotone in p",
          bool((np.diff(q[np.argsort(p)]) >= -1e-12).all()))
    check("BH q-values are bounded by 1", bool((q <= 1.0).all()))
    expected = min(1.0, 0.001 * 8 / 1)
    check("BH smallest p matches the closed form",
          abs(q[0] - expected) < 1e-9, f"{q[0]} vs {expected}")
    check("Family-wise error rate formula",
          abs(fvpd.family_wise_error(15) - (1 - 0.95 ** 15)) < 1e-12)


def test_simple_slopes():
    print("\n[5] Simple slopes")
    df = make_test_data(200, seed=5, interaction_strength=0.001)
    _, model = fvpd.fit_steps(df, "PAS", "N")

    b0, *_ = fvpd.conditional_effect(model, 0.0)
    check("Slope at the trait mean equals the main effect",
          abs(b0 - float(model.params["depression"])) < 1e-10)

    sd = df["N"].std(ddof=1)
    b_lo, *_ = fvpd.conditional_effect(model, -sd)
    b_hi, *_ = fvpd.conditional_effect(model, sd)
    expected = float(model.params["interaction"]) * 2 * sd
    check("Slope difference across +/-1 SD equals b_int x 2SD",
          abs((b_hi - b_lo) - expected) < 1e-8)

    slopes = fvpd.simple_slopes(df, "PAS", "N")
    check("Simple-slope CIs bracket the estimates",
          bool(((slopes["CI_lower"] <= slopes["slope"]) &
                (slopes["slope"] <= slopes["CI_upper"])).all()))


def test_johnson_neyman():
    print("\n[6] Johnson-Neyman")
    df = make_test_data(250, seed=6, interaction_strength=0.0025)
    _, model = fvpd.fit_steps(df, "PAS", "N")
    roots = fvpd.jn_roots(model, df["N"].mean())
    check("The quadratic returns two roots", len(roots) == 2, f"got {len(roots)}")

    if len(roots) == 2:
        tcrit = stats.t.ppf(0.975, model.df_resid)
        ok = True
        for root in roots:
            b, se, *_ = fvpd.conditional_effect(model, root - df["N"].mean())
            if abs(abs(b / se) - tcrit) > 1e-4:
                ok = False
        check("At each root |t| equals the critical value", ok)

    jn = fvpd.johnson_neyman(df, "PAS", "N", n_boot=0)
    check("Roots outside the scale range are flagged",
          bool(((jn["within_scale_range"]) |
                (jn["Note"].str.contains("OUTSIDE", na=False))).all()))


def test_sensitivity():
    print("\n[7] Sensitivity analysis")
    check("Power increases with N",
          fvpd.power_at(200, 0.05) > fvpd.power_at(50, 0.05))
    check("Power increases with effect size",
          fvpd.power_at(100, 0.15) > fvpd.power_at(100, 0.02))
    check("Power at a zero effect equals alpha",
          abs(fvpd.power_at(100, 1e-12) - C.ALPHA) < 0.01)

    f2 = 0.08
    n = fvpd.n_for_power(f2)
    check("n_for_power reaches the target",
          fvpd.power_at(n, f2) >= C.TARGET_POWER, f"N = {n}")
    check("n_for_power is minimal",
          fvpd.power_at(n - 1, f2) < C.TARGET_POWER)

    mdes = fvpd.minimum_detectable_f2(103)
    check("minimum_detectable_f2 achieves the target power",
          abs(fvpd.power_at(103, mdes) - C.TARGET_POWER) < 0.01,
          f"f2 = {mdes:.4f}")


def test_cronbach():
    print("\n[8] Cronbach's alpha")
    rng = np.random.default_rng(11)
    n = 300
    factor = rng.normal(0, 1, n)
    consistent = pd.DataFrame({f"i{j}": factor + rng.normal(0, 0.3, n) for j in range(5)})
    noise = pd.DataFrame({f"i{j}": rng.normal(0, 1, n) for j in range(5)})

    a_high = fvpd.cronbach_alpha(consistent)
    a_low = fvpd.cronbach_alpha(noise)
    check("Alpha is high for correlated items", a_high > 0.85, f"{a_high:.3f}")
    check("Alpha is near zero for independent items", abs(a_low) < 0.25, f"{a_low:.3f}")
    check("Alpha never exceeds 1", a_high <= 1.0)


def test_cross_validation():
    print("\n[9] Cross-validation")
    df = make_test_data(200, seed=12, interaction_strength=0.001)
    cv = fvpd.cross_validated_r2(df, "PAS", "N")
    check("Cross-validated R2 does not exceed in-sample R2",
          cv["cross_validated_R2"] <= cv["in_sample_R2"] + 1e-9,
          f"{cv['cross_validated_R2']} vs {cv['in_sample_R2']}")
    check("Shrinkage is reported", "shrinkage" in cv)


def test_column_matching():
    print("\n[10] Column-name matching")
    df = pd.DataFrame({"PHQ-9": [1], "Speaker ID": ["x"], "Openness\n(O)": [5]})
    check("Matches punctuation variants",
          fvpd.find_column(df, "PHQ9") == "PHQ-9")
    check("Matches across line breaks",
          fvpd.find_column(df, "Openness") == "Openness\n(O)")
    check("Matches case-insensitively",
          fvpd.find_column(df, "speaker id") == "Speaker ID")
    check("Returns None when absent",
          fvpd.find_column(df, "Nonexistent") is None)


def test_end_to_end():
    print("\n[11] End to end")
    path = ROOT / "data" / "synthetic_FVPD.csv"
    if not path.exists():
        print("  SKIP  synthetic_FVPD.csv not found "
              "(run: python src/make_synthetic.py)")
        return
    df = fvpd.load_dataset(str(path))
    check("Synthetic dataset loads", len(df) > 0, f"N = {len(df)}")

    res = fvpd.moderation_table(df)
    check("All DV x trait models are estimated",
          len(res) == len(C.DVS) * len(C.TRAITS), f"{len(res)} models")
    check("All p-values lie in [0, 1]",
          bool(((res["p_uncorrected"] >= 0) & (res["p_uncorrected"] <= 1)).all()))
    check("CIs bracket every coefficient",
          bool(((res["CI_lower"] <= res["b_interaction"]) &
                (res["b_interaction"] <= res["CI_upper"])).all()))
    check("Bonferroni p >= uncorrected p",
          bool((res["p_bonferroni"] >= res["p_uncorrected"] - 1e-9).all()))

    rel = fvpd.composite_reliability(df)
    check("Reliability is computed for every composite", len(rel) == 3)


# ===========================================================================
def main() -> int:
    print("=" * 68)
    print("FVPD PIPELINE TEST SUITE")
    print("=" * 68)

    for test in (test_construct_definitions, test_interaction_recovery,
                 test_delta_r2, test_multiplicity, test_simple_slopes,
                 test_johnson_neyman, test_sensitivity, test_cronbach,
                 test_cross_validation, test_column_matching, test_end_to_end):
        try:
            test()
        except Exception as exc:
            FAILED.append((test.__name__, f"raised {type(exc).__name__}: {exc}"))
            print(f"  ERROR {test.__name__}: {exc}")

    print("\n" + "=" * 68)
    print(f"{len(PASSED)} passed, {len(FAILED)} failed")
    print("=" * 68)
    if FAILED:
        for name, detail in FAILED:
            print(f"  FAILED: {name}  {detail}")
        return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
