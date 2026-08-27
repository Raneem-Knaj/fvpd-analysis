"""
extract_frames.py — Videos -> cached frame-level AU time series.

WHY A SEPARATE SCRIPT FROM extract_features.py
-----------------------------------------------
`extract_features.py` averages each video down to one row and discards the
per-frame values. That is all the main analysis needs, but it makes a
frame-rate convergence analysis impossible without re-running the detector
once per sampling rate.

This script extracts EVERY frame once and caches the full frame x AU matrix
per participant. Every sampling rate is then a slice of that cache, costing
nothing. Run this once; run `convergence.py` as many times as you like.

It also records wall-clock processing time per video, which Reviewer 2 asked
for explicitly.

USAGE (Windows cmd)
-------------------
    pip install py-feat==0.5.1

    REM pilot on 3 videos first — check it works before committing hours
    python src\\extract_frames.py --videos C:\\path\\to\\videos --limit 3

    REM full run
    python src\\extract_frames.py --videos C:\\path\\to\\videos

USAGE (macOS / Linux)
---------------------
    python src/extract_frames.py --videos /path/to/videos

OUTPUT
------
    data/frames/<participant>.csv     one row per frame, 20 AU columns
    outputs/extraction_log.json       timings, frame counts, detection rates

Interrupted runs resume: cached participants are skipped.

EXPECTED COST
-------------
Roughly 130,000 frames for a 100-video corpus of ~45 s clips.
GPU: 3-8 hours. CPU: 12-24 hours. Leave it running overnight.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".webm"}
FRAMES_DIR = C.DATA / "frames"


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
        print("  A different version changes the AU estimates themselves, which")
        print("  would confound frame rate with model version and invalidate")
        print("  the convergence analysis. Pin the version before the full run.\n")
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


def extract_one(detector, video: Path, out_path: Path) -> dict:
    """Extract every frame of one video and cache the frame-level matrix."""
    started = time.time()

    # skip_frames=None -> decode and score EVERY frame. This is the point of
    # the script: pay the full cost once, then downsample for free.
    predictions = detector.detect_video(str(video), skip_frames=None)
    df = standardise_au_names(pd.DataFrame(predictions))

    missing = [au for au in C.AU_COLUMNS if au not in df.columns]
    if missing:
        raise RuntimeError(f"detector did not return {missing}")

    df = df.reset_index(drop=True)
    if "frame" not in df.columns:
        df.insert(0, "frame", range(len(df)))

    conf_col = find_confidence_column(df)
    if conf_col is not None:
        df["face_confidence"] = df[conf_col]
        valid = df["face_confidence"] >= C.FACE_CONFIDENCE_THRESHOLD
    else:
        df["face_confidence"] = float("nan")
        valid = df[C.AU_COLUMNS].notna().all(axis=1)
    df["valid"] = valid

    keep = ["frame"] + C.AU_COLUMNS + ["face_confidence", "valid"]
    df[keep].to_csv(out_path, index=False)

    elapsed = time.time() - started
    n_total = len(df)
    return {
        "video": video.name,
        "participant": video.stem,
        "frames_total": int(n_total),
        "frames_valid": int(valid.sum()),
        "detection_rate": round(float(valid.mean()), 4) if n_total else 0.0,
        "seconds": round(elapsed, 2),
        "seconds_per_frame": round(elapsed / n_total, 4) if n_total else None,
    }


def main(videos_dir: str, limit: int | None, overwrite: bool) -> None:
    check_version()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    video_dir = Path(videos_dir)
    if not video_dir.is_dir():
        raise SystemExit(f"\nERROR: not a directory: {video_dir}\n")

    videos = sorted(p for p in video_dir.rglob("*")
                    if p.suffix.lower() in VIDEO_SUFFIXES)
    if limit:
        videos = videos[:limit]
    if not videos:
        raise SystemExit(f"\nERROR: no video files found under {video_dir}\n")

    print(f"Videos: {len(videos)}")
    print("Sampling: EVERY frame (full rate)")
    print(f"Face confidence threshold: {C.FACE_CONFIDENCE_THRESHOLD}")
    print(f"Cache: {FRAMES_DIR}\n")

    log_path = C.OUTPUTS / "extraction_log.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else []
    done = {e["participant"] for e in log if "error" not in e}

    detector = build_detector()
    total_started = time.time()

    for i, video in enumerate(videos, start=1):
        out_path = FRAMES_DIR / f"{video.stem}.csv"
        if out_path.exists() and video.stem in done and not overwrite:
            print(f"[{i:3d}/{len(videos)}] {video.stem}: cached, skipping")
            continue
        try:
            info = extract_one(detector, video, out_path)
            log = [e for e in log if e.get("participant") != video.stem] + [info]
            log_path.write_text(json.dumps(log, indent=2))
            print(f"[{i:3d}/{len(videos)}] {video.stem}: "
                  f"{info['frames_valid']}/{info['frames_total']} valid frames "
                  f"({info['detection_rate']:.1%}) in {info['seconds']:.1f}s")
        except Exception as exc:
            print(f"[{i:3d}/{len(videos)}] {video.stem}: FAILED — {exc}")
            log = [e for e in log if e.get("participant") != video.stem] + [
                {"participant": video.stem, "video": video.name, "error": str(exc)}]
            log_path.write_text(json.dumps(log, indent=2))

    ok = [e for e in log if "error" not in e]
    failed = [e for e in log if "error" in e]
    total_elapsed = time.time() - total_started

    print(f"\n{'=' * 68}")
    print(f"Succeeded: {len(ok)}   Failed: {len(failed)}")
    if ok:
        frames = sum(e["frames_total"] for e in ok)
        secs = sum(e["seconds"] for e in ok)
        print(f"Frames extracted:     {frames:,}")
        print(f"Mean detection rate:  {sum(e['detection_rate'] for e in ok) / len(ok):.1%}")
        print(f"Detector time:        {secs / 60:.1f} min "
              f"({secs / frames * 1000:.1f} ms/frame)")
        print(f"Wall clock this run:  {total_elapsed / 60:.1f} min")
    if failed:
        print("\nFailures:")
        for e in failed:
            print(f"  {e['participant']}: {e['error']}")

    print(f"\nCache written to {FRAMES_DIR}")
    print("\nNext: python src/convergence.py")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Extract frame-level AU time series from videos")
    ap.add_argument("--videos", required=True)
    ap.add_argument("--limit", type=int, default=None,
                    help="Pilot on the first N videos")
    ap.add_argument("--overwrite", action="store_true",
                    help="Re-extract participants already cached")
    args = ap.parse_args()
    main(args.videos, args.limit, args.overwrite)
