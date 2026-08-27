# FVPD — Personality moderation of depression–facial action unit relationships

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)

Analysis code for **"Big Five Personality Traits as Moderators of Depression–Facial Action Unit Relationships in Naturalistic Free-Speech Video: An Exploratory Study"**.

The pipeline takes participant videos (or a ready-made feature file) and produces every table, figure, and statistic reported in the manuscript.

**It is not specific to our dataset.** Point it at any file with depression scores, Big Five scores, demographics, and facial action unit intensities, edit one dictionary in `config.py`, and it runs.

---

## For reviewers and editors

Every analysis requested in peer review, the command that produces it, and where
the result appears, are listed in **[REVIEWER_MAP.md](REVIEWER_MAP.md)**.

Two commands reproduce every statistic and figure in the revised manuscript's
primary full-frame analysis from the deposited dataset, in under five minutes:

```cmd
python src\run_analysis.py --features FVPD_participant_level.xlsx
python src\make_figures.py --features FVPD_participant_level.xlsx
```

`FVPD_participant_level.xlsx` is the pseudonymised, analysis-ready file obtained
from the dataset record. It contains everything the pipeline needs — identifiers,
depression and personality scores, banded age, AU measures and derived
constructs — in one file, so no second input is required.

---

## Quick start

```bash
git clone https://github.com/Raneem-Knaj/fvpd-analysis.git
cd fvpd-analysis
python -m venv venv-analysis
venv-analysis\Scripts\activate     # macOS/Linux: source venv-analysis/bin/activate
pip install -r requirements.txt
```

**Working from video?** py-feat needs its own environment — it depends on
`nltools`, which requires `numpy<1.24` and conflicts with the analysis stack.
See [INSTALL.md](INSTALL.md).

**Windows**

```cmd
run_all.bat
```

**macOS / Linux**

```bash
./run_all.sh
```

That runs the whole pipeline on the bundled synthetic dataset and writes results to `outputs/`. To confirm the installation is sound:

```cmd
python tests\test_pipeline.py
```

43 checks should pass.

---

## Running it on your own data

### One file containing everything

```cmd
python src\run_analysis.py --features mydata.csv
```

### Two files joined on a participant identifier

```cmd
python src\run_analysis.py --features au_features.xlsx --personality questionnaires.xlsx
```

### Starting from video

```cmd
REM py-feat needs a separate environment — see INSTALL.md
python -m venv venv-extract
venv-extract\Scripts\activate
pip install -r requirements-extract.txt

python src\extract_features.py --videos C:\path\to\videos --out features.csv --step 1
python src\run_analysis.py --features features.csv --personality questionnaires.xlsx
python src\make_figures.py --features features.csv --personality questionnaires.xlsx
```

Run a pilot first (`--limit 5`) before committing to a full extraction.

### Required columns

| Role | Default name | Notes |
|---|---|---|
| Participant ID | `Speaker ID` | must match across both files |
| Depression score | `PHQ-9` | continuous |
| Age | `Age` | continuous |
| Sex | `Gender` | `M` / `F` |
| Big Five | `Openness`, `Conscientiousness`, `Extraversion`, `Agreeableness`, `Neuroticism` | continuous |
| Action units | `AU01`, `AU02`, … `AU43` | 20 columns, intensities on 0–1 |

Matching is tolerant of case, spaces, punctuation, and line breaks, so `PHQ-9`, `PHQ 9`, and `phq9` all work, as does `Openness\n(O)`.

**Different column names?** Edit `COLUMN_MAP` in `config.py`. Nothing else needs to change:

```python
COLUMN_MAP = {
    "participant_id": "subject_code",
    "depression":     "BDI_total",
    "age":            "age_years",
    "sex":            "sex",
    "openness":       "BFI_O",
    ...
}
```

The pipeline works with any depression instrument, not only PHQ-9. If you use a different scale, update `SEVERITY_BANDS` in `config.py` too, or the categorical sensitivity analysis will band your scores incorrectly.

---

## What it computes

