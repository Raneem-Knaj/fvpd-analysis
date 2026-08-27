"""
check_setup.py — Pre-flight check. Run this BEFORE the long extraction.

Verifies everything that could waste an overnight run:

  1. Python version and required packages
  2. py-feat installed, and at the pinned version
  3. The video folder exists and contains readable video files
  4. OneDrive placeholder files (cloud-only stubs that py-feat cannot open)
  5. Video filenames match the participant IDs in your questionnaire file
  6. Enough free disk space for the frame cache
  7. Whether the working folder is inside a syncing cloud drive

Every check that fails prints what to do about it.

USAGE (Windows cmd)
-------------------
    python src\\check_setup.py --videos "C:\\path\\to\\VideosDataSet"

    python src\\check_setup.py --videos "C:\\path\\to\\VideosDataSet" ^
        --personality "C:\\path\\to\\questionnaires.xlsx"
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".webm"}
BYTES_PER_FRAME = 2500          # rough CSV size per cached frame
PLACEHOLDER_MAX_BYTES = 4096    # OneDrive stubs are tiny

OK, WARN, FAIL = [], [], []


def ok(msg: str) -> None:
    OK.append(msg)
    print(f"  [OK]   {msg}")


def warn(msg: str, fix: str = "") -> None:
    WARN.append((msg, fix))
    print(f"  [WARN] {msg}")
    if fix:
        print(f"         -> {fix}")


def fail(msg: str, fix: str = "") -> None:
    FAIL.append((msg, fix))
    print(f"  [FAIL] {msg}")
    if fix:
        print(f"         -> {fix}")


def check_python() -> None:
    print("\n1. Python and packages")
    v = sys.version_info
    if v >= (3, 9):
        ok(f"Python {v.major}.{v.minor}.{v.micro}")
    else:
        fail(f"Python {v.major}.{v.minor} is too old",
             "Install Python 3.9 or newer")

    for pkg, label in (("numpy", "numpy"), ("pandas", "pandas"),
                       ("scipy", "scipy"), ("statsmodels", "statsmodels"),
                       ("matplotlib", "matplotlib"), ("openpyxl", "openpyxl")):
        try:
            mod = __import__(pkg)
            ok(f"{label} {getattr(mod, '__version__', '?')}")
        except ImportError:
            fail(f"{label} is missing", "pip install -r requirements.txt")


def check_pyfeat() -> None:
    print("\n2. py-feat")
    try:
        import numpy
        nv = tuple(int(x) for x in numpy.__version__.split(".")[:2])
    except Exception:
        nv = None

    try:
        import feat
    except ImportError:
        fail("py-feat is not installed in THIS environment",
             "py-feat belongs in the extraction environment:\n"
             "             python -m venv venv-extract\n"
             "             venv-extract\\Scripts\\activate\n"
             "             pip install -r requirements-extract.txt\n"
             "         See INSTALL.md. If you are about to run the ANALYSIS\n"
             "         scripts rather than extraction, this is expected and\n"
             "         can be ignored.")
        return

    if nv and nv >= (1, 24):
        fail(f"py-feat is installed alongside numpy {numpy.__version__}",
             "py-feat 0.5.1 depends on nltools 0.5.1, which requires "
             "numpy<1.24. This combination will fail at runtime.\n"
             '         Fix:  pip install "numpy<1.24" --force-reinstall\n'
             "         See INSTALL.md for the two-environment setup.")
        return
    version = getattr(feat, "__version__", "unknown")
    if version == "0.5.1":
        ok(f"py-feat {version} (matches the published analysis)")
    else:
        warn(f"py-feat {version} — the published analysis used 0.5.1",
             "pip install py-feat==0.5.1  "
             "(a different version changes AU estimates and would confound "
             "frame rate with model version)")


def check_videos(videos_dir: str) -> list[Path]:
    print("\n3. Video folder")
    path = Path(videos_dir)
    if not path.exists():
        fail(f"Folder not found: {path}",
             "Check the path. In cmd, wrap paths containing spaces in "
             'double quotes: --videos "C:\\My Folder\\Videos"')
        return []
    if not path.is_dir():
        fail(f"Not a folder: {path}")
        return []
    ok(f"Folder exists: {path}")

    videos = sorted(p for p in path.rglob("*") if p.suffix.lower() in VIDEO_SUFFIXES)
    if not videos:
        others = [p.suffix for p in path.iterdir() if p.is_file()][:10]
        fail("No video files found",
             f"Supported: {sorted(VIDEO_SUFFIXES)}. Found instead: {set(others)}")
        return []
    ok(f"{len(videos)} video files found")

    suffixes = {}
    for v in videos:
        suffixes[v.suffix.lower()] = suffixes.get(v.suffix.lower(), 0) + 1
    print(f"         formats: {suffixes}")
    return videos


def check_onedrive_placeholders(videos: list[Path]) -> None:
    print("\n4. OneDrive placeholder files")
    if not videos:
        return
    stubs = [v for v in videos if v.stat().st_size < PLACEHOLDER_MAX_BYTES]
    total_gb = sum(v.stat().st_size for v in videos) / 1e9

    if stubs:
        fail(f"{len(stubs)} of {len(videos)} videos are cloud-only placeholders",
             "These files exist as names but their contents are not on disk, "
             "so py-feat cannot read them. In File Explorer, right-click the "
             "VideosDataSet folder and choose 'Always keep on this device', "
             "then wait for every file to show a solid green tick before "
             "starting the extraction.")
        print(f"         examples: {[s.name for s in stubs[:3]]}")
    else:
        ok(f"All {len(videos)} videos are downloaded locally "
           f"({total_gb:.2f} GB total)")


def check_id_match(videos: list[Path], personality: str | None) -> None:
    print("\n5. Filenames vs participant IDs")
    if not personality:
        warn("No questionnaire file given, so IDs cannot be checked",
             'Re-run with --personality "C:\\path\\to\\questionnaires.xlsx"')
        return
    if not videos:
        return

    ppath = Path(personality)
    if not ppath.exists():
        fail(f"Questionnaire file not found: {ppath}")
        return

    try:
        import pandas as pd
        if ppath.suffix.lower() in (".xlsx", ".xls"):
            df = None
            for header_row in (0, 1, 2):
                trial = pd.read_excel(ppath, header=header_row)
                if any("speaker" in str(c).lower() or
                       str(c).strip().lower() in ("id", "participant_id")
                       for c in trial.columns):
                    df = trial
                    break
            if df is None:
                df = pd.read_excel(ppath, header=0)
        else:
            df = pd.read_csv(ppath)
    except Exception as exc:
        fail(f"Could not read the questionnaire file: {exc}")
        return

    id_col = None
    for c in df.columns:
        norm = str(c).strip().lower().replace(" ", "").replace("_", "")
        if norm in ("speakerid", "id", "participantid", "subjectid"):
            id_col = c
            break
    if id_col is None:
        fail("No participant identifier column found",
             f"Columns present: {list(df.columns)[:12]}")
        return
    ok(f"Identifier column: '{id_col}'")

    ids = {str(v).strip() for v in df[id_col].dropna()}
    stems = {v.stem for v in videos}
    matched = ids & stems

    if len(matched) == len(stems) == len(ids):
        ok(f"All {len(matched)} videos match a questionnaire row")
    elif matched:
        warn(f"Only {len(matched)} of {len(stems)} videos match "
             f"({len(ids)} rows in the questionnaire)",
             "Unmatched videos will be extracted but cannot be analysed")
        missing_v = sorted(stems - ids)[:5]
        missing_i = sorted(ids - stems)[:5]
        if missing_v:
            print(f"         videos with no questionnaire row: {missing_v}")
        if missing_i:
            print(f"         questionnaire rows with no video: {missing_i}")
    else:
        fail("NO video filename matches any participant ID",
             "Filenames must equal the ID column exactly (without the "
             "extension). Rename the videos, or add a mapping column.")
        print(f"         example ID:       {sorted(ids)[0]!r}")
        print(f"         example filename: {sorted(stems)[0]!r}")


def check_disk(videos: list[Path]) -> None:
    print("\n6. Disk space for the frame cache")
    if not videos:
        return
    # ~1290 frames per one-minute video at 30 fps
    est_frames = len(videos) * 1300
    est_gb = est_frames * BYTES_PER_FRAME / 1e9
    free_gb = shutil.disk_usage(Path.cwd()).free / 1e9

    print(f"         estimated frames: {est_frames:,}")
    print(f"         estimated cache:  {est_gb:.2f} GB")
    print(f"         free space:       {free_gb:.1f} GB")

    if free_gb > est_gb * 3:
        ok("Plenty of free space")
    elif free_gb > est_gb * 1.5:
        warn("Space is adequate but not generous")
    else:
        fail(f"Not enough free space (need roughly {est_gb * 2:.1f} GB)",
             "Free up space, or move the working folder to another drive")


def check_working_folder() -> None:
    print("\n7. Working folder")
    cwd = Path.cwd()
    print(f"         {cwd}")
    lowered = str(cwd).lower()
    cloud = [name for name in ("onedrive", "dropbox", "google drive", "icloud")
             if name in lowered]
    if cloud:
        warn(f"The working folder is inside {cloud[0].title()}",
             "The frame cache is thousands of files and will be uploaded "
             "continuously, which slows the extraction and wastes bandwidth. "
             "Move this project to a local path such as C:\\fvpd-analysis "
             "and run it from there. Your videos can stay where they are.")
    else:
        ok("Local folder, not inside a syncing cloud drive")

    for name in ("config.py", "src/extract_frames.py", "src/convergence.py"):
        if (cwd / name).exists():
            ok(f"Found {name}")
        else:
            fail(f"Missing {name}",
                 "Run this from the fvpd-analysis folder, not from src/")


def main(videos: str, personality: str | None) -> int:
    print("=" * 70)
    print("PRE-FLIGHT CHECK")
    print("=" * 70)

    check_python()
    check_pyfeat()
    found = check_videos(videos)
    check_onedrive_placeholders(found)
    check_id_match(found, personality)
    check_disk(found)
    check_working_folder()

    print("\n" + "=" * 70)
    print(f"{len(OK)} passed, {len(WARN)} warnings, {len(FAIL)} blocking")
    print("=" * 70)

    if FAIL:
        print("\nFix these before starting the extraction:\n")
        for msg, fix in FAIL:
            print(f"  * {msg}")
            if fix:
                print(f"    {fix}\n")
        return 1

    if WARN:
        print("\nWarnings (you can proceed, but read them):\n")
        for msg, fix in WARN:
            print(f"  * {msg}")

    print("\nReady. Next step:\n")
    print(f'  python src\\extract_frames.py --videos "{videos}" --limit 3\n')
    print("Run that pilot first and check the detection rates before")
    print("committing to the full overnight extraction.")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Pre-flight check")
    ap.add_argument("--videos", required=True, help="Folder containing the videos")
    ap.add_argument("--personality", default=None,
                    help="Questionnaire file, to verify ID matching")
    args = ap.parse_args()
    sys.exit(main(args.videos, args.personality))
