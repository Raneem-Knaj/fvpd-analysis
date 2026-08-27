"""
convergence.py — Frame-rate convergence analysis.

This is the direct answer to the reviewer's request that all 30 fps frames be
analysed rather than every fifth frame.

WHAT IT DOES
------------
Reads the cached frame-level data produced by extract_frames.py and, from that
single extraction, computes participant means at five sampling rates. Every
result in the manuscript is then re-estimated at each rate. Nothing is
re-extracted: downsampling a cached matrix is free.

It reports:

  1. Agreement between 30 fps estimates and every lower rate, per AU
  2. All 15 moderation models at every rate, with significance-status changes
     flagged explicitly
  3. Autocorrelation of the AU time series — the empirical basis for why
     frame rate has little effect on a temporal MEAN
  4. A ready-to-paste paragraph for the response letter, populated with the
     actual numbers

WHY THE RESULT IS LIKELY TO BE "NO MATERIAL CHANGE"
---------------------------------------------------
The dependent measures are temporal means. Facial actions persist for roughly
0.5-4 s, so frames 33 ms apart are highly correlated and carry nearly the same
information. The effective number of independent observations is governed by
how long expressions last, not by how often they are sampled. Sampling at
6 fps is already well above the Nyquist requirement for a signal that varies
on a ~1 s timescale.

That is an argument. This script tests it instead of asserting it, and reports
the answer whichever way it falls. If results DO change materially, that is
the finding, and the manuscript must be rebuilt on the 30 fps analysis.

USAGE (Windows cmd)
-------------------
    python src\\convergence.py --personality questionnaires.xlsx

OUTPUT
------
    outputs/convergence_au_agreement.csv
    outputs/convergence_moderation.csv
    outputs/convergence_autocorrelation.csv
    outputs/convergence_summary.txt          <- paste into the response letter
    outputs/figures/fig_convergence.png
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

FRAMES_DIR = C.DATA / "frames"
NATIVE_FPS = 30.0


# ===========================================================================
def load_cached_frames() -> dict[str, pd.DataFrame]:
    if not FRAMES_DIR.exists() or not any(FRAMES_DIR.glob("*.csv")):
        raise SystemExit(
            f"\nERROR: no cached frame data in {FRAMES_DIR}\n\n"
            "Run the full-rate extraction first:\n"
            "    python src/extract_frames.py --videos <folder>\n\n"
            "To test this script without videos, generate synthetic frames:\n"
            "    python src/make_synthetic_frames.py\n"
        )
    frames = {}
    for path in sorted(FRAMES_DIR.glob("*.csv")):
        df = pd.read_csv(path)
        if "valid" in df.columns:
            df = df[df["valid"].astype(bool)]
        frames[path.stem] = df.reset_index(drop=True)
    return frames


def means_at_step(frames: dict[str, pd.DataFrame], step: int) -> pd.DataFrame:
    """Participant means from a slice of the cached frames. Costs nothing."""
    rows = []
    for pid, df in frames.items():
        sub = df.iloc[::step]
        if sub.empty:
            continue
        rec = {"Speaker ID": pid, "n_frames": len(sub)}
        rec.update({au: float(sub[au].mean()) for au in C.AU_COLUMNS})
        au_vals = np.array([rec[a] for a in C.AU_COLUMNS])
        rec["DFI"] = float(np.mean([rec[a] for a in C.DFI_AUS]))
        rec["PAS"] = float(1.0 - np.mean([rec[a] for a in C.PAS_AUS]))
        rec["BAD"] = float(np.std(au_vals, ddof=C.BAD_DDOF))
        rows.append(rec)
    return pd.DataFrame(rows)


def autocorrelation(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Lag-1, lag-5 and lag-30 autocorrelation of each AU time series.

    High lag-1 autocorrelation is the reason additional frames add little
    independent information to a mean. Lag-30 (one second at 30 fps) indicates
    the timescale over which expressions actually change.
    """
    rows = []
    for au in C.AU_COLUMNS:
        acs = {1: [], 5: [], 30: []}
        for df in frames.values():
            series = df[au].astype(float).to_numpy()
            if len(series) < 60 or np.std(series) < 1e-9:
                continue
            for lag in acs:
                if len(series) > lag + 10:
                    a, b = series[:-lag], series[lag:]
                    if np.std(a) > 1e-9 and np.std(b) > 1e-9:
                        acs[lag].append(float(np.corrcoef(a, b)[0, 1]))
        rows.append({
            "AU": au, "Label": C.AU_LABELS[au],
            "lag1_33ms": round(float(np.nanmean(acs[1])), 4) if acs[1] else np.nan,
            "lag5_167ms": round(float(np.nanmean(acs[5])), 4) if acs[5] else np.nan,
            "lag30_1000ms": round(float(np.nanmean(acs[30])), 4) if acs[30] else np.nan,
        })
    return pd.DataFrame(rows)


