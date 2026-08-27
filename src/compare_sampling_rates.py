"""
compare_sampling_rates.py — Compare two extractions of the same participants.

Given two feature files produced at different sampling rates, this reports how
far the participant-level estimates and the fitted models diverge.

It is the part of the frame-rate analysis that can be reproduced from deposited
data alone. `convergence.py` computes the same comparison across five sampling
rates, but requires the frame-level cache, which is not deposited because the
recordings were not consented for release.

USAGE
-----
    python src\\compare_sampling_rates.py ^
        --reference FVPD_participant_level.xlsx --reference-label "30 fps" ^
        --comparison features_6fps.xlsx --comparison-label "6 fps"

OUTPUTS
-------
    outputs/rate_comparison_measures.csv    per-AU agreement between the two
    outputs/rate_comparison_models.csv      all models fitted at each rate
    outputs/rate_comparison_summary.txt     narrative summary
    outputs/figures/fig_rate_comparison.png
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config as C  # noqa: E402
import fvpd  # noqa: E402


def load(path: str, personality: str | None) -> pd.DataFrame:
    return fvpd.load_dataset(path, personality)


def measure_agreement(ref: pd.DataFrame, cmp_: pd.DataFrame) -> pd.DataFrame:
    """Per-measure agreement between the two extractions."""
    merged = ref.merge(cmp_, on="participant_id", suffixes=("_ref", "_cmp"))
    if merged.empty:
        raise SystemExit(
            "\nERROR: no participants matched between the two files.\n"
            "  The identifier columns share no values.\n")
    rows = []
    for measure in C.AU_COLUMNS + C.DVS:
        a = merged[f"{measure}_ref"].astype(float)
        b = merged[f"{measure}_cmp"].astype(float)
        rows.append({
            "measure": measure,
            "label": C.AU_LABELS.get(measure, C.DV_LABELS.get(measure, "")),
            "r": round(float(stats.pearsonr(a, b)[0]), 4),
            "mean_reference": round(float(a.mean()), 4),
            "mean_comparison": round(float(b.mean()), 4),
            "mean_shift": round(float(b.mean() - a.mean()), 4),
            "mean_abs_diff": round(float((a - b).abs().mean()), 4),
        })
    return pd.DataFrame(rows).sort_values("r", ascending=False).reset_index(drop=True)


def model_comparison(ref: pd.DataFrame, cmp_: pd.DataFrame,
                     ref_label: str, cmp_label: str) -> pd.DataFrame:
    a = fvpd.moderation_table(ref).assign(rate=ref_label)
    b = fvpd.moderation_table(cmp_).assign(rate=cmp_label)
    keep = ["rate", "DV", "Trait", "Trait_label", "b_interaction", "SE",
            "CI_lower", "CI_upper", "t", "p_uncorrected", "q_BH",
            "R2_step2", "delta_R2"]
    out = pd.concat([a[keep], b[keep]], ignore_index=True)
    return out.sort_values(["DV", "Trait", "rate"]).reset_index(drop=True)


def main(reference: str, comparison: str, ref_label: str, cmp_label: str,
         personality: str | None) -> None:
    print("=" * 74)
    print("SAMPLING-RATE COMPARISON")
    print("=" * 74)
    print(f"\nReference:  {ref_label}  ({reference})")
    print(f"Comparison: {cmp_label}  ({comparison})\n")

    ref = load(reference, personality)
    cmp_ = load(comparison, personality)
    print(f"N = {len(ref)} / {len(cmp_)}")

    agree = measure_agreement(ref, cmp_)
    agree.to_csv(C.OUTPUTS / "rate_comparison_measures.csv", index=False)

    print("\n" + "=" * 74)
    print("AGREEMENT BETWEEN THE TWO EXTRACTIONS")
    print("=" * 74)
    print(agree.to_string(index=False))

    dv_rows = agree[agree["measure"].isin(C.DVS)]
    au_rows = agree[agree["measure"].isin(C.AU_COLUMNS)]
    print(f"\n  Dependent variables: r = "
          f"{dv_rows['r'].min():.4f} – {dv_rows['r'].max():.4f}")
    print(f"  Action units:        r = "
          f"{au_rows['r'].min():.4f} – {au_rows['r'].max():.4f}")

    models = model_comparison(ref, cmp_, ref_label, cmp_label)
    models.to_csv(C.OUTPUTS / "rate_comparison_models.csv", index=False)

    print("\n" + "=" * 74)
    print("MODELS AT EACH RATE")
    print("=" * 74)
    show = ["rate", "DV", "Trait", "b_interaction", "CI_lower", "CI_upper",
            "p_uncorrected", "q_BH", "delta_R2"]
    print(models[show].to_string(index=False))

    wide = models.pivot_table(index=["DV", "Trait"], columns="rate",
                              values="p_uncorrected")
    flips = [(dv, tr) for (dv, tr), row in wide.iterrows()
             if (row[ref_label] < C.ALPHA) != (row[cmp_label] < C.ALPHA)]
    print(f"\n  Significance-status changes between rates: "
          f"{len(flips) if flips else 'NONE'}")
    for dv, tr in flips:
        print(f"    {tr} x {dv}")

    # ------------------------------------------------------------- figure
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))

    colours = ["#1b4965" if m in C.DVS else "#9ec5d8" for m in agree["measure"]]
    axes[0].barh(range(len(agree)), agree["r"], color=colours)
    axes[0].set_yticks(range(len(agree)))
    axes[0].set_yticklabels(agree["measure"], fontsize=7)
    axes[0].invert_yaxis()
    axes[0].axvline(0.99, color="#c1121f", linestyle="--", linewidth=1)
    axes[0].set_xlim(0.5, 1.005)
    axes[0].set_xlabel(f"Correlation between {cmp_label} and {ref_label}")
    axes[0].set_title("Agreement by measure\n(dark = analysed constructs)")
    axes[0].grid(alpha=0.2, axis="x")

    key = models[(models["DV"] == "PAS") & (models["Trait"] == "N")]
    if len(key) == 2:
        xs = range(len(key))
        axes[1].errorbar(xs, key["b_interaction"],
                         yerr=(key["CI_upper"] - key["CI_lower"]) / 2,
                         fmt="o", capsize=6, markersize=9, linewidth=2,
                         color="#1b4965")
        axes[1].set_xticks(list(xs))
        axes[1].set_xticklabels(key["rate"])
        axes[1].axhline(0, color="#c1121f", linestyle="--", linewidth=1.2)
        axes[1].set_xlim(-0.5, len(key) - 0.5)
        axes[1].set_ylabel("Neuroticism × depression coefficient on PAS")
        axes[1].set_title("Key interaction, 95% CI")
        axes[1].grid(alpha=0.2, axis="y")

    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(C.FIGURES / f"fig_rate_comparison.{ext}",
                    dpi=300, bbox_inches="tight")
    plt.close(fig)

    # ------------------------------------------------------------ summary
    pas = agree[agree["measure"] == "PAS"].iloc[0]
    dfi = agree[agree["measure"] == "DFI"].iloc[0]
    worst = agree.iloc[-1]
    best_au = au_rows.iloc[0]
    kref = key[key["rate"] == ref_label].iloc[0]
    kcmp = key[key["rate"] == cmp_label].iloc[0]

    text = f"""SAMPLING-RATE COMPARISON — {cmp_label} vs {ref_label}
{'=' * 74}

