"""
extract_features.py — Videos -> AU feature file.

Implements the extraction procedure described in the Methods: py-feat with a
RetinaFace detector, XGBoost AU intensity regression, temporal downsampling,
and per-participant averaging of per-frame intensities.

The participant identifier is taken from the video filename, so
`participant_042.mp4` becomes `participant_042`.

USAGE (Windows cmd)
-------------------
    python src\\extract_features.py --videos C:\\path\\to\\videos
    python src\\extract_features.py --videos C:\\videos --limit 5     (pilot)
    python src\\extract_features.py --videos C:\\videos --step 1      (all frames)

USAGE (macOS / Linux)
---------------------
    python src/extract_features.py --videos /path/to/videos

NOTES
-----
* Requires py-feat, which is NOT installed by requirements.txt by default:
      pip install py-feat==0.5.1
  The version is pinned deliberately. Different releases produce different AU
  estimates, so mixing versions makes results incomparable.
* Progress is checkpointed after every video; an interrupted run resumes.
* --step 5 reproduces the original ~6 fps sampling; --step 1 processes every
  frame. Extract once at --step 1 if you intend to run a frame-rate
  convergence analysis: downsampling afterwards is free, re-extracting is not.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".webm"}


def check_version() -> str:
    try:
        import feat
    except ImportError:
        raise SystemExit(
            "\nERROR: py-feat is not installed.\n"
            "    pip install py-feat==0.5.1\n"
        )
    version = getattr(feat, "__version__", "unknown")
    print(f"py-feat version: {version}")
    if version != C.PYFEAT_VERSION:
        print(f"\n  WARNING: the Methods specify py-feat {C.PYFEAT_VERSION}.")
        print("  Other versions produce different AU estimates and are not")
        print("  directly comparable with previously published values.\n")
    return version


def build_detector():
    from feat import Detector
    return Detector(
        face_model=C.FACE_DETECTOR,
        landmark_model=C.LANDMARK_MODEL,
        au_model=C.AU_MODEL,
        emotion_model=C.EMOTION_MODEL,
    )


def standardise_au_names(df: pd.DataFrame) -> pd.DataFrame:
    """py-feat has used AU01 / AU1 / au01 across releases; unify to AU01."""
    rename = {}
    for canonical in C.AU_COLUMNS:
        if canonical in df.columns:
            continue
        digits = canonical[2:]
        for variant in (f"AU{int(digits)}", canonical.lower(),
                        f"au{int(digits)}", f"AU_{digits}"):
            if variant in df.columns:
                rename[variant] = canonical
                break
    return df.rename(columns=rename)


def find_confidence_column(df: pd.DataFrame) -> str | None:
    for name in ("FaceScore", "face_score", "FaceRectScore", "FaceProbability"):
        if name in df.columns:
            return name
    return None


def process_video(detector, video: Path, step: int) -> dict:
    predictions = detector.detect_video(str(video), skip_frames=step)
    df = standardise_au_names(pd.DataFrame(predictions))

    missing = [au for au in C.AU_COLUMNS if au not in df.columns]
    if missing:
        raise RuntimeError(f"detector did not return {missing}")

    n_sampled = len(df)
    total_frames = n_sampled * step

    conf_col = find_confidence_column(df)
    if conf_col is not None:
        df = df[df[conf_col] >= C.FACE_CONFIDENCE_THRESHOLD]
    df = df.dropna(subset=C.AU_COLUMNS)

    if df.empty:
        raise RuntimeError("no frames passed the face-detection threshold")

    means = {au: float(df[au].mean()) for au in C.AU_COLUMNS}
    record = {"Speaker ID": video.stem}
    record["DFI"] = round(float(np.mean([means[a] for a in C.DFI_AUS])), 4)
    record["PAS"] = round(float(1.0 - np.mean([means[a] for a in C.PAS_AUS])), 4)
    record["BAD"] = round(float(np.std(list(means.values()), ddof=C.BAD_DDOF)), 4)
    record.update({au: round(means[au], 4) for au in C.AU_COLUMNS})
    record["low_quality"] = int(len(df) < C.MIN_VALID_FRAMES)
    record["n_frames"] = len(df)
    record["total_frames"] = total_frames
    return record


def main(videos_dir: str, step: int, out_path: str, limit: int | None) -> None:
    check_version()

    video_dir = Path(videos_dir)
    if not video_dir.is_dir():
        raise SystemExit(f"\nERROR: not a directory: {video_dir}\n")

    videos = sorted(p for p in video_dir.rglob("*")
                    if p.suffix.lower() in VIDEO_SUFFIXES)
    if limit:
        videos = videos[:limit]
    if not videos:
        raise SystemExit(f"\nERROR: no video files found under {video_dir}\n")

    fps_note = "every frame" if step == 1 else f"every {step}th frame"
    print(f"Videos: {len(videos)}")
    print(f"Sampling: {fps_note}")
    print(f"Face confidence threshold: {C.FACE_CONFIDENCE_THRESHOLD}\n")

    out = Path(out_path)
    checkpoint = out.with_suffix(".checkpoint.json")
    rows = json.loads(checkpoint.read_text()) if checkpoint.exists() else []
    done = {r["Speaker ID"] for r in rows}
    if done:
        print(f"Resuming: {len(done)} videos already processed\n")

    detector = build_detector()
    failures = []

    for i, video in enumerate(videos, start=1):
        if video.stem in done:
            continue
        started = time.time()
        try:
            record = process_video(detector, video, step)
            rows.append(record)
            checkpoint.write_text(json.dumps(rows))
            flag = "  [LOW QUALITY]" if record["low_quality"] else ""
            print(f"[{i:3d}/{len(videos)}] {video.stem}: "
                  f"{record['n_frames']} frames, "
                  f"DFI={record['DFI']:.3f} PAS={record['PAS']:.3f} "
                  f"BAD={record['BAD']:.3f} "
                  f"({time.time() - started:.1f}s){flag}")
        except Exception as exc:
            failures.append((video.name, str(exc)))
            print(f"[{i:3d}/{len(videos)}] {video.stem}: FAILED — {exc}")

    if not rows:
        raise SystemExit("\nERROR: no videos processed successfully.\n")

    order = (["Speaker ID", "DFI", "PAS", "BAD"] + C.AU_COLUMNS
             + ["low_quality", "n_frames", "total_frames"])
    features = pd.DataFrame(rows)[order].sort_values("Speaker ID")

    if out.suffix.lower() in (".xlsx", ".xls"):
        features.to_excel(out, index=False)
    else:
        features.to_csv(out, index=False)
    checkpoint.unlink(missing_ok=True)

    print(f"\n{len(features)} participants -> {out}")
    if failures:
        print(f"{len(failures)} failed:")
        for name, reason in failures:
            print(f"  {name}: {reason}")

    print("\nDescriptives")
    for col in ("DFI", "PAS", "BAD"):
        v = features[col].astype(float)
        print(f"  {col}: M = {v.mean():.3f}, SD = {v.std(ddof=1):.3f}, "
              f"range {v.min():.3f}–{v.max():.3f}")
    frames = features["n_frames"].astype(float)
    print(f"  Frames: M = {frames.mean():.1f}, "
          f"range {int(frames.min())}–{int(frames.max())}")
    print(f"  Flagged low quality: {int(features['low_quality'].sum())}")

    print("\nNext: python src/run_analysis.py --features "
          f"{out} --personality <file with PHQ-9 and traits>")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Extract AU features from videos")
    ap.add_argument("--videos", required=True, help="Directory containing videos")
    ap.add_argument("--step", type=int, default=C.FRAME_STEP,
                    help="Frame step: 5 = every 5th frame, 1 = every frame")
    ap.add_argument("--out", default="features.csv", help="Output .csv or .xlsx")
    ap.add_argument("--limit", type=int, default=None,
                    help="Process only the first N videos (pilot run)")
    args = ap.parse_args()
    main(args.videos, args.step, args.out, args.limit)
