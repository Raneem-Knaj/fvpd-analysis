# Installation

## Why two environments

py-feat 0.5.1 depends on `nltools 0.5.1`, which hard-requires `numpy<1.24`. The
analysis stack (pandas 2.2, statsmodels 0.14, matplotlib 3.9) needs newer numpy.
These cannot coexist in one Python installation. Installing them together
produces:

```
ERROR: pip's dependency resolver does not currently take into account all the
packages that are installed.
nltools 0.5.1 requires numpy<1.24, but you have numpy 1.26.4 which is
incompatible.
```

The solution is two virtual environments. They never interact: extraction
writes CSV files, analysis reads them.

| Environment | Purpose | Scripts |
|---|---|---|
| `venv-extract` | video → AU time series | `extract_frames.py`, `extract_features.py`, `check_setup.py` |
| `venv-analysis` | everything else | `run_analysis.py`, `convergence.py`, `temporal_features.py`, `make_figures.py`, tests |

If you only ever start from a feature file and never touch video, you need
`venv-analysis` alone.

---

## Windows

Run these from the project folder (`C:\fvpd-analysis`).

### 1. Analysis environment

```cmd
python -m venv venv-analysis
venv-analysis\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
python tests\test_pipeline.py
deactivate
```

43 checks should pass.

### 2. Extraction environment

```cmd
python -m venv venv-extract
venv-extract\Scripts\activate
pip install --upgrade pip
pip install -r requirements-extract.txt
python -c "import feat; print('py-feat', feat.__version__)"
deactivate
```

It should print `py-feat 0.5.1`. Installation takes 15–25 minutes; it pulls in
PyTorch (~2 GB).

**Do not skip the import check.** `Successfully installed` is not sufficient
evidence: py-feat can install cleanly and still fail on import if a dependency
is too new. The check is what actually proves the environment works.

Every version in `requirements-extract.txt` is pinned to fix a specific,
verified import failure — the reasons are documented inside the file. Do not
relax them to "latest".

---

## macOS / Linux

Identical, except activation is `source venv-analysis/bin/activate` and
deactivation is the same `deactivate`.

---

## Which environment for which command

Activate the right one before each step. The prompt shows which is active.

```cmd
REM ---- extraction ----
venv-extract\Scripts\activate
python src\check_setup.py --videos "C:\path\to\videos" --personality data\questionnaires.xlsx
python src\extract_frames.py --videos "C:\path\to\videos" --limit 3
python src\extract_frames.py --videos "C:\path\to\videos"
deactivate

REM ---- analysis ----
venv-analysis\Scripts\activate
python src\convergence.py --personality data\questionnaires.xlsx
python src\temporal_features.py --personality data\questionnaires.xlsx
python src\run_analysis.py --features data\features_step01.csv --personality data\questionnaires.xlsx
python src\make_figures.py --features data\features_step01.csv --personality data\questionnaires.xlsx
deactivate
```

---

## Model downloads fail or extraction crashes on a model file

py-feat downloads pre-trained models on first use without verifying them.
Interrupted downloads produce truncated files that py-feat accepts, then fails
on later with errors such as `PytorchStreamReader failed reading zip archive`
or `pickle data was truncated`.

From the extraction environment:

```cmd
python src\repair_models.py --check
python src\repair_models.py
```

---

## Repairing a system Python you have already broken

If you installed `requirements.txt` into your base Python and it upgraded numpy
away from what py-feat needs, restore the older version there and move the
analysis into its own environment:

```cmd
pip install "numpy<1.24" --force-reinstall
python -c "import feat; print('py-feat OK', feat.__version__)"
```

Then create `venv-analysis` as above. Your base Python goes back to being the
extraction environment, and nothing further is installed into it.

You do not need to uninstall anything else. The pandas and matplotlib versions
pip left behind are newer than py-feat strictly needs, but py-feat does not
constrain them.

---

## Verifying the split worked

```cmd
venv-analysis\Scripts\activate
python -c "import numpy; print('analysis numpy', numpy.__version__)"
deactivate

venv-extract\Scripts\activate
python -c "import numpy, feat; print('extract numpy', numpy.__version__, '| py-feat', feat.__version__)"
deactivate
```

Expected: analysis numpy 1.26.x, extract numpy 1.23.x with py-feat 0.5.1.
Different numpy versions in the two environments is the point, not a problem.

---

## Notes

**`venv-analysis` and `venv-extract` are git-ignored.** Never commit them.

**A `torchvision`/`torch` version mismatch inside `venv-extract`** — for example
`torchvision 0.16.0 requires torch==2.1.0, but you have torch 2.12.1` — means an
older torchvision is left over from a previous install. Inside that environment:

```cmd
pip install --force-reinstall torch torchvision
```

Then confirm py-feat still imports.

**Do not put the project inside OneDrive.** The frame cache is thousands of
files and will be synced continuously, slowing extraction and consuming your
quota. `C:\fvpd-analysis` is a good location. Your videos can stay wherever
they are.