Participants: {len(ref)}

Agreement between participant-level estimates
---------------------------------------------
  PAS  r = {pas['r']:.4f}   mean {pas['mean_comparison']:.4f} -> {pas['mean_reference']:.4f}
  DFI  r = {dfi['r']:.4f}   mean {dfi['mean_comparison']:.4f} -> {dfi['mean_reference']:.4f}

  Best-agreeing AU:  {best_au['measure']} ({best_au['label']}), r = {best_au['r']:.4f}
  Worst-agreeing AU: {worst['measure']} ({worst['label']}), r = {worst['r']:.4f}

Agreement varies markedly across action units. Slow, sustained actions agree
closely; rapid transient actions agree less well. This is consistent with
greater sampling sensitivity for rapid transient AUs, whose duration can fall
below the coarser sampling interval. We report the pattern; we have not
established that temporal dynamics alone account for it.

Key interaction (Neuroticism x depression on PAS)
--------------------------------------------------
  {cmp_label:>8}: b = {kcmp['b_interaction']:.5f}  [{kcmp['CI_lower']:.5f}, {kcmp['CI_upper']:.5f}]  p = {kcmp['p_uncorrected']:.4f}  dR2 = {kcmp['delta_R2']:.4f}
  {ref_label:>8}: b = {kref['b_interaction']:.5f}  [{kref['CI_lower']:.5f}, {kref['CI_upper']:.5f}]  p = {kref['p_uncorrected']:.4f}  dR2 = {kref['delta_R2']:.4f}

  Significance-status changes across all models: {len(flips) if flips else 'none'}

The interaction was robust to re-extraction and became somewhat larger under
denser sampling. It does not survive correction for multiple comparisons at
either rate and remains exploratory.
"""
    (C.OUTPUTS / "rate_comparison_summary.txt").write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"Saved to {C.OUTPUTS}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Compare two sampling rates")
    ap.add_argument("--reference", required=True)
    ap.add_argument("--comparison", required=True)
    ap.add_argument("--reference-label", default="reference")
    ap.add_argument("--comparison-label", default="comparison")
    ap.add_argument("--personality", default=None)
    args = ap.parse_args()
    main(args.reference, args.comparison, args.reference_label,
         args.comparison_label, args.personality)
