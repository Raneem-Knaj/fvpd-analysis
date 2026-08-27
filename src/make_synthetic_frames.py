"""
make_synthetic_frames.py — Generate realistic frame-level AU time series.

PURPOSE
-------
The convergence analysis cannot be tested without frame-level data, and
frame-level data cannot be produced without running a multi-hour extraction.
That is a bad order of operations: you would discover a bug in the analysis
after spending the compute, not before.

This script closes that gap. It generates synthetic frame-level AU time series
with realistic temporal structure, so the entire convergence pipeline can be
validated end to end in seconds. Run this, run convergence.py, confirm the
output is sensible, and only then commit to the real extraction.

WHAT MAKES IT REALISTIC
-----------------------
Facial AU signals are not white noise; that is the whole reason frame rate has
little effect on a mean. The generator reproduces the properties that matter:

  * AR(1) temporal autocorrelation, so adjacent frames are highly similar
  * expression "events" of 0.5-4 s superimposed on the baseline
  * between-participant variation in mean AU intensity
  * a depression signal and a personality-by-depression interaction, so the
    downstream models have something to find
  * occasional low-confidence frames, as face detection produces in practice

IT IS NOT real data and reproduces no published estimate.

USAGE
-----
    python src/make_synthetic_frames.py
    python src/make_synthetic_frames.py --n 20 --duration 30 --fps 30
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

FRAMES_DIR = C.DATA / "frames"

# AR(1) coefficient per frame at 30 fps. 0.97 gives a decorrelation time of
# roughly one second, matching the timescale of real facial actions.
AR1_COEF = 0.97
EVENT_RATE_PER_SECOND = 0.35
EVENT_MIN_S, EVENT_MAX_S = 0.5, 4.0
DROPOUT_RATE = 0.03


def one_participant(rng, n_frames: int, fps: float,
                    depression: float, neuroticism: float) -> pd.DataFrame:
    """Generate one participant's AU time series."""
    # Depression raises DFI-cluster AUs and lowers smile AUs. The Neuroticism
    # interaction attenuates the smile effect, mirroring the ceiling account.
    dep_z = (depression - 12.0) / 7.0
    neu_z = (neuroticism - 9.6) / 2.3
    smile_attenuation = max(0.0, 1.0 - 0.55 * max(neu_z, 0.0))

    data = {}
    for au in C.AU_COLUMNS:
        if au in C.DFI_AUS:
            level = 0.42 + 0.075 * dep_z
        elif au in C.PAS_AUS:
            level = 0.42 - 0.070 * dep_z * smile_attenuation
        else:
            level = 0.40 + rng.normal(0, 0.02)
        level += rng.normal(0, 0.05)          # between-participant variation

        # AR(1) baseline
        innovation_sd = 0.06 * np.sqrt(1 - AR1_COEF ** 2)
        series = np.empty(n_frames)
        series[0] = level
        noise = rng.normal(0, innovation_sd, n_frames)
        for t in range(1, n_frames):
            series[t] = level + AR1_COEF * (series[t - 1] - level) + noise[t]

        # Superimposed expression events of realistic duration
        n_events = rng.poisson(EVENT_RATE_PER_SECOND * n_frames / fps)
        for _ in range(n_events):
            dur = int(rng.uniform(EVENT_MIN_S, EVENT_MAX_S) * fps)
            if dur < 3 or dur >= n_frames:
                continue
            start = rng.integers(0, n_frames - dur)
            amplitude = rng.normal(0, 0.12)
            # Smooth rise and fall, so events look like movements not steps
            shape = np.sin(np.linspace(0, np.pi, dur))
            series[start:start + dur] += amplitude * shape

        data[au] = np.clip(series, 0.0, 1.0)

    df = pd.DataFrame(data)
    df.insert(0, "frame", np.arange(n_frames))
    df["face_confidence"] = np.clip(rng.normal(0.95, 0.05, n_frames), 0, 1)
    dropout = rng.random(n_frames) < DROPOUT_RATE
    df.loc[dropout, "face_confidence"] = rng.uniform(0.3, 0.84, dropout.sum())
    df["valid"] = df["face_confidence"] >= C.FACE_CONFIDENCE_THRESHOLD
    return df


def main(n: int, duration: float, fps: float, seed: int) -> None:
    rng = np.random.default_rng(seed)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    for old in FRAMES_DIR.glob("SYNTH_*.csv"):
        old.unlink()

    print(f"Generating {n} synthetic participants")
    print(f"  {duration:.0f} s at {fps:.0f} fps = {int(duration * fps):,} frames each")
    print(f"  AR(1) coefficient {AR1_COEF} "
          f"(decorrelation time ~{1 / (1 - AR1_COEF) / fps:.1f} s)\n")

    meta = []
    total = 0
    for i in range(1, n + 1):
        pid = f"SYNTH_{i:03d}"
        depression = float(np.clip(rng.normal(12.06, 6.85), 0, 27))
        traits = {code: float(np.clip(round(rng.normal(10.6, 2.3)), 3, 15))
                  for code in C.TRAITS}
        n_frames = int(duration * fps * rng.uniform(0.85, 1.15))

        df = one_participant(rng, n_frames, fps, depression, traits["N"])
        df.to_csv(FRAMES_DIR / f"{pid}.csv", index=False)
        total += len(df)

        meta.append({
            "Speaker ID": pid,
            "Age": int(np.clip(round(rng.normal(21.7, 1.9)), 18, 25)),
            "Gender": rng.choice(["F", "M"], p=[0.62, 0.38]),
            "PHQ-9": int(round(depression)),
            **{C.TRAIT_LABELS[c]: int(traits[c]) for c in C.TRAITS},
        })
        if i % 10 == 0 or i == n:
            print(f"  [{i:3d}/{n}] {total:,} frames written")

    meta_path = C.DATA / "synthetic_personality.csv"
    pd.DataFrame(meta).to_csv(meta_path, index=False)

    print(f"\nFrames:      {FRAMES_DIR}  ({total:,} rows across {n} files)")
    print(f"Personality: {meta_path}")
    print("\nNow validate the convergence pipeline:")
    print(f"  python src/convergence.py --personality {meta_path}")
    print("\nThis is synthetic data. It validates the CODE, not the findings.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Generate synthetic frame-level AU data for testing")
    ap.add_argument("--n", type=int, default=40, help="Number of participants")
    ap.add_argument("--duration", type=float, default=43.0, help="Seconds per video")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=C.RANDOM_SEED)
    args = ap.parse_args()
    main(args.n, args.duration, args.fps, args.seed)
