"""
diagnose_video.py — Why does the frame count not match?

THE PROBLEM
-----------
Full-rate extraction should yield roughly five times as many frames as the
original every-fifth-frame run. If it yields fewer, something is decoding
differently and the convergence analysis would be comparing two things that
are not comparable.

This script answers the question directly. For each video it reports:

  1. What the container METADATA claims (fps, duration, frame count)
  2. How many frames PyAV actually decodes
  3. How many frames torchvision.io.read_video returns — the reader py-feat
     uses internally
  4. Whether the file is variable frame rate

Interpretation:

  * PyAV count == torchvision count == metadata count
        -> decoding is fine; the original file's total_frames was inferred
           (n_frames x 5) rather than measured, and never checked
  * torchvision count << PyAV count
        -> torchvision is dropping frames, most likely variable frame rate.
           Fix by re-encoding to constant frame rate, or by switching reader
  * All three small
        -> the videos really are short or low frame rate, and the original
           total_frames figure in the manuscript is wrong

USAGE
-----
    python src\\diagnose_video.py --videos "C:\\path\\to\\VideosDataSet" --limit 5
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".webm"}


def probe_metadata(path: Path) -> dict:
    """Container-level metadata, without decoding anything."""
    try:
        import av
    except ImportError:
        return {"error": "PyAV not installed"}

    try:
        with av.open(str(path)) as container:
            stream = container.streams.video[0]
            avg_fps = float(stream.average_rate) if stream.average_rate else None
            base_fps = float(stream.base_rate) if stream.base_rate else None
            duration = None
            if stream.duration and stream.time_base:
                duration = float(stream.duration * stream.time_base)
            elif container.duration:
                duration = container.duration / 1_000_000
            return {
                "declared_frames": stream.frames or None,
                "avg_fps": round(avg_fps, 3) if avg_fps else None,
                "base_fps": round(base_fps, 3) if base_fps else None,
                "duration_s": round(duration, 2) if duration else None,
                "width": stream.codec_context.width,
                "height": stream.codec_context.height,
                "codec": stream.codec_context.name,
                "variable_frame_rate": (
                    avg_fps is not None and base_fps is not None
                    and abs(avg_fps - base_fps) > 0.5
                ),
            }
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def count_pyav(path: Path) -> dict:
    """Ground truth: decode every frame with PyAV and count."""
    try:
        import av
        started = time.time()
        n = 0
        with av.open(str(path)) as container:
            for _ in container.decode(video=0):
                n += 1
        return {"pyav_frames": n, "pyav_seconds": round(time.time() - started, 1)}
    except Exception as exc:
        return {"pyav_frames": None, "error": f"{type(exc).__name__}: {exc}"}


def count_torchvision(path: Path) -> dict:
    """What py-feat actually sees, via torchvision.io.read_video."""
    try:
        import warnings
        from torchvision.io import read_video
        started = time.time()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            video, _, info = read_video(str(path))
        return {
            "torchvision_frames": int(video.shape[0]),
            "torchvision_fps": round(float(info.get("video_fps", 0)), 3),
            "torchvision_seconds": round(time.time() - started, 1),
            "shape": tuple(video.shape),
        }
    except Exception as exc:
        return {"torchvision_frames": None, "error": f"{type(exc).__name__}: {exc}"}


def main(videos_dir: str, limit: int) -> None:
    folder = Path(videos_dir)
    if not folder.is_dir():
        raise SystemExit(f"\nERROR: not a directory: {folder}\n")

    videos = sorted(p for p in folder.rglob("*") if p.suffix.lower() in VIDEO_SUFFIXES)
    if not videos:
        raise SystemExit(f"\nERROR: no videos found under {folder}\n")
    sample = videos[:limit]

    print("=" * 76)
    print("VIDEO DIAGNOSTIC")
    print("=" * 76)
    print(f"\n{len(videos)} videos found; examining the first {len(sample)}\n")

    rows = []
    for i, path in enumerate(sample, start=1):
        print(f"[{i}/{len(sample)}] {path.name}")
        meta = probe_metadata(path)
        if "error" in meta:
            print(f"    metadata: {meta['error']}")
            continue

        print(f"    resolution:       {meta['width']}x{meta['height']} ({meta['codec']})")
        print(f"    duration:         {meta['duration_s']} s")
        print(f"    average fps:      {meta['avg_fps']}")
        print(f"    base fps:         {meta['base_fps']}")
        print(f"    declared frames:  {meta['declared_frames']}")
        if meta["variable_frame_rate"]:
            print(f"    *** VARIABLE FRAME RATE ***")

        pyav = count_pyav(path)
        print(f"    PyAV decodes:     {pyav.get('pyav_frames')} frames "
              f"({pyav.get('pyav_seconds')}s)")

        tv = count_torchvision(path)
        if tv.get("torchvision_frames") is not None:
            print(f"    torchvision:      {tv['torchvision_frames']} frames "
                  f"@ {tv.get('torchvision_fps')} fps "
                  f"({tv.get('torchvision_seconds')}s)")
        else:
            print(f"    torchvision:      FAILED — {tv.get('error')}")

        rows.append({**meta, **pyav, **tv, "name": path.name})
        print()

    if not rows:
        return

    print("=" * 76)
    print("DIAGNOSIS")
    print("=" * 76)

    vfr = [r for r in rows if r.get("variable_frame_rate")]
    mismatched = [
        r for r in rows
        if r.get("pyav_frames") and r.get("torchvision_frames")
        and abs(r["pyav_frames"] - r["torchvision_frames"]) > 0.1 * r["pyav_frames"]
    ]

    have_tv = [r for r in rows if r.get("torchvision_frames")]
    if not have_tv:
        print("\n  torchvision could not be loaded, so what py-feat actually")
        print("  sees could not be measured. Run this from the extraction")
        print("  environment (venv-extract), where torchvision is installed.")
        avg_tv = sum(r.get("pyav_frames") or 0 for r in rows) / len(rows)
        source = "PyAV"
    else:
        avg_tv = sum(r["torchvision_frames"] for r in have_tv) / len(have_tv)
        source = "torchvision"
    avg_dur = sum(r.get("duration_s") or 0 for r in rows) / len(rows)
    effective_fps = avg_tv / avg_dur if avg_dur else 0

    print(f"\n  Mean duration:                {avg_dur:.1f} s")
    print(f"  Mean frames ({source}):        {avg_tv:.0f}")
    print(f"  Effective sampling rate:      {effective_fps:.1f} fps")

    if mismatched:
        print(f"\n  {len(mismatched)} of {len(rows)} videos: torchvision returns")
        print("  materially fewer frames than PyAV decodes.")
        print("\n  py-feat reads video through torchvision, so it is not seeing")
        print("  every frame even when asked to. Re-encoding to constant frame")
        print("  rate is the reliable fix:")
        print("\n    ffmpeg -i input.mp4 -vf fps=30 -c:v libx264 -crf 18 output.mp4")
    elif vfr:
        print(f"\n  {len(vfr)} of {len(rows)} videos are variable frame rate,")
        print("  but torchvision and PyAV agree on the count, so decoding is")
        print("  consistent. Report the true frame counts rather than any")
        print("  figure derived by multiplying a downsampled count.")
    else:
        print("\n  Decoding is consistent across readers.")
        print("  If this count is lower than the manuscript's 'total_frames',")
        print("  then that figure was inferred (n_frames x 5) rather than")
        print("  measured, and should be corrected to the true value.")

    print("\n" + "=" * 76)
    print("RUNTIME PROJECTION")
    print("=" * 76)
    total_est = avg_tv * len(videos)
    print(f"\n  Estimated frames across all {len(videos)} videos: {total_est:,.0f}")
    for label, ms in (("observed (CPU)", 2396), ("with GPU", 120)):
        hours = total_est * ms / 1000 / 3600
        print(f"  At {ms:,} ms/frame [{label}]: {hours:.1f} hours")

    print("\n  If the CPU projection is impractical, see the options in")
    print("  FRAME_RATE_ANALYSIS.md before starting a full run.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Diagnose video decoding")
    ap.add_argument("--videos", required=True)
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()
    main(args.videos, args.limit)
