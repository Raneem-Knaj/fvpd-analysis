"""
repair_models.py — Verify and repair py-feat's downloaded model files.

WHY THIS EXISTS
---------------
py-feat downloads its pre-trained models on first use. On networks that
inspect or throttle TLS traffic — university and corporate networks in
particular — those downloads are frequently cut short. py-feat does not
verify file integrity: it checks only that a file EXISTS, so a truncated
download is silently treated as complete and fails later with an opaque
error such as:

    RuntimeError: PytorchStreamReader failed reading zip archive
    _pickle.UnpicklingError: pickle data was truncated
    xgboost.core.XGBoostError: Invalid model format

Each of those means the same thing: a file is incomplete. Diagnosing them one
at a time is slow, so this script checks every model at once.

WHAT IT DOES
------------
  1. Reads the expected size of every model file from its download URL
     (an HTTP HEAD request, a few bytes of traffic)
  2. Compares against the file on disk
  3. Re-downloads anything missing or short, with resume support and retries

Files that are already complete are never re-downloaded.

USAGE
-----
    python src\\repair_models.py            check and repair
    python src\\repair_models.py --check    report only, change nothing
    python src\\repair_models.py --force    re-download everything

Run this from the EXTRACTION environment (venv-extract), where py-feat lives.

If the network keeps failing, the script prints the direct URL of each bad
file so you can download it in a browser instead. Browsers resume interrupted
downloads; urllib does not.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CHUNK = 1024 * 256
RETRIES = 4
BACKOFF = 3
TIMEOUT = 60
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"


def resource_path() -> Path:
    try:
        from feat.utils.io import get_resource_path
    except ImportError:
        try:
            from feat.utils import get_resource_path  # older layout
        except ImportError:
            raise SystemExit(
                "\nERROR: py-feat is not importable from this environment.\n"
                "Activate the extraction environment first:\n"
                "    venv-extract\\Scripts\\activate\n"
            )
    return Path(get_resource_path())


def model_urls(resources: Path) -> dict[str, str]:
    """Map filename -> download URL, from py-feat's own model list."""
    listing = resources / "model_list.json"
    if not listing.exists():
        raise SystemExit(f"\nERROR: {listing} not found.\n")

    data = json.loads(listing.read_text())
    urls: dict[str, str] = {}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "urls" and isinstance(value, list):
                    for url in value:
                        if isinstance(url, str) and url.startswith("http"):
                            urls[url.rsplit("/", 1)[-1]] = url
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return urls


