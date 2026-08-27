"""
audit_videos.py — Reconcile the video files against the archived feature file.

WHY
---
A pilot diagnostic found that, for some participants, the archived feature
file records MORE analysed frames than the source video physically contains.
That cannot happen if both refer to the same file, so one of the following
must be true:

  (a) the videos on disk are not the files the published analysis used
      (re-encoded, trimmed, or a different export), or
  (b) the archived n_frames came from a different processing path.

Either way it must be resolved before a revision claims to re-analyse "the
same recordings at full frame rate". This script settles it across every
participant rather than a handful.

WHAT IT DOES
------------
Reads container metadata only — no decoding, no py-feat — so it runs in
seconds. For each participant it compares:

    archived n_frames        (from the feature file)
    actual total frames      (from the video container)
    implied sampling step    actual / archived

If the original analysis sampled every 5th frame, the implied step should be
close to 5 for everyone. Values near 1, or below 1, are impossible and
indicate the files do not correspond.

USAGE
-----
    python src\\audit_videos.py --videos "C:\\path\\to\\VideosDataSet" ^
        --features data\\1ROSE_Vedio_Features.xlsx

OUTPUT
------
    outputs/video_audit.csv      one row per participant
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

VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".webm"}
EXPECTED_STEP = 5


def probe(path: Path) -> dict:
    """Container metadata only. Fast: no frames are decoded."""
    try:
        import av
    except ImportError:
        raise SystemExit("\nERROR: PyAV is required.  pip install av==12.0.0\n")
    try:
        with av.open(str(path)) as container:
            stream = container.streams.video[0]
            fps = float(stream.average_rate) if stream.average_rate else None
            duration = None
            if stream.duration and stream.time_base:
                duration = float(stream.duration * stream.time_base)
            elif container.duration:
                duration = container.duration / 1_000_000
            frames = stream.frames or None
            if not frames and fps and duration:
                frames = int(round(fps * duration))
            return {
                "video_frames": frames,
                "fps": round(fps, 2) if fps else None,
                "duration_s": round(duration, 2) if duration else None,
                "width": stream.codec_context.width,
                "height": stream.codec_context.height,
            }
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def read_features(path: str) -> pd.DataFrame:
    if path.lower().endswith((".xlsx", ".xls")):
        for header_row in (0, 1, 2):
            df = pd.read_excel(path, header=header_row)
            if any("speaker" in str(c).lower() for c in df.columns):
                break
    else:
        df = pd.read_csv(path)
    df = df[df["Speaker ID"].notna()]
    keep = [c for c in ("Speaker ID", "n_frames", "total_frames") if c in df.columns]
    if "n_frames" not in keep:
        raise SystemExit("\nERROR: the feature file has no 'n_frames' column.\n")
    return df[keep].reset_index(drop=True)


def main(videos_dir: str, features_path: str) -> None:
    folder = Path(videos_dir)
    videos = {p.stem: p for p in folder.rglob("*") if p.suffix.lower() in VIDEO_SUFFIXES}
    archived = read_features(features_path)

    print("=" * 78)
    print("VIDEO / FEATURE-FILE RECONCILIATION")
    print("=" * 78)
    print(f"\nVideos on disk:            {len(videos)}")
    print(f"Rows in the feature file:  {len(archived)}")

    rows = []
    for _, rec in archived.iterrows():
        pid = str(rec["Speaker ID"]).strip()
        path = videos.get(pid)
        row = {
            "participant": pid,
            "archived_n_frames": int(rec["n_frames"]) if pd.notna(rec["n_frames"]) else None,
            "archived_total_frames": (int(rec["total_frames"])
                                      if "total_frames" in rec and pd.notna(rec["total_frames"])
                                      else None),
        }
        if path is None:
            row["status"] = "NO VIDEO"
        else:
            row.update(probe(path))
            row["status"] = "error" if "error" in row else "ok"
        rows.append(row)

    audit = pd.DataFrame(rows)

    usable = audit[(audit["status"] == "ok")
                   & audit["video_frames"].notna()
                   & audit["archived_n_frames"].notna()].copy()
    usable["implied_step"] = (usable["video_frames"]
                              / usable["archived_n_frames"]).round(2)
    usable["impossible"] = usable["archived_n_frames"] > usable["video_frames"]

    audit = audit.merge(usable[["participant", "implied_step", "impossible"]],
                        on="participant", how="left")
    C.OUTPUTS.mkdir(parents=True, exist_ok=True)
    out = C.OUTPUTS / "video_audit.csv"
    audit.to_csv(out, index=False)

    print("\n" + "=" * 78)
    print("VIDEO PROPERTIES AS THEY ACTUALLY ARE")
    print("=" * 78)
    if len(usable):
        for label, col in (("Duration (s)", "duration_s"),
                           ("Frames", "video_frames"),
                           ("Frame rate", "fps")):
            v = usable[col].astype(float)
            print(f"  {label:14s} min {v.min():8.1f}   "
                  f"mean {v.mean():8.1f}   max {v.max():8.1f}")
        short = usable[usable["duration_s"] < 30]
        print(f"\n  Videos under 30 s: {len(short)} of {len(usable)} "
              f"({100 * len(short) / len(usable):.0f}%)")
        print(f"  Total frames across all videos: "
              f"{int(usable['video_frames'].sum()):,}")

    print("\n" + "=" * 78)
    print("RECONCILIATION")
    print("=" * 78)
    impossible = usable[usable["impossible"]]
    print(f"\n  Participants where the archived n_frames EXCEEDS the number of")
    print(f"  frames the video contains: {len(impossible)} of {len(usable)}")

    if len(impossible):
        print("\n  This is arithmetically impossible for the same file.")
        print("  Worst cases:\n")
        worst = impossible.assign(
            excess=impossible["archived_n_frames"] - impossible["video_frames"]
        ).nlargest(10, "excess")
        print(worst[["participant", "archived_n_frames", "video_frames",
                     "duration_s", "fps"]].to_string(index=False))

    if len(usable):
        step = usable["implied_step"]
        print(f"\n  Implied sampling step (video frames / archived n_frames):")
        print(f"    min {step.min():.2f}   median {step.median():.2f}   "
              f"max {step.max():.2f}")
        near5 = ((step > 4.5) & (step < 5.5)).sum()
        print(f"    consistent with every-5th-frame sampling: "
              f"{near5} of {len(step)}")

    if "archived_total_frames" in audit.columns:
        both = audit[audit["archived_total_frames"].notna()
                     & audit["archived_n_frames"].notna()]
        if len(both):
            ratio = (both["archived_total_frames"] / both["archived_n_frames"])
            derived = ((ratio > 4.9) & (ratio < 5.1)).mean()
            print(f"\n  archived total_frames / archived n_frames ~ 5 in "
                  f"{100 * derived:.0f}% of rows")
            if derived > 0.95:
                print("    -> total_frames was DERIVED as n_frames x 5, not measured.")
                print("       It is not independent evidence of video length.")

    print("\n" + "=" * 78)
    print("WHAT THIS MEANS")
    print("=" * 78)
    if len(impossible) == 0 and len(usable):
        print("\n  No impossibility detected. The archived counts are consistent")
        print("  with these video files.")
    else:
        print(f"""
  The archived feature values cannot have been produced from these video
  files. Before the revision claims to re-analyse "the same recordings at
  full frame rate", establish which of the following holds:

    1. These are re-encoded, trimmed or compressed copies, and the originals
       are elsewhere. Check for an untouched backup.
    2. These are the originals, and the archived n_frames came from a
       different pipeline than the Methods describe.

  Under (1), locate the originals and re-run the audit against them.

  Under (2), the manuscript's frame counts are wrong and must be corrected,
  and the re-analysis will not reproduce the published AU values. That is
  reportable, but it must be reported rather than discovered by a reader.

  Either way, the manuscript's duration claim needs checking against the
  measured durations printed above.
""")
    print(f"Saved: {out}\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Reconcile videos with the feature file")
    ap.add_argument("--videos", required=True)
    ap.add_argument("--features", required=True,
                    help="The archived feature file (e.g. 1ROSE_Vedio_Features.xlsx)")
    args = ap.parse_args()
    main(args.videos, args.features)