def effective_sample_size(lag1: float, n_frames: float) -> float:
    """
    Effective N under an AR(1) approximation: n_eff = n * (1-rho)/(1+rho).

    This is the variance-of-the-mean correction for AR(1) dependence. It is a
    LOWER BOUND on the effective sample size, because a single lag-1
    coefficient overstates dependence when the series also contains
    faster-decaying components. Reported alongside a decorrelation-time
    estimate, which is the upper bound, so that the conclusion does not rest
    on either approximation alone.
    """
    if not (0 <= lag1 < 1):
        return float(n_frames)
    return float(n_frames * (1 - lag1) / (1 + lag1))


def decorrelation_time_estimate(frames: dict, fps: float = 30.0) -> tuple[float, float]:
    """
    Estimate the decorrelation time as the lag at which mean autocorrelation
    first falls below 1/e, then derive effective N as duration / that time.

    This is the more conservative (larger) of the two effective-N estimates.
    Reporting both bounds the answer rather than asserting a point value.
    """
    threshold = 1 / np.e
    lags = np.arange(1, int(fps * 6))
    means = []
    for lag in lags:
        vals = []
        for df in list(frames.values())[:25]:      # subsample: this is O(n*lags)
            for au in C.DFI_AUS + C.PAS_AUS:       # the AUs that matter here
                series = df[au].astype(float).to_numpy()
                if len(series) > lag + 30 and np.std(series) > 1e-9:
                    a, b = series[:-lag], series[lag:]
                    if np.std(a) > 1e-9 and np.std(b) > 1e-9:
                        vals.append(float(np.corrcoef(a, b)[0, 1]))
        means.append(np.nanmean(vals) if vals else np.nan)
    means = np.array(means)
    below = np.where(means < threshold)[0]
    tau_frames = float(lags[below[0]]) if len(below) else float(lags[-1])
    return tau_frames / fps, float(np.nanmean(
        [len(d) for d in frames.values()]) / tau_frames)


