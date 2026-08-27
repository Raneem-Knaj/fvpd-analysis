"""
temporal_features.py — Genuinely temporal facial measures.

WHY THIS EXISTS
---------------
Both reviewers pointed at the same underlying problem: the study uses video and
then collapses every recording to a single mean per AU, discarding all temporal
structure. The measure formerly called "Facial Expressivity Variability" did
not help, because it is the SD *across* already-time-averaged AU means — a
between-AU dispersion index with no temporal content at all. It has been
renamed BAD (Between-AU Dispersion) for that reason.

This is a substantive limitation, not a naming quibble. Depression is
associated with blunted affective *reactivity*, which is a property of how
expression changes over time. A mean cannot express it.

Now that frame-level data are cached, genuinely temporal measures cost nothing:

  FEV_temporal        mean over AUs of each AU's SD across TIME
                      (the measure BAD was mistakenly named for)
  AU_velocity         mean absolute frame-to-frame change, per second
  AU_acceleration     mean absolute change in velocity, per second squared
  duchenne_dwell      proportion of time spent actively smiling
  expression_entropy  Shannon entropy over discretised AU configurations
  n_expression_events count of sustained departures from baseline

USE THESE WITH RESTRAINT
------------------------
The manuscript already carries 15 parallel tests with a family-wise error rate
above 50%. Adding six dependent variables would give 90 models and turn an
exploratory study into an unconstrained search.

Report these as clearly labelled EXPLORATORY supplementary analyses. State
explicitly that the primary analysis remains the one in Table 2. Do not move
any of these into the main results without pre-registration.

USAGE
-----
    python src/temporal_features.py --personality questionnaires.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config as C  # noqa: E402
import fvpd  # noqa: E402

FRAMES_DIR = C.DATA / "frames"
NATIVE_FPS = 30.0
SMILE_THRESHOLD = 0.50
ENTROPY_BINS = 3
EVENT_SD_MULTIPLE = 1.5
EVENT_MIN_FRAMES = 15          # 0.5 s at 30 fps


def temporal_measures(df: pd.DataFrame, fps: float = NATIVE_FPS) -> dict:
    au = df[C.AU_COLUMNS].astype(float)

    # The measure BAD was mistakenly named for: variability over TIME.
    fev_temporal = float(au.std(axis=0, ddof=1).mean())

    diffs = au.diff().abs()
    velocity = float(diffs.mean(axis=0).mean() * fps)
    acceleration = float(au.diff().diff().abs().mean(axis=0).mean() * fps ** 2)

    smile = au[C.PAS_AUS].mean(axis=1)
    dwell = float((smile > SMILE_THRESHOLD).mean())

    binned = au.apply(lambda c: pd.cut(c, ENTROPY_BINS, labels=False,
                                       duplicates="drop"))
    configs = binned.astype(str).agg("|".join, axis=1)
    probs = configs.value_counts(normalize=True).to_numpy()
    entropy = float(-(probs * np.log2(probs)).sum())

    # Sustained departures from each AU's own baseline
    events = 0
    for col in C.DFI_AUS + C.PAS_AUS:
        series = au[col].to_numpy()
        threshold = series.mean() + EVENT_SD_MULTIPLE * series.std(ddof=1)
        above = series > threshold
        runs, current = 0, 0
        for flag in above:
            if flag:
                current += 1
            else:
                if current >= EVENT_MIN_FRAMES:
                    runs += 1
                current = 0
        if current >= EVENT_MIN_FRAMES:
            runs += 1
        events += runs

    return {
        "FEV_temporal": round(fev_temporal, 5),
        "AU_velocity": round(velocity, 5),
        "AU_acceleration": round(acceleration, 5),
        "duchenne_dwell": round(dwell, 5),
        "expression_entropy": round(entropy, 5),
        "n_expression_events": events,
        "n_frames": len(df),
    }


def main(personality: str | None, run_models: bool) -> None:
    if not FRAMES_DIR.exists() or not any(FRAMES_DIR.glob("*.csv")):
        raise SystemExit(
            f"\nERROR: no cached frame data in {FRAMES_DIR}\n"
            "Run: python src/extract_frames.py --videos <folder>\n"
            "Or for testing: python src/make_synthetic_frames.py\n")

    rows = []
    for path in sorted(FRAMES_DIR.glob("*.csv")):
        df = pd.read_csv(path)
        if "valid" in df.columns:
            df = df[df["valid"].astype(bool)]
        if len(df) < 60:
            print(f"  skipping {path.stem}: only {len(df)} valid frames")
            continue
        record = {"Speaker ID": path.stem}
        record.update(temporal_measures(df))
        rows.append(record)

    temporal = pd.DataFrame(rows)
    out = C.DATA / "temporal_features.csv"
    temporal.to_csv(out, index=False)

    print("=" * 74)
    print("TEMPORAL FEATURES (EXPLORATORY)")
    print("=" * 74)
    print(f"\nN = {len(temporal)} -> {out}\n")
    measures = ["FEV_temporal", "AU_velocity", "AU_acceleration",
                "duchenne_dwell", "expression_entropy", "n_expression_events"]
    for col in measures:
        v = temporal[col].astype(float)
        print(f"  {col:20s} M = {v.mean():9.4f}, SD = {v.std(ddof=1):8.4f}, "
              f"range {v.min():.4f}–{v.max():.4f}")

    # ------------------------------------------- BAD vs FEV_temporal
    step1 = C.DATA / "features_step01.csv"
    if step1.exists():
        static = pd.read_csv(step1)
        merged = static.merge(temporal, on="Speaker ID", suffixes=("", "_t"))
        if "BAD" in merged.columns:
            r = float(merged["BAD"].astype(float).corr(
                merged["FEV_temporal"].astype(float)))
            print("\n" + "=" * 74)
            print("BETWEEN-AU DISPERSION vs TEMPORAL VARIABILITY")
            print("=" * 74)
            print(f"\n  r(BAD, FEV_temporal) = {r:.3f}")
            if abs(r) < 0.5:
                print("\n  These are weakly related: they measure DIFFERENT things.")
                print("  This is direct empirical support for renaming the published")
                print("  measure. The original name implied temporal variability;")
                print("  the measure does not capture it.")
            else:
                print("\n  Substantially correlated, but still conceptually distinct.")
                print("  Report the correlation and keep the constructs separate.")

    # --------------------------------------------------- exploratory models
    if run_models and personality:
        print("\n" + "=" * 74)
        print("EXPLORATORY MODERATION ON TEMPORAL MEASURES")
        print("=" * 74)
        print("\n  WARNING: these are additional tests on top of the 15 already")
        print("  reported. Treat as hypothesis-generating supplementary material")
        print("  only. Do not promote to primary results without pre-registration.\n")

        pers = fvpd.read_table(personality)
        id_col = fvpd.find_column(pers, C.COLUMN_MAP["participant_id"])
        pers = pers.rename(columns={id_col: "Speaker ID"})
        merged = temporal.merge(pers, on="Speaker ID")

        merged["depression"] = merged[fvpd.find_column(
            merged, C.COLUMN_MAP["depression"])].astype(float)
        merged["age"] = merged[fvpd.find_column(merged, C.COLUMN_MAP["age"])].astype(float)
        sex = merged[fvpd.find_column(merged, C.COLUMN_MAP["sex"])].astype(str)
        merged["sex_male"] = (sex.str.strip().str.upper().str[0] == "M").astype(float)
        for code in C.TRAITS:
            merged[code] = merged[fvpd.find_column(
                merged, C.COLUMN_MAP[C.TRAIT_KEYS[code]])].astype(float)

        merged["depression_c"] = merged["depression"] - merged["depression"].mean()
        for code in C.TRAITS:
            merged[f"{code}_c"] = merged[code] - merged[code].mean()

        model_rows = []
        for dv in measures:
            y = merged[dv].astype(float)
            for code in C.TRAITS:
                X = sm.add_constant(pd.DataFrame({
                    "depression": merged["depression_c"],
                    "trait": merged[f"{code}_c"],
                    "sex_male": merged["sex_male"], "age": merged["age"],
                    "interaction": merged["depression_c"] * merged[f"{code}_c"],
                }, index=merged.index))
                m = sm.OLS(y, X).fit()
                ci = m.conf_int().loc["interaction"]
                model_rows.append({
                    "DV": dv, "Trait": C.TRAIT_LABELS[code],
                    "b_interaction": round(float(m.params["interaction"]), 6),
                    "CI_lower": round(float(ci.iloc[0]), 6),
                    "CI_upper": round(float(ci.iloc[1]), 6),
                    "p_uncorrected": round(float(m.pvalues["interaction"]), 4),
                    "R2": round(float(m.rsquared), 4),
                    "p_depression_main": round(float(m.pvalues["depression"]), 4),
                })

        models = pd.DataFrame(model_rows)
        models["q_BH"] = np.round(
            fvpd.benjamini_hochberg(models["p_uncorrected"].values), 4)
        models.to_csv(C.OUTPUTS / "SuppS4_temporal_moderation.csv", index=False)

        n_tests = len(models)
        print(f"  Tests run here: {n_tests}")
        print(f"  Cumulative with the primary analysis: {n_tests + 15}")
        print(f"  Family-wise error rate for that combined family: "
              f"{fvpd.family_wise_error(n_tests + 15):.1%}\n")

        notable = models[models["p_uncorrected"] < 0.05]
        if len(notable):
            print("  Uncorrected p < .05 (NONE of these is confirmatory):")
            print(notable[["DV", "Trait", "b_interaction", "p_uncorrected",
                           "q_BH"]].to_string(index=False))
            if not (models["q_BH"] < 0.05).any():
                print("\n  None survives FDR correction.")
        else:
            print("  No interaction reached p < .05.")

        main_effects = models[models["p_depression_main"] < 0.05]
        if len(main_effects):
            dvs = sorted(main_effects["DV"].unique())
            print(f"\n  Depression main effect significant on: {', '.join(dvs)}")
            print("  Worth reporting: these are temporal properties that the")
            print("  participant-mean analysis could not have detected.")

        print(f"\n  Saved: {C.OUTPUTS / 'SuppS4_temporal_moderation.csv'}")

    print("\n  Reminder: exploratory supplementary material only.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Temporal facial measures")
    ap.add_argument("--personality", default=None,
                    help="File with depression, trait and demographic columns")
    ap.add_argument("--no-models", action="store_true",
                    help="Compute the measures without running any models")
    args = ap.parse_args()
    main(args.personality, not args.no_models)