def remote_size(url: str) -> int | None:
    """Expected size via HTTP HEAD. Follows redirects; costs almost nothing."""
    req = urllib.request.Request(url, method="HEAD",
                                 headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            length = response.headers.get("Content-Length")
            return int(length) if length else None
    except Exception:
        return None


def download(url: str, target: Path) -> bool:
    """Download with resume and retries. Returns True on success."""
    expected = remote_size(url)
    for attempt in range(1, RETRIES + 1):
        try:
            start = target.stat().st_size if target.exists() else 0
            if expected and start >= expected:
                return True

            headers = {"User-Agent": USER_AGENT}
            mode = "wb"
            if start and expected:
                headers["Range"] = f"bytes={start}-"
                mode = "ab"
                print(f"      resuming from {start / 1e6:.1f} MB")

            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
                if start and response.status != 206:
                    # Server ignored the Range header; restart cleanly.
                    mode, start = "wb", 0
                with open(target, mode) as handle:
                    downloaded = start
                    last_report = time.time()
                    while True:
                        chunk = response.read(CHUNK)
                        if not chunk:
                            break
                        handle.write(chunk)
                        downloaded += len(chunk)
                        if expected and time.time() - last_report > 2:
                            pct = 100 * downloaded / expected
                            print(f"      {pct:5.1f}%  "
                                  f"{downloaded / 1e6:7.1f} / {expected / 1e6:.1f} MB",
                                  end="\r")
                            last_report = time.time()

            if expected:
                actual = target.stat().st_size
                if actual != expected:
                    raise IOError(f"size mismatch: {actual} vs {expected}")
            print(" " * 60, end="\r")
            return True

        except Exception as exc:
            print(f"      attempt {attempt}/{RETRIES} failed: "
                  f"{type(exc).__name__}: {exc}")
            if attempt < RETRIES:
                time.sleep(BACKOFF * attempt)
    return False


def main(check_only: bool, force: bool) -> int:
    resources = resource_path()
    print("=" * 72)
    print("py-feat MODEL INTEGRITY CHECK")
    print("=" * 72)
    print(f"\nResources: {resources}\n")

    urls = model_urls(resources)
    print(f"Models listed: {len(urls)}")
    print("Querying expected sizes (HTTP HEAD)...\n")

    good, bad, unknown = [], [], []
    for name, url in sorted(urls.items()):
        path = resources / name
        local = path.stat().st_size if path.exists() else 0
        expected = remote_size(url)

        if expected is None:
            unknown.append((name, url, local))
            print(f"  [?]    {name:42s} {local / 1e6:8.2f} MB "
                  f"(expected size unavailable)")
        elif not path.exists():
            bad.append((name, url, local, expected))
            print(f"  [MISS] {name:42s} — expected {expected / 1e6:.2f} MB")
        elif local != expected:
            bad.append((name, url, local, expected))
            print(f"  [BAD]  {name:42s} {local / 1e6:8.2f} / "
                  f"{expected / 1e6:.2f} MB  TRUNCATED")
        else:
            good.append(name)
            print(f"  [OK]   {name:42s} {local / 1e6:8.2f} MB")

    print("\n" + "=" * 72)
    print(f"{len(good)} complete, {len(bad)} broken, {len(unknown)} unverifiable")
    print("=" * 72)

    if force:
        bad = [(n, u, (resources / n).stat().st_size if (resources / n).exists() else 0,
                remote_size(u) or 0) for n, u in sorted(urls.items())]
        for name, *_ in bad:
            (resources / name).unlink(missing_ok=True)
        print(f"\n--force: re-downloading all {len(bad)} models")

    if not bad:
        print("\nAll model files are complete. Next:")
        print('  python src\\extract_frames.py --videos "<folder>" --limit 3')
        return 0

    if check_only:
        print("\n--check: nothing was changed. Re-run without --check to repair.")
        return 1

    print(f"\nRepairing {len(bad)} file(s)...\n")
    failed = []
    for i, (name, url, local, expected) in enumerate(bad, start=1):
        print(f"  [{i}/{len(bad)}] {name}  ({expected / 1e6:.1f} MB)")
        path = resources / name
        if path.exists() and local > (expected or 0):
            path.unlink()          # local larger than remote: corrupt, restart
        if download(url, path):
            print(f"      done: {path.stat().st_size / 1e6:.2f} MB")
        else:
            failed.append((name, url, expected))
            print(f"      FAILED")

    print("\n" + "=" * 72)
    if not failed:
        print("All models repaired. Next:")
        print('  python src\\extract_frames.py --videos "<folder>" --limit 3')
        return 0

    print(f"{len(failed)} file(s) could not be downloaded.")
    print("\nDownload these in a BROWSER instead. Browsers resume interrupted")
    print("transfers, which is what defeats TLS-inspecting networks:\n")
    for name, url, expected in failed:
        print(f"  {url}")
        print(f"      expected size: {expected:,} bytes")
    print(f"\nThen move each file into:\n  {resources}\n")
    print("Verify the size afterwards, then re-run this script to confirm.")
    print("\nIf downloads keep failing, switch networks — a phone hotspot")
    print("bypasses university TLS inspection entirely.")
    return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Verify and repair py-feat models")
    ap.add_argument("--check", action="store_true", help="Report only")
    ap.add_argument("--force", action="store_true", help="Re-download everything")
    args = ap.parse_args()
    sys.exit(main(args.check, args.force))
