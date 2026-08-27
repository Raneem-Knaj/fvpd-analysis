"""
run_analysis.py — Main entry point.

Reproduces every statistical result reported in the manuscript, writing one
Excel workbook plus individual CSVs to outputs/.

USAGE (Windows cmd)
-------------------
    python src\\run_analysis.py --features data\\synthetic_FVPD.csv
    python src\\run_analysis.py --features features.xlsx --personality traits.xlsx
    python src\\run_analysis.py --features data.csv --quick     (skip bootstraps)

USAGE (macOS / Linux)
---------------------
    python src/run_analysis.py --features data/synthetic_FVPD.csv

OUTPUTS
-------
    outputs/results.xlsx           all tables in one workbook
    outputs/table1_*.csv           descriptives, severity, correlations
    outputs/table2_moderation.csv  the 15 moderation models
    outputs/simple_slopes.csv
    outputs/johnson_neyman.csv
    outputs/sensitivity_*.csv
    outputs/supplementary_*.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config as C  # noqa: E402
import fvpd  # noqa: E402


def rule(title: str) -> None:
    print("\n" + "=" * 76)
    print(title)
    print("=" * 76)


def main(features: str, personality: str | None, quick: bool, no_boot: bool) -> None:
    n_boot = 0 if (quick or no_boot) else C.N_BOOTSTRAP

    rule("LOADING DATA")
    df = fvpd.load_dataset(features, personality)
    n = len(df)
    print(f"N = {n}")
    print(f"Sex: {df['sex'].value_counts().to_dict()}")
    if n_boot:
        print(f"Bootstrap resamples: {n_boot:,} (use --quick to skip)")
    else:
        print("Bootstrap: SKIPPED (--quick). Confidence intervals for the")
        print("Johnson-Neyman boundary and delta R2 will not be produced.")

    sheets: dict[str, pd.DataFrame] = {}

    # ---------------------------------------------------------------- Table 1
    rule("TABLE 1 — DESCRIPTIVE STATISTICS")
    desc = fvpd.descriptives(df)
    print(desc.to_string(index=False))
    sheets["Table1_Descriptives"] = desc

    severity = fvpd.severity_distribution(df)
    print("\nDepression severity distribution")
    print(severity.to_string(index=False))
    sheets["Severity_Distribution"] = severity

    corr = fvpd.trait_correlations(df)
    print("\nBivariate correlations with depression score")
    print(corr.to_string(index=False))
    sheets["Trait_Correlations"] = corr

    # ------------------------------------------------------------ Reliability
    rule("COMPOSITE RELIABILITY")
    rel = fvpd.composite_reliability(df)
    print(rel.to_string(index=False))
    sheets["Composite_Reliability"] = rel

    comp = fvpd.component_correlations(df)
    print("\nComponent-level correlations")
    print(comp.to_string(index=False))
    sheets["Component_Correlations"] = comp

    # ---------------------------------------------------------------- Table 2
    rule("TABLE 2 — MODERATION MODELS")
    results = fvpd.moderation_table(df)
    show = ["DV", "Trait", "b_interaction", "SE", "CI_lower", "CI_upper",
            "t", "p_uncorrected", "q_BH", "p_bonferroni", "R2_step2",
            "delta_R2", "sig_uncorrected"]
    print(results[show].to_string(index=False))
    sheets["Table2_Moderation"] = results

    fwe = fvpd.family_wise_error(len(results))
    n_sig = int((results["p_uncorrected"] < C.ALPHA).sum())
    n_bh = int(results["survives_BH"].sum())
    n_bonf = int(results["survives_Bonferroni"].sum())

    print(f"\nModels: {len(results)}")
    print(f"Significant uncorrected (alpha = {C.ALPHA}): {n_sig}")
    print(f"Surviving Benjamini-Hochberg FDR:           {n_bh}")
    print(f"Surviving Bonferroni:                       {n_bonf}")
    print(f"Family-wise Type I error rate:              {fwe:.1%}")
    if n_sig and not n_bh:
        print("\n  NOTE: results significant before correction do not survive it.")
        print("  These are exploratory and require confirmatory replication.")

    covs = fvpd.covariate_summary(results)
    print("\nCovariates")
    print(covs.to_string(index=False))
    sheets["Covariate_Summary"] = covs

    # ------------------------------------------------- Probe notable effects
    notable = results[results["p_uncorrected"] < C.PROBE_THRESHOLD]
    if notable.empty:
        print(f"\nNo interaction reached p < {C.PROBE_THRESHOLD}; "
              "simple slopes and Johnson-Neyman not computed.")
    else:
        rule(f"SIMPLE SLOPES (interactions with p < {C.PROBE_THRESHOLD})")
        slopes = pd.concat(
            [fvpd.simple_slopes(df, r["DV"], r["Trait"]) for _, r in notable.iterrows()],
            ignore_index=True)
        print(slopes.to_string(index=False))
        sheets["Simple_Slopes"] = slopes

        rule("JOHNSON-NEYMAN BOUNDARIES")
        if n_boot:
            print(f"Bootstrapping {n_boot:,} resamples per interaction...")
        jn = pd.concat(
            [fvpd.johnson_neyman(df, r["DV"], r["Trait"], n_boot=n_boot)
             for _, r in notable.iterrows()],
            ignore_index=True)
        print(jn.to_string(index=False))
        sheets["Johnson_Neyman"] = jn

        if n_boot:
            for _, row in jn.iterrows():
                if row.get("boot_CI_lower") == row.get("boot_CI_lower") and \
                        pd.notna(row.get("boot_CI_lower")):
                    print(f"\n  {row['Trait']} boundary = {row['Trait_value']:.2f}, "
                          f"95% CI [{row['boot_CI_lower']}, {row['boot_CI_upper']}]")
                    print(f"  Proportion of the sample above the boundary ranges from "
                          f"{row['pct_above_at_CI_upper']}% to "
                          f"{row['pct_above_at_CI_lower']}% across that interval.")
                    print("  The boundary is therefore not precisely located.")

            rule("EFFECT SIZE CONFIDENCE INTERVALS")
            dr2 = pd.DataFrame([
                fvpd.bootstrap_delta_r2(df, r["DV"], r["Trait"], n_boot=n_boot)
                for _, r in notable.iterrows()])
            print(dr2.to_string(index=False))
            sheets["DeltaR2_Bootstrap"] = dr2

    # ------------------------------------------------------------ Sensitivity
    rule("SENSITIVITY ANALYSIS")
    print("Post-hoc power is not reported: computed from an observed effect it")
    print("is a monotone transform of the p-value and carries no information")
    print("(Hoenig & Heisey, 2001, Am. Stat. 55(1), 19-24).\n")
    summary, replication = fvpd.sensitivity_analysis(df, results)
    for k, v in summary.items():
        print(f"  {k}: {v}")
    sheets["Sensitivity_Summary"] = pd.DataFrame(
        [{"Item": k, "Value": v} for k, v in summary.items()])
    if not replication.empty:
        print("\nReplication planning")
        print(replication.to_string(index=False))
        sheets["Replication_Planning"] = replication

    # ------------------------------------------------------- Supplementary S1
    if not notable.empty:
        rule("SUPPLEMENTARY S1 — INDIVIDUAL ACTION UNITS")
        s1 = pd.concat(
            [fvpd.individual_au_analysis(df, t) for t in notable["Trait"].unique()],
            ignore_index=True)
        for trait in s1["Trait"].unique():
            sub = s1[s1["Trait"] == trait].head(5)
            print(f"\n{trait} — five smallest p-values across the 20 AUs:")
            print(sub[["AU", "Label", "b_interaction", "CI_lower",
                       "CI_upper", "p"]].to_string(index=False))
        sheets["SuppS1_Individual_AUs"] = s1

        # --------------------------------------------------- Supplementary S2
        rule("SUPPLEMENTARY S2 — LINEARITY OF THE DEPRESSION PREDICTOR")
        s2_rows = []
        for _, r in notable.iterrows():
            res = fvpd.nonlinearity_analysis(df, r["DV"], r["Trait"])
            label = f"{r['Trait_label']} x {r['DV']}"
            print(f"\n{label}")
            q = res["quadratic"]
            print(f"  Quadratic vs linear: F({q['df']}, {len(df) - 8}) = "
                  f"{q['nested_F']}, p = {q['nested_p']}")
            print("    -> quadratic term does NOT improve fit; linear specification supported"
                  if q["nested_p"] >= .05 else
                  "    -> quadratic term DOES improve fit; linearity questionable")
            s2_rows.append({"Model": label, "Test": "Quadratic vs linear (nested F)",
                            "Statistic": q["nested_F"], "p": q["nested_p"]})
            cat = res["categorical"]
            if cat["joint_test"]:
                j = cat["joint_test"]
                print(f"  Categorical joint test: F({j['df_num']}, {j['df_denom']}) = "
                      f"{j['F']}, p = {j['p']}")
                s2_rows.append({"Model": label, "Test": "Categorical joint test",
                                "Statistic": j["F"], "p": j["p"]})
                for c in cat["contrasts"]:
                    flag = "  <-- significant" if c["p"] < .05 else ""
                    print(f"    {c['Contrast']}: b = {c['b']:+.5f}, "
                          f"p = {c['p']}{flag}")
                    s2_rows.append({"Model": label, "Test": c["Contrast"],
                                    "Statistic": c["b"], "p": c["p"]})
        sheets["SuppS2_Linearity"] = pd.DataFrame(s2_rows)

        # ------------------------------------------------------- Model fit
        rule("MODEL FIT DIAGNOSTICS")
        var_rows = pd.concat([fvpd.variance_decomposition(df, dv) for dv in C.DVS],
                             ignore_index=True)
        print(var_rows.to_string(index=False))
        sheets["Variance_Decomposition"] = var_rows

        cv = pd.DataFrame([fvpd.cross_validated_r2(df, r["DV"], r["Trait"])
                           for _, r in notable.iterrows()])
        print("\nCross-validation (tests whether high fit reflects overfitting)")
        print(cv.to_string(index=False))
        sheets["Cross_Validation"] = cv

    # ----------------------------------------------------------------- Write
    rule("WRITING OUTPUTS")
    overview = pd.DataFrame([
        {"Item": "N", "Value": n},
        {"Item": "Models estimated", "Value": len(results)},
        {"Item": f"Significant uncorrected (alpha={C.ALPHA})", "Value": n_sig},
        {"Item": "Surviving Benjamini-Hochberg", "Value": n_bh},
        {"Item": "Surviving Bonferroni", "Value": n_bonf},
        {"Item": "Bonferroni-corrected alpha", "Value": round(C.ALPHA / len(results), 5)},
        {"Item": "Family-wise Type I error rate", "Value": f"{fwe:.1%}"},
        {"Item": "Minimum detectable f2 (power .80)",
         "Value": summary["minimum_detectable_f2"]},
        {"Item": "Bootstrap resamples", "Value": n_boot if n_boot else "skipped"},
    ])
    sheets = {"Overview": overview, **sheets}

    xlsx = C.OUTPUTS / "results.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name[:31], index=False)

    for name, table in sheets.items():
        table.to_csv(C.OUTPUTS / f"{name}.csv", index=False)

    print(overview.to_string(index=False))
    print(f"\nWorkbook: {xlsx}")
    print(f"CSVs:     {C.OUTPUTS}  ({len(sheets)} tables)")
    print("\nNext: python src/make_figures.py --features " + features)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="FVPD moderation analysis")
    ap.add_argument("--features", required=True,
                    help="File with participant IDs and AU columns")
    ap.add_argument("--personality", default=None,
                    help="Optional second file with traits and demographics")
    ap.add_argument("--quick", action="store_true",
                    help="Skip bootstrap CIs (much faster; for testing)")
    ap.add_argument("--no-bootstrap", action="store_true", help="Alias for --quick")
    args = ap.parse_args()
    main(args.features, args.personality, args.quick, args.no_bootstrap)
