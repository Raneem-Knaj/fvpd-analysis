"""
check_repo_safety.py — Run before every commit.

WHY THIS EXISTS
---------------
Participant-level data are restricted under the terms of the dataset record and
the applicable data-use agreement. They belong in the deposit, not in a public
code repository. A `.gitignore` entry is not sufficient protection: it only
catches files whose names match a pattern, in directories someone remembered to
exclude. A participant-level file placed in a tracked folder under an
unanticipated name is committed silently.

This script inspects file CONTENT rather than names, and fails loudly.

WHAT IT CHECKS
--------------
  1. Any tabular file with many rows carrying a participant identifier together
     with ANY sensitive variable — depression score, personality score, AU
     intensity, or demographics. One such variable is enough: participant_id
     plus PHQ-9 plus age and sex is still participant-level mental-health data.
  2. Free-text occurrences of participant names, if a linkage key is available
  3. Media URLs
  4. Video, audio and linkage-key files
  5. Whether restricted files are actually excluded by .gitignore

The synthetic dataset is exempt: it contains no real participant.

USAGE
-----
    python src\\check_repo_safety.py

Both staged and untracked files are inspected, since this check is meant to run
BEFORE `git add`. Files excluded by .gitignore are skipped.

Exit code 0 means safe to commit. Anything else means do not commit.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# Content that marks a file as participant-level
ID_HINTS = ("participant_id", "speaker", "subject", "code")

# Matched as substrings: long and distinctive enough not to collide.
SENSITIVE_SUBSTRINGS = ("phq", "bfi", "neurotic", "openness", "conscientious",
                        "extravers", "agreeable", "au01", "au12", "dfi", "pas")

# Matched as whole tokens: short words that would otherwise collide with
# innocuous column names — "age" appears inside "average" and "percentage",
# "bad" inside "bad_frames". Demographics count: participant_id together with
# age and sex is participant-level data even without clinical scores.
SENSITIVE_TOKENS = ("age", "ageband", "sex", "gender", "dob", "birth", "bad")

ROW_THRESHOLD = 30

EXEMPT = {"data/synthetic_FVPD.csv"}

MEDIA_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm", ".3gp",
                  ".wav", ".mp3", ".m4a"}
KEY_PATTERNS = ("linkage", "linkage_key", "_key", "do_not_share")

problems: list[tuple[str, str]] = []
warnings: list[tuple[str, str]] = []


def tracked_files() -> list[Path]:
    """
    Every file git could commit: those already staged AND untracked files that
    .gitignore does not exclude.

    Checking only `git ls-files` would miss a file created but not yet added,
    which is exactly the case this script exists to catch — the check is
    normally run before `git add`.
    """
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT, capture_output=True, text=True, timeout=30)
        if out.returncode == 0:
            paths = [ROOT / line for line in out.stdout.splitlines() if line.strip()]
            if paths:
                return paths
    except Exception:
        pass
    skip = {".git", "venv-analysis", "venv-extract", "__pycache__", "outputs"}
    return [p for p in ROOT.rglob("*")
            if p.is_file() and not any(s in p.parts for s in skip)]


def is_ignored(path: Path) -> bool:
    try:
        out = subprocess.run(["git", "check-ignore", "-q", str(path)],
                             cwd=ROOT, capture_output=True, timeout=10)
        return out.returncode == 0
    except Exception:
        return False


def check_tabular(path: Path, rel: str) -> None:
    if path.suffix.lower() not in (".csv", ".tsv", ".xlsx", ".xls"):
        return
    try:
        if path.suffix.lower() in (".xlsx", ".xls"):
            sheets = pd.read_excel(path, sheet_name=None)
        else:
            sheets = {"": pd.read_csv(path)}
    except Exception:
        return

    for name, df in sheets.items():
        cols = [str(c).lower() for c in df.columns]
        norm = [re.sub(r"[^a-z0-9]", "", c) for c in cols]
        has_id = any(h in c for c in cols for h in ID_HINTS)

        hits = {h for h in SENSITIVE_SUBSTRINGS if any(h in c for c in cols)}
        hits |= {t for t in SENSITIVE_TOKENS
                 if any(n == t or n.startswith(t) for n in norm)}
        n_sensitive = len(hits)
        if len(df) >= ROW_THRESHOLD and has_id and n_sensitive >= 1:
            where = f"{rel}" + (f" [sheet: {name}]" if name else "")
            problems.append((where,
                f"participant-level data: {len(df)} rows carrying an identifier "
                f"and {n_sensitive} sensitive variable group(s): "
                f"{sorted(hits)[:5]}"))


def check_text(path: Path, rel: str, names: set[str]) -> None:
    if path.suffix.lower() in MEDIA_SUFFIXES or path.stat().st_size > 20_000_000:
        return
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return

    found = [n for n in names
             if len(n) > 4 and re.search(r"\b" + re.escape(n) + r"\b", text)]
    if found:
        problems.append((rel, f"participant name(s) present: {found[:3]}"))

    for pattern, label in ((r"drive\.google\.com", "Google Drive link"),
                           (r"dropbox\.com/s/", "Dropbox link"),
                           (r"onedrive\.live\.com", "OneDrive link")):
        if re.search(pattern, text):
            problems.append((rel, f"{label} present"))


def main() -> int:
    print("=" * 72)
    print("REPOSITORY SAFETY CHECK")
    print("=" * 72)
    print(f"\nRoot: {ROOT}\n")

    # participant names, if a linkage key happens to be present locally
    names: set[str] = set()
    for key in list(ROOT.rglob("*LINKAGE*")) + list(ROOT.rglob("*linkage*")):
        if key.suffix.lower() == ".csv":
            try:
                k = pd.read_csv(key)
                for col in k.columns:
                    if "name" in str(col).lower():
                        names |= {str(v).strip() for v in k[col].dropna()}
            except Exception:
                pass
    if names:
        print(f"  Loaded {len(names)} participant names from a local linkage key")
        print("  (the key itself must never be committed)\n")

    files = tracked_files()
    print(f"  Inspecting {len(files)} files\n")

    for path in files:
        try:
            rel = str(path.relative_to(ROOT)).replace("\\", "/")
        except ValueError:
            continue
        if rel in EXEMPT:
            continue

        if path.suffix.lower() in MEDIA_SUFFIXES:
            problems.append((rel, "media file"))
            continue
        if any(p in rel.lower() for p in KEY_PATTERNS):
            problems.append((rel, "looks like a linkage key"))
            continue

        check_tabular(path, rel)
        if names:
            check_text(path, rel, names)
        elif path.suffix.lower() in (".md", ".py", ".txt", ".csv", ".cff", ".yml"):
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
                if re.search(r"drive\.google\.com", text):
                    problems.append((rel, "Google Drive link present"))
            except Exception:
                pass

    # restricted files present but correctly ignored
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        if rel in EXEMPT or any(s in path.parts for s in
                                (".git", "venv-analysis", "venv-extract", "__pycache__")):
            continue
        risky = (path.suffix.lower() in MEDIA_SUFFIXES
                 or any(p in rel.lower() for p in KEY_PATTERNS)
                 or rel.lower().startswith("features_")
                 or "participant_level" in rel.lower())
        if risky and path not in files and is_ignored(path):
            warnings.append((rel, "present locally but correctly git-ignored"))

    print("=" * 72)
    if problems:
        print(f"BLOCKED — {len(problems)} issue(s). DO NOT COMMIT.")
        print("=" * 72 + "\n")
        for rel, why in problems:
            print(f"  {rel}")
            print(f"      {why}\n")
        print("  Participant-level data belong in the dataset deposit under its")
        print("  access conditions, not in a public repository. Move the file")
        print("  out of the repository, or add it to .gitignore if it must stay")
        print("  locally.\n")
        return 1

    print("PASSED — no participant-level data or identifiers in tracked files.")
    print("=" * 72)
    if warnings:
        print("\nPresent locally but correctly excluded from git:\n")
        for rel, why in warnings:
            print(f"  {rel}\n      {why}")
    print("\n  Safe to commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
