"""
make_figures.py — Generate the manuscript figures at publication resolution.

Produces, for each interaction with p < PROBE_THRESHOLD:
  * a simple-slopes plot with 95% confidence bands
  * a Johnson-Neyman plot with the bootstrap confidence band for the boundary

The bootstrap band on the Johnson-Neyman figure is the point of the exercise:
the boundary is a sample estimate, and drawing it as a single line implies a
precision the data do not support.

USAGE (Windows cmd)
-------------------
    python src\\make_figures.py --features data\\synthetic_FVPD.csv
    python src\\make_figures.py --features data.csv --quick   (no bootstrap band)

OUTPUTS
-------
    outputs/figures/fig_simple_slopes_<TRAIT>_<DV>.png
    outputs/figures/fig_johnson_neyman_<TRAIT>_<DV>.png
    (and .pdf versions)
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

DPI = 300
plt.rcParams.update({
    "font.size": 10,
    "axes.labelsize": 11,
    "axes.titlesize": 12,
    "legend.fontsize": 8.5,
    "figure.facecolor": "white",
    "axes.spines.top": False,
    "axes.spines.right": False,
})

COLOURS = {"low": "#1b4965", "mean": "#5fa8d3", "high": "#e07a5f"}


def stars(p: float) -> str:
    return "***" if p < .001 else "**" if p < .01 else "*" if p < .05 else "n.s."


def save(fig, stem: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(C.FIGURES / f"{stem}.{ext}", dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    print(f"  {stem}.png / .pdf")


def plot_simple_slopes(df, dv, trait, stem):
    _, model = fvpd.fit_steps(df, dv, trait)
    dep = df["depression"].astype(float)
    obs = df[trait].astype(float)
    mean_t, sd_t = obs.mean(), obs.std(ddof=1)

    grid = np.linspace(dep.min(), dep.max(), 200)
    grid_c = grid - dep.mean()
    tcrit = stats.t.ppf(0.975, model.df_resid)

    fig, ax = plt.subplots(figsize=(7.0, 5.0))
    ax.scatter(dep, df[dv], s=20, alpha=0.22, color="grey",
               edgecolors="none", zorder=1, label="_nolegend_")

    baseline = (model.params["const"]
                + model.params["sex_male"] * df["sex_male"].mean()
                + model.params["age"] * df["age"].mean())

    for key, label, w, ls in (("low", "Low (-1 SD)", -sd_t, "-"),
                              ("mean", "Mean", 0.0, "--"),
                              ("high", "High (+1 SD)", sd_t, ":")):
        b, se, t, p, _, _ = fvpd.conditional_effect(model, w)
        line = baseline + model.params["trait"] * w + b * grid_c
        band = tcrit * se * np.abs(grid_c)
        ax.plot(grid, line, ls, color=COLOURS[key], linewidth=2.4, zorder=3,
                label=f"{label} {C.TRAIT_LABELS[trait]} = {mean_t + w:.1f}:  "
                      f"b = {b:.5f} {stars(p)}")
        ax.fill_between(grid, line - band, line + band,
                        color=COLOURS[key], alpha=0.16, zorder=2)

    ax.set_xlabel("Depression score (PHQ-9)")
    ax.set_ylabel(f"{dv} — {C.DV_LABELS[dv]}")
    ax.set_title(f"Simple slopes of depression on {dv}\nat three levels of "
                 f"{C.TRAIT_LABELS[trait]}")
    ax.legend(frameon=False, loc="best")
    ax.grid(alpha=0.15, linewidth=0.6)
    save(fig, stem)


def plot_johnson_neyman(df, dv, trait, stem, n_boot):
    _, model = fvpd.fit_steps(df, dv, trait)
    obs = df[trait].astype(float)
    mean_t = obs.mean()
    tcrit = stats.t.ppf(0.975, model.df_resid)

    grid = np.linspace(obs.min() - 0.5, obs.max() + 0.5, 400)
    effects, lows, highs = [], [], []
    for value in grid:
        b, se, _, _, lo, hi = fvpd.conditional_effect(model, value - mean_t)
        effects.append(b)
        lows.append(lo)
        highs.append(hi)

    roots = fvpd.jn_roots(model, mean_t)
    in_range = [r for r in roots if obs.min() <= r <= obs.max()]

    # Reuse the bootstrap already computed by run_analysis.py if it is on
    # disk; recomputing it here would double the cost for an identical result.
    boot = np.array([])
    cached = C.OUTPUTS / "Johnson_Neyman.csv"
    if in_range and cached.exists():
        try:
            jn = pd.read_csv(cached)
            row = jn[(jn["DV"] == dv) & (jn["Trait"] == C.TRAIT_LABELS[trait])
                     & (jn["within_observed_range"] == True)]  # noqa: E712
            if len(row) and pd.notna(row.iloc[0].get("boot_CI_lower")):
                boot = np.array([float(row.iloc[0]["boot_CI_lower"]),
                                 float(row.iloc[0]["boot_CI_upper"])])
                print("    (reusing bootstrap from outputs/Johnson_Neyman.csv)")
        except Exception:
            pass

    if in_range and n_boot and len(boot) != 2:
        jn = fvpd.johnson_neyman(df, dv, trait, n_boot=n_boot)
        row = jn[jn["within_observed_range"] == True]  # noqa: E712
        if len(row) and pd.notna(row.iloc[0].get("boot_CI_lower")):
            boot = np.array([row.iloc[0]["boot_CI_lower"],
                             row.iloc[0]["boot_CI_upper"]])

    fig, ax = plt.subplots(figsize=(7.0, 5.0))

    if len(boot) == 2:
        ax.axvspan(boot[0], boot[1], color="#f4a261", alpha=0.22, zorder=0,
                   label=f"Bootstrap 95% CI for boundary [{boot[0]:.2f}, {boot[1]:.2f}]")

    ax.fill_between(grid, lows, highs, color="#5fa8d3", alpha=0.25, zorder=1,
                    label="95% CI for conditional effect")
    ax.plot(grid, effects, color="#1b4965", linewidth=2.4, zorder=3,
            label="Conditional effect of depression")
    ax.axhline(0, color="#c1121f", linestyle="--", linewidth=1.2, zorder=2)

    for root in in_range:
        ax.axvline(root, color="#e76f51", linestyle="-.", linewidth=1.8, zorder=4,
                   label=f"J-N boundary = {root:.2f}")

    rug = obs + np.random.default_rng(0).normal(0, 0.04, len(obs))
    ax.plot(rug, np.full(len(obs), min(lows) - 0.0004), "|",
            color="grey", alpha=0.45, markersize=6, zorder=1)

    ax.set_xlabel(f"{C.TRAIT_LABELS[trait]} score")
    ax.set_ylabel(f"Conditional effect of depression on {dv}")
    title = f"Johnson-Neyman plot: {C.TRAIT_LABELS[trait]} x depression on {dv}"
    if len(boot) == 2:
        title += "\n(shaded band shows how imprecisely the boundary is located)"
    ax.set_title(title)
    ax.legend(frameon=False, loc="best")
    ax.grid(alpha=0.15, linewidth=0.6)
    save(fig, stem)


def main(features: str, personality: str | None, quick: bool) -> None:
    n_boot = 0 if quick else C.N_BOOTSTRAP
    df = fvpd.load_dataset(features, personality)
    print(f"N = {len(df)}")

    results = fvpd.moderation_table(df)
    notable = results[results["p_uncorrected"] < C.PROBE_THRESHOLD]
    if notable.empty:
        print(f"No interaction reached p < {C.PROBE_THRESHOLD}; no figures produced.")
        return

    print(f"\nGenerating figures for {len(notable)} interaction(s) at {DPI} dpi")
    if n_boot:
        print(f"Bootstrapping {n_boot:,} resamples per Johnson-Neyman plot "
              "(use --quick to skip)")

    for _, row in notable.iterrows():
        dv, trait = row["DV"], row["Trait"]
        print(f"\n{C.TRAIT_LABELS[trait]} x depression on {dv}:")
        plot_simple_slopes(df, dv, trait, f"fig_simple_slopes_{trait}_{dv}")
        plot_johnson_neyman(df, dv, trait, f"fig_johnson_neyman_{trait}_{dv}", n_boot)

    print(f"\nSaved to {C.FIGURES}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate manuscript figures")
    ap.add_argument("--features", required=True)
    ap.add_argument("--personality", default=None)
    ap.add_argument("--quick", action="store_true",
                    help="Skip the bootstrap confidence band")
    args = ap.parse_args()
    main(args.features, args.personality, args.quick)