| Output | Contents |
|---|---|
| `Table1_Descriptives` | M, SD, range, skewness for every variable |
| `Severity_Distribution` | Counts per depression severity band |
| `Trait_Correlations` | Bivariate trait–depression correlations |
| `Composite_Reliability` | Cronbach's α and inter-item correlations for DFI, PAS, BAD |
| `Component_Correlations` | Each component AU against depression |
| `Table2_Moderation` | 15 models with **95% CIs**, uncorrected *p*, **Benjamini–Hochberg *q***, **Bonferroni *p***, ΔR², *f*² |
| `Covariate_Summary` | Where age and sex reached significance |
| `Simple_Slopes` | Conditional effects at ±1 SD with CIs |
| `Johnson_Neyman` | Both roots, integer cut-point, **bootstrap CI for the boundary** |
| `DeltaR2_Bootstrap` | Bootstrap CI for the effect size |
| `Sensitivity_Summary` | Minimum detectable effect for this design |
| `Replication_Planning` | Required N under three effect-shrinkage scenarios |
| `SuppS1_Individual_AUs` | The moderation repeated on each of the 20 AUs |
| `SuppS2_Linearity` | Quadratic and categorical specifications of the predictor |
| `Variance_Decomposition` | Which predictors drive model fit |
| `Cross_Validation` | K-fold R², to test for overfitting |

Everything is written to `outputs/results.xlsx` (one sheet per table) and as individual CSVs. Figures go to `outputs/figures/` as 300 dpi PNG and vector PDF.

---

## Design decisions worth knowing about