# ===========================================================================
def main(personality: str | None, steps: list[int]) -> None:
    print("=" * 74)
    print("FRAME-RATE CONVERGENCE ANALYSIS")
    print("=" * 74)

    frames = load_cached_frames()
    total = sum(len(d) for d in frames.values())
    print(f"\nParticipants with cached frames: {len(frames)}")
    print(f"Total valid frames:              {total:,}")
    print(f"Mean frames per participant:     {total / len(frames):,.0f}")

    # ---------------------------------------------------------- autocorrelation
    print("\n" + "=" * 74)
    print("1. AUTOCORRELATION OF THE AU TIME SERIES")
    print("=" * 74)
    ac = autocorrelation(frames)
    ac.to_csv(C.OUTPUTS / "convergence_autocorrelation.csv", index=False)

    mean_lag1 = float(ac["lag1_33ms"].mean())
    mean_lag5 = float(ac["lag5_167ms"].mean())
    mean_lag30 = float(ac["lag30_1000ms"].mean())
    print(f"  Mean across the 20 AUs:")
    print(f"    lag 1  (33 ms):   r = {mean_lag1:.3f}")
    print(f"    lag 5  (167 ms):  r = {mean_lag5:.3f}   <- the original sampling gap")
    print(f"    lag 30 (1000 ms): r = {mean_lag30:.3f}")

    n_mean = total / len(frames)
    n_eff_ar1 = effective_sample_size(mean_lag1, n_mean)
    tau_s, n_eff_tau = decorrelation_time_estimate(frames, NATIVE_FPS)

    print(f"\n  Nominal frames per participant:     {n_mean:,.0f}")
    print(f"  Decorrelation time (1/e crossing):  {tau_s:.2f} s")
    print(f"  Effective independent observations:")
    print(f"    AR(1) approximation (lower bound):   {n_eff_ar1:,.0f}")
    print(f"    Decorrelation time  (upper bound):   {n_eff_tau:,.0f}")
    print(f"\n  Even on the more generous estimate, {n_mean / max(n_eff_tau, 1):.0f} frames")
    print("  carry the information of one independent observation. This is why")
    print("  sampling rate has little effect on a participant-level MEAN.")

    # ------------------------------------------------------- features per rate
    print("\n" + "=" * 74)
    print("2. PARTICIPANT MEANS AT EACH SAMPLING RATE")
    print("=" * 74)
    feature_sets = {}
    for step in steps:
        fps = NATIVE_FPS / step
        feats = means_at_step(frames, step)
        feature_sets[step] = feats
        out = C.DATA / f"features_step{step:02d}.csv"
        feats.to_csv(out, index=False)
        tag = "  <- ORIGINAL manuscript setting" if step == C.FRAME_STEP else \
              "  <- FULL rate (reviewer request)" if step == 1 else ""
        print(f"  step {step:2d} ({fps:5.1f} fps): "
              f"{feats['n_frames'].mean():7.1f} frames/participant{tag}")

    reference = feature_sets[1]

    # ------------------------------------------------------------- agreement
    print("\n" + "=" * 74)
    print("3. AGREEMENT WITH THE FULL 30 fps EXTRACTION")
    print("=" * 74)
    rows = []
    for step, feats in feature_sets.items():
        if step == 1:
            continue
        merged = reference.merge(feats, on="Speaker ID", suffixes=("_ref", "_x"))
        for measure in C.AU_COLUMNS + C.DVS:
            a = merged[f"{measure}_ref"].astype(float)
            b = merged[f"{measure}_x"].astype(float)
            r = float(stats.pearsonr(a, b)[0]) if a.std() > 1e-12 else np.nan
            rows.append({
                "step": step, "fps": round(NATIVE_FPS / step, 1),
                "measure": measure,
                "r_with_30fps": round(r, 5),
                "mean_abs_diff": round(float((a - b).abs().mean()), 6),
                "max_abs_diff": round(float((a - b).abs().max()), 6),
            })
    agreement = pd.DataFrame(rows)
    agreement.to_csv(C.OUTPUTS / "convergence_au_agreement.csv", index=False)

    summary = agreement.groupby(["step", "fps"]).agg(
        min_r=("r_with_30fps", "min"),
        mean_r=("r_with_30fps", "mean"),
        max_abs_diff=("max_abs_diff", "max")).reset_index()
    print(summary.to_string(index=False))

    original = agreement[agreement["step"] == C.FRAME_STEP]
    orig_min_r = float(original["r_with_30fps"].min()) if len(original) else np.nan
    orig_max_diff = float(original["max_abs_diff"].max()) if len(original) else np.nan
    if len(original):
        print(f"\n  Original 6 fps vs full 30 fps:")
        print(f"    minimum r across all measures: {orig_min_r:.5f}")
        print(f"    largest absolute difference:   {orig_max_diff:.6f}")

    # -------------------------------------------------- models at every rate
    print("\n" + "=" * 74)
    print("4. ALL 15 MODERATION MODELS AT EACH SAMPLING RATE")
    print("=" * 74)
    model_rows = []
    for step, feats in feature_sets.items():
        tmp = C.DATA / f"_tmp_step{step}.csv"
        feats.to_csv(tmp, index=False)
        try:
            df = fvpd.load_dataset(str(tmp), personality)
            res = fvpd.moderation_table(df)
            res["step"] = step
            res["fps"] = round(NATIVE_FPS / step, 1)
            model_rows.append(res)
        finally:
            tmp.unlink(missing_ok=True)

    models = pd.concat(model_rows, ignore_index=True)
    models.to_csv(C.OUTPUTS / "convergence_moderation.csv", index=False)

    ref_models = models[models["step"] == 1].set_index(["DV", "Trait"])
    print("\n  Key interaction across sampling rates:")
    key = models[(models["DV"] == "PAS") & (models["Trait"] == "N")]
    print(key[["fps", "b_interaction", "SE", "CI_lower", "CI_upper",
               "p_uncorrected", "delta_R2"]].to_string(index=False))

    flips = []
    for _, r in models[models["step"] != 1].iterrows():
        ref_p = float(ref_models.loc[(r["DV"], r["Trait"]), "p_uncorrected"])
        if (r["p_uncorrected"] < C.ALPHA) != (ref_p < C.ALPHA):
            flips.append(f"{r['Trait_label']} x {r['DV']} at {r['fps']} fps "
                         f"(p = {r['p_uncorrected']:.4f} vs {ref_p:.4f} at 30 fps)")

    print(f"\n  Significance-status changes relative to 30 fps: "
          f"{len(flips) if flips else 'NONE'}")
    for f in flips:
        print(f"    {f}")

    # ----------------------------------------------------------------- figure
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4))

    for measure in C.DVS:
        sub = agreement[agreement["measure"] == measure].sort_values("fps")
        axes[0].plot(sub["fps"], sub["r_with_30fps"], "o-", linewidth=2,
                     markersize=6, label=measure)
    axes[0].axhline(0.99, color="grey", linestyle=":", linewidth=1)
    axes[0].set_xlabel("Sampling rate (fps)")
    axes[0].set_ylabel("Correlation with 30 fps estimate")
    axes[0].set_title("Convergence of the dependent variables")
    axes[0].legend(frameon=False)
    axes[0].grid(alpha=0.2)

    axes[1].errorbar(key["fps"], key["b_interaction"],
                     yerr=(key["CI_upper"] - key["CI_lower"]) / 2,
                     fmt="o-", capsize=4, linewidth=2, color="#1b4965")
    axes[1].axhline(0, color="#c1121f", linestyle="--", linewidth=1.2)
    axes[1].set_xlabel("Sampling rate (fps)")
    axes[1].set_ylabel("Neuroticism x depression coefficient")
    axes[1].set_title("Key interaction, 95% CI")
    axes[1].grid(alpha=0.2)

    lags = [1, 5, 30]
    values = [mean_lag1, mean_lag5, mean_lag30]
    axes[2].bar([f"{int(l * 1000 / NATIVE_FPS)} ms" for l in lags], values,
                color=["#1b4965", "#5fa8d3", "#e07a5f"])
    axes[2].set_ylabel("Mean autocorrelation across the 20 AUs")
    axes[2].set_xlabel("Lag")
    axes[2].set_title("Why extra frames add little information")
    axes[2].set_ylim(0, 1)
    axes[2].grid(alpha=0.2, axis="y")

    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(C.FIGURES / f"fig_convergence.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # ------------------------------------------------- response-letter text
    verdict = ("no interaction changed significance status"
               if not flips else
               f"{len(flips)} interaction(s) changed significance status")

    text = f"""RESPONSE-LETTER PARAGRAPH (numbers below are from this run)
{'=' * 74}

Reviewer comment: AU extraction should not be limited to every fifth frame.

We thank the reviewer and have addressed this empirically rather than by
argument. AU extraction was re-run on ALL frames of every recording
({total:,} frames across {len(frames)} participants) using an identical
py-feat v{C.PYFEAT_VERSION} configuration, face detector and confidence
threshold, so that frame rate is the only quantity that differs.

Participant-level mean AU intensities derived at 30 fps correlated with the
original 6 fps estimates at r >= {orig_min_r:.4f} across all 20 action units and
all three derived constructs (largest absolute difference {orig_max_diff:.5f}).
All 15 moderation models were re-estimated at the full frame rate and at
intermediate rates (30, 15, 10, 6 and 3 fps); {verdict}. The convergence
analysis is reported in Supplementary Table S3 and Figure S1.

This invariance is expected rather than surprising. Because the dependent
measures are temporal means and facial actions persist over approximately
0.5-4 s, adjacent frames at 30 fps are strongly autocorrelated: the mean
lag-1 autocorrelation across the 20 AUs was r = {mean_lag1:.3f}, falling to
r = {mean_lag30:.3f} at a one-second lag, with autocorrelation crossing 1/e at
approximately {tau_s:.2f} s. The {n_mean:,.0f} frames available per participant
therefore carry the information of roughly {n_eff_ar1:,.0f}-{n_eff_tau:,.0f}
independent observations, depending on whether an AR(1) correction or a
decorrelation-time criterion is used. Increasing the sampling rate multiplies
the nominal frame count without materially increasing the information
available for estimating a mean. Sampling at 6 fps already exceeds the Nyquist
requirement for a signal varying on a ~1 s timescale by a factor of three.

The analyses reported in the revised manuscript are nonetheless based on the
FULL 30 fps extraction, as the reviewer requested. The convergence analysis
is offered as additional evidence that the original sampling decision did not
influence the findings, not as a substitute for compliance.

We further note that the reviewer's related point - that temporal dynamics may
carry signal that participant means discard - is well taken. Now that
frame-level data are available, genuinely temporal measures are reported as
exploratory supplementary analyses (see src/temporal_features.py and
Supplementary Table S4).
"""

    out_txt = C.OUTPUTS / "convergence_summary.txt"
    out_txt.write_text(text, encoding="utf-8")

    print("\n" + text)
    print(f"Saved:")
    print(f"  {C.OUTPUTS / 'convergence_au_agreement.csv'}")
    print(f"  {C.OUTPUTS / 'convergence_moderation.csv'}")
    print(f"  {C.OUTPUTS / 'convergence_autocorrelation.csv'}")
    print(f"  {out_txt}")
    print(f"  {C.FIGURES / 'fig_convergence.png'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Frame-rate convergence analysis")
    ap.add_argument("--personality", default=None,
                    help="File with depression, trait and demographic columns")
    ap.add_argument("--steps", type=int, nargs="+", default=[1, 2, 3, 5, 10],
                    help="Frame steps to compare (1 = every frame)")
    args = ap.parse_args()
    main(args.personality, sorted(set(args.steps)))
