# Full frame-rate analysis — how to run it

This answers the reviewer's request that AU extraction not be limited to every
fifth frame. Three commands, run in order.

---

## Before you start

py-feat requires its own virtual environment. It depends on `nltools`, which
requires `numpy<1.24`, and that conflicts with the analysis stack. Set both up
once, following [INSTALL.md](INSTALL.md):

```cmd
python -m venv venv-analysis
venv-analysis\Scripts\activate
pip install -r requirements.txt
deactivate

python -m venv venv-extract
venv-extract\Scripts\activate
pip install -r requirements-extract.txt
deactivate
```

Activate `venv-extract` for extraction steps and `venv-analysis` for
everything else.

**The py-feat version is not optional.** Different py-feat releases produce different
AU estimates. If you extract at 30 fps with one version and compare against
6 fps values produced by another, the comparison measures the version change,
not the frame rate — which destroys the entire point of the exercise.

Video filenames must match the participant identifiers in your questionnaire
file, or nothing can be joined afterwards.

---

## Step 0a — Pre-flight check (10 seconds)

```cmd
python src\check_setup.py --videos "C:\path\to\VideosDataSet" --personality "C:\path\to\questionnaires.xlsx"
```

Checks packages, py-feat version, OneDrive placeholder files, filename/ID
matching, disk space, and whether the working folder is inside a syncing cloud
drive. Every failure prints what to do about it. Fix anything marked `[FAIL]`
before going further.

---

## Step 0b — Validate the pipeline before spending the compute (2 minutes)

Do this first. It generates synthetic frame-level data with realistic temporal
structure and runs the whole convergence analysis on it. If anything is broken,
you find out now rather than after an overnight extraction.

```cmd
python src\make_synthetic_frames.py
python src\convergence.py --personality data\synthetic_personality.csv
python src\temporal_features.py --personality data\synthetic_personality.csv
```

Expected: correlations above .999 between rates, no significance changes. Then
clear the synthetic frames before the real run:

```cmd
del data\frames\SYNTH_*.csv
```

---

## Step 0c — Repair truncated model downloads (if extraction fails)

py-feat downloads its pre-trained models on first use and does **not** verify
their integrity — it checks only that a file exists. On networks that inspect
TLS traffic (most university and corporate networks), downloads are frequently
cut short, and py-feat treats the truncated file as complete. It then fails
later with an opaque error:

```
RuntimeError: PytorchStreamReader failed reading zip archive
_pickle.UnpicklingError: pickle data was truncated
xgboost.core.XGBoostError: Invalid model format
```

All three mean the same thing: a model file is incomplete. To check every
model at once:

```cmd
python src\repair_models.py --check     REM report only
python src\repair_models.py             REM re-download the broken ones
```

It compares each file against its expected size on the server and re-downloads
only what is short, with resume support and retries. Complete files are never
touched.

If downloads keep failing, switch to a phone hotspot — that bypasses
university TLS inspection entirely — or use the direct URLs the script prints
and download them in a browser, which resumes interrupted transfers.

---

## Step 1 — Pilot on three videos (10 minutes)

```cmd
python src\extract_frames.py --videos C:\path\to\videos --limit 3
```

Check the detection rate reported for each video. If it is far below ~90%,
stop and investigate lighting, resolution, or face angle before committing to
the full run.

---

## Step 2 — Full extraction (overnight)

```cmd
python src\extract_frames.py --videos C:\path\to\videos
```

Roughly 130,000 frames for 100 one-minute videos: 3–8 h on GPU, 12–24 h on CPU.

Safe to interrupt. The script checkpoints after every video and resumes where
it stopped — just run the same command again.

**Note the total processing time it prints at the end.** The reviewer asked for
it explicitly.

---

## Step 3 — Convergence analysis (5 minutes)

```cmd
python src\convergence.py --personality questionnaires.xlsx
```

This computes participant means at 30, 15, 10, 6 and 3 fps from the single
cached extraction, re-estimates all 15 models at each rate, measures the
autocorrelation of the AU time series, and writes a ready-to-paste paragraph
for the response letter with the real numbers filled in.

Optional, for the supplementary material:

```cmd
python src\temporal_features.py --personality questionnaires.xlsx
```

---

## Extract once, downsample forever

`extract_frames.py` caches every frame to `data/frames/`. Every sampling rate
after that is a slice of that cache and costs nothing.

Running py-feat five times to compare five frame rates would be five times the
compute for an identical answer. Do not do it.

The cache also makes the temporal measures possible, which is the more
interesting half of what the reviewer was pointing at.

---

## What the output means

`outputs/convergence_summary.txt` contains the response-letter paragraph.
Read it before pasting: it is written to report whichever result you get.

**If correlations are ≥ .99 and no significance status changes** — the expected
outcome. Rebase the manuscript on the 30 fps analysis anyway, as the reviewer
asked, and offer the convergence analysis as supporting evidence that the
original decision did not drive the findings. Compliance plus evidence is a
stronger position than either alone.

**If results change materially** — that is the finding. The manuscript must be
rebuilt on the 30 fps analysis and the change reported openly. Do not report
the 6 fps result and mention the discrepancy in passing.

Either way, report what you get. A convergence analysis that is only reported
when it is convenient is not evidence.

---

## Why frame rate is expected to matter little here

The dependent measures are temporal **means**. Facial actions persist for
roughly 0.5–4 s, so frames 33 ms apart carry nearly identical information: the
effective number of independent observations is set by how long expressions
last, not by how often they are sampled. Sampling at 6 fps already exceeds the
Nyquist requirement for a signal varying on a ~1 s timescale by a factor of
about three.

`convergence.py` tests this rather than asserting it, and reports two bounds on
the effective sample size — an AR(1) correction and a decorrelation-time
criterion — so the conclusion does not depend on either approximation alone.

This reasoning applies to means. It does **not** apply to the temporal measures
in `temporal_features.py`, where frame rate genuinely matters — which is
precisely why extracting at the full rate is worth doing regardless.