**Sensitivity analysis, not post-hoc power.** Observed power computed from an effect you have already estimated is a monotone transformation of the *p*-value and carries no information beyond it: a significant result necessarily yields moderate-to-high observed power, and a non-significant one necessarily yields low observed power ([Hoenig & Heisey, 2001, *The American Statistician* 55(1), 19–24](https://doi.org/10.1198/000313001300339897)). The pipeline reports the design-based question instead — *what is the smallest effect this design could have detected?* — which does not depend on the result obtained.

**Bootstrap CI for the Johnson–Neyman boundary.** The boundary is a sample estimate, and reporting it as a point value implies a precision the data do not support. In our data the point estimate is 10.59 with a bootstrap 95% CI of [9.00, 12.06]; the proportion of the sample falling above the boundary varies widely across that interval. We therefore report the boundary with its interval and do not quote a fixed proportion or treat it as a clinical cut-off. The figures draw the interval explicitly.

**Both J-N roots are reported.** The Johnson–Neyman equation is quadratic. Roots falling outside the possible scale range are flagged as uninterpretable rather than silently dropped.

**Coefficients are labelled `b`, not `β`.** They are unstandardised.

**Multiplicity is reported, never hidden.** Every table carries uncorrected *p*, BH *q*, and Bonferroni *p* side by side, plus the family-wise error rate for the family of tests. No result in this study survives either correction, and the findings are described as exploratory throughout.

**Participant-level data are never in this repository.** Only aggregate outputs and the synthetic dataset are public. The final full-frame participant-level file is held in the dataset record under its access conditions. The original 6-fps participant-level feature file is retained securely by the authors as analysis provenance and is not deposited. `python src/check_repo_safety.py` enforces the public-repository boundary by inspecting file content rather than filenames, and should be run before every commit.

**Age is deposited in bands.** Exact age combined with sex and PHQ-9 severity band left 19 of 103 participants in a unique cell; three-year age bands reduce this to 8 rather than eliminating unique cells. The pipeline uses band midpoints as the age covariate. `reference_outputs/age_banding_sensitivity.csv` reports all 15 models under both specifications: the largest difference in any interaction coefficient is 0.00007 and no result changes significance status.

**Stored DVs are preferred over recomputed ones.** If your file already contains DFI/PAS/BAD columns they are used as-is, so results reproduce exactly rather than shifting because AU values were rounded on export. Pass `recompute_dvs=True` to `load_dataset` to override.

**`BAD` was called `FEV`.** Renamed in revision. It is the SD *across* the 20 already-time-averaged AU means — a **between-AU dispersion** measure. It contains no temporal information, and the previous name implied otherwise. Files with an `FEV` column are still read correctly.

---

## Repository layout

```
fvpd-analysis/
├── config.py                  all constants + COLUMN_MAP
├── requirements.txt
├── run_all.bat                Windows
├── run_all.sh                 macOS / Linux
├── REVIEWER_MAP.md            reviewer request -> command -> output
├── FRAME_RATE_ANALYSIS.md     how to run the full 30 fps analysis
├── INSTALL.md                 two-environment setup
├── src/
│   ├── fvpd.py                core library (import this from notebooks)
│   ├── extract_features.py    videos -> AU feature file (participant means)
│   ├── extract_frames.py      videos -> cached frame-level time series
│   ├── run_analysis.py        feature file -> all tables
│   ├── convergence.py         frame-rate convergence analysis
│   ├── temporal_features.py   genuinely temporal measures (exploratory)
│   ├── make_figures.py        publication figures
│   ├── compare_sampling_rates.py  6 fps vs 30 fps comparison
│   ├── check_repo_safety.py   pre-commit guard against data leakage
│   ├── make_synthetic.py      synthetic participant-level dataset
│   └── make_synthetic_frames.py  synthetic frame-level data, for testing
├── data/
│   └── synthetic_FVPD.csv     runnable stand-in for restricted data
├── outputs/                   generated (git-ignored)
└── tests/
    └── test_pipeline.py       43 statistical checks
```

Use the library directly if you prefer:

```python
import sys; sys.path.insert(0, "src")
import fvpd

df = fvpd.load_dataset("data/synthetic_FVPD.csv")
results = fvpd.moderation_table(df)
jn = fvpd.johnson_neyman(df, "PAS", "N", n_boot=5000)
```

---

## Data availability

The final full-frame participant-level dataset is **restricted**. Participants did not consent to release of the facial video or audio recordings; those are excluded entirely and are not available under any circumstances. The original 6-fps participant-level feature file is retained securely by the authors as analysis provenance and is not part of the Enlighten deposit. Aggregate 6-vs-30-fps comparison outputs are included in `reference_outputs/`, but that comparison cannot be independently re-run from the deposited full-frame file alone.

A DOI has been reserved for the derived dataset at the University of Glasgow's Enlighten: Research Data repository (10.5525/gla.researchdata.2400). The record is not yet live; this section will be updated once deposit is finalised and the access classification confirmed.

`data/synthetic_FVPD.csv` exists so the code is runnable regardless: 103 rows with the same schema, ranges, and approximate marginals, generated from published aggregate statistics under a fixed seed.

> It exercises every code path. **It does not reproduce the published estimates and must not be cited as though it did.**

---

## Provenance

This code reproduces the results reported in the manuscript. It is a **reconstruction**: the original analysis scripts were lost, and this implementation was rebuilt from the documented methodology and verified to reproduce the archived estimates exactly.

The distinction matters and should be preserved wherever this repository is described. The statistical routines are verified against the archived feature values. The extraction step (`extract_features.py`) implements the documented procedure but has not been bit-verified against the original run.

---

## Performance

| Step | Time |
|---|---|
| `run_analysis.py --quick` | ~5 s |
| `run_analysis.py` (5,000 bootstrap resamples) | ~2–4 min |
| `make_figures.py` | ~1–3 min |
| `test_pipeline.py` | ~30 s |
| `extract_features.py`, 100 videos at 6 fps | 1–3 h GPU / 4–8 h CPU |
| `extract_frames.py`, 100 videos at 30 fps | 3–8 h GPU / 12–24 h CPU |
| `convergence.py` (from cached frames) | ~5 min |
| `temporal_features.py` (from cached frames) | ~2 min |

Use `--quick` while iterating; drop it for final results.

---

## Troubleshooting

**`Could not find the X column`** — your column names differ from `COLUMN_MAP`. The error lists the columns actually present; copy the right name into `config.py`.

**`no participants matched between the two files`** — the identifier columns share no values. Check for trailing spaces or case differences.

**`py-feat is not installed`** — only needed for video extraction: `pip install py-feat==0.5.1`.

**Results differ slightly from published values** — check whether your file contains stored DFI/PAS/BAD columns. Recomputing them from AU values rounded on export shifts estimates in the fourth decimal place.

**Bootstrap is slow** — use `--quick` during development. The full run is only needed for final results.

---

## Citation

Stable software concept DOI: **10.5281/zenodo.22120732**. For an exact archived release, use the version-specific DOI shown on that Zenodo version record.

```bibtex
@software{knaj_fvpd_analysis,
  author = {Knaj, Raneem and Le Kernec, Julien},
  title  = {FVPD: Analysis code for Big Five moderation of
            depression--facial action unit relationships},
  year   = {2026},
  doi    = {10.5281/zenodo.22120732},
  url    = {https://github.com/Raneem-Knaj/fvpd-analysis},
  note   = {Code reproducing the results reported in the associated
            manuscript; reconstructed and verified against archived
            feature values.}
}
```

## Licence

Code: [MIT](LICENSE). Documentation and generated outputs: CC BY 4.0.

## Contact

Raneem Knaj — James Watt School of Engineering, University of Glasgow
[ORCID 0009-0009-6458-9604](https://orcid.org/0009-0009-6458-9604)
