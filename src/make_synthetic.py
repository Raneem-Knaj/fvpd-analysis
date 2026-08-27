"""
make_synthetic.py — Generate a runnable synthetic dataset.

WHY
---
The real participant-level data are restricted. Without a runnable input file,
"open code" is a gesture rather than a capability: nobody can execute the
pipeline. This produces a file with the same schema, variable ranges and
approximate marginal distributions, generated from published aggregate
statistics under a fixed seed.

IT IS:     a schema-compatible file that exercises every code path.
IT IS NOT: a substitute for the real data. The estimates it produces will NOT
           match the published results and must never be cited as though they
           did.

USAGE
-----
    python src/make_synthetic.py
    python src/make_synthetic.py --n 200 --seed 99
    python src/make_synthetic.py --from-real data.xlsx   (marginals only)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config as C  # noqa: E402
import fvpd  # noqa: E402

# Marginal parameters from the published Table 1. These are aggregate,
# non-disclosive summary statistics, not participant data.
DEFAULT_N = 103
PARAMS = {
    "depression": {"mean": 12.06, "sd": 6.85, "min": 0, "max": 27},
    "age":        {"mean": 21.71, "sd": 1.87, "min": 18, "max": 25},
    "O": {"mean": 10.66, "sd": 2.11, "min": 3, "max": 15},
    "C": {"mean": 11.34, "sd": 2.31, "min": 3, "max": 15},
    "E": {"mean": 10.21, "sd": 2.28, "min": 3, "max": 15},
    "A": {"mean": 11.25, "sd": 2.49, "min": 3, "max": 15},
    "N": {"mean": 9.62, "sd": 2.34, "min": 3, "max": 15},
}
AU_MEAN, AU_SD = 0.42, 0.13
PROPORTION_FEMALE = 64 / 103


def bounded_int(rng, spec: dict, n: int) -> np.ndarray:
    draw = rng.normal(spec["mean"], spec["sd"], n)
    return np.clip(np.round(draw), spec["min"], spec["max"]).astype(int)


def main(n: int, seed: int, from_real: str | None, out_path: str) -> None:
    rng = np.random.default_rng(seed)
    params = {k: dict(v) for k, v in PARAMS.items()}
    au_mean, au_sd = AU_MEAN, AU_SD

    if from_real:
        real = fvpd.read_table(from_real)
        print(f"Estimating marginals from {from_real} (aggregate statistics only)")
        for key, wanted in (("depression", C.COLUMN_MAP["depression"]),
                            ("age", C.COLUMN_MAP["age"])):
            col = fvpd.find_column(real, wanted)
            if col is not None:
                v = real[col].astype(float).dropna()
                params[key] = {"mean": float(v.mean()), "sd": float(v.std(ddof=1)),
                               "min": int(v.min()), "max": int(v.max())}
        for code in C.TRAITS:
            col = fvpd.find_column(real, C.COLUMN_MAP[C.TRAIT_KEYS[code]])
            if col is not None:
                v = real[col].astype(float).dropna()
                params[code] = {"mean": float(v.mean()), "sd": float(v.std(ddof=1)),
                                "min": C.TRAIT_MIN, "max": C.TRAIT_MAX}
        au_cols = [c for c in (fvpd.find_column(real, a) for a in C.AU_COLUMNS) if c]
        if au_cols:
            vals = real[au_cols].astype(float).to_numpy()
            au_mean, au_sd = float(np.nanmean(vals)), float(np.nanstd(vals, ddof=1))

    df = pd.DataFrame({"Speaker ID": [f"SYNTH_{i:03d}" for i in range(1, n + 1)]})
    df["Age"] = bounded_int(rng, params["age"], n)
    df["Gender"] = rng.choice(["F", "M"], n, p=[PROPORTION_FEMALE, 1 - PROPORTION_FEMALE])
    df["PHQ-9"] = bounded_int(rng, params["depression"], n)
    for code in C.TRAITS:
        df[C.TRAIT_LABELS[code]] = bounded_int(rng, params[code], n)

    # A weak, arbitrary depression -> AU association so the models are not
    # degenerate. The direction and magnitude are invented and carry no
    # scientific claim whatsoever.
    z = (df["PHQ-9"] - df["PHQ-9"].mean()) / df["PHQ-9"].std(ddof=1)
    for au in C.AU_COLUMNS:
        loading = rng.normal(0, 0.25)
        values = au_mean + au_sd * (loading * z + rng.normal(0, 1, n))
        df[au] = np.clip(values, 0.0, 1.0).round(4)

    au = df[C.AU_COLUMNS].astype(float)
    df["DFI"] = au[C.DFI_AUS].mean(axis=1).round(4)
    df["PAS"] = (1 - au[C.PAS_AUS].mean(axis=1)).round(4)
    df["BAD"] = au.std(axis=1, ddof=C.BAD_DDOF).round(4)
    df["n_frames"] = rng.integers(185, 376, n)
    df["total_frames"] = df["n_frames"] * 5

    order = (["Speaker ID", "Age", "Gender", "PHQ-9"]
             + [C.TRAIT_LABELS[t] for t in C.TRAITS]
             + ["DFI", "PAS", "BAD"] + C.AU_COLUMNS
             + ["n_frames", "total_frames"])
    df = df[order]

    out = Path(out_path)
    df.to_csv(out, index=False)

    print(f"\nSynthetic dataset: N = {len(df)}, seed = {seed} -> {out}")
    for col in ("PHQ-9", "Neuroticism", "DFI", "PAS", "BAD"):
        v = df[col].astype(float)
        print(f"  {col:14s} M = {v.mean():7.3f}, SD = {v.std(ddof=1):6.3f}")

    print("\nRun the pipeline against it:")
    print(f"  python src/run_analysis.py --features {out} --quick")
    print("\nThe resulting estimates will NOT match the published results.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate a synthetic dataset")
    ap.add_argument("--n", type=int, default=DEFAULT_N)
    ap.add_argument("--seed", type=int, default=C.RANDOM_SEED)
    ap.add_argument("--from-real", default=None,
                    help="Estimate marginals from a real file (aggregate only)")
    ap.add_argument("--out", default=str(C.DATA / "synthetic_FVPD.csv"))
    args = ap.parse_args()
    main(args.n, args.seed, args.from_real, args.out)
