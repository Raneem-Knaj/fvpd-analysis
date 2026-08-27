# Reviewer requests → code → output

This document maps each reviewer request to the corresponding analysis, code path,
and output. The revised manuscript uses the full-frame (~30 fps) extraction as the
primary analysis throughout.

The deposited participant-level dataset contains the final full-frame analysis file
only. The original 6-fps participant-level feature file is retained securely by the
authors as analysis provenance and is **not** part of the Enlighten deposit or the
public code repository.

**Two commands reproduce every statistic and figure reported in the revised
manuscript from the deposited participant-level dataset:**

```cmd
python src\run_analysis.py --features FVPD_participant_level.xlsx
python src\make_figures.py --features FVPD_participant_level.xlsx
```

`FVPD_participant_level.xlsx` is the pseudonymised, analysis-ready file from the
dataset record. It is self-contained for the revised manuscript analyses and contains
no direct identifiers or media links.

Add `--quick` to skip bootstrap resampling while testing.

---

## Reviewer 1

| # | Request | Command | Output |
|---|---|---|---|
| 1.1 | Speech content valence confound | — | Discussion; no analysis possible without transcripts |
| 1.2 | Temporal dynamics discarded by averaging | `src\temporal_features.py` *(requires the frame cache)* | Construct renamed FEV → BAD; temporal measures discussed as future work |
| 1.3 | BFI-2-XS internal consistency | *not computable* | Item-level responses were not retained; stated as a limitation |
| 1.5 | Methodological triangulation | — | Roadmap in Discussion; not implemented in this revision |
| 1.6 | Type I error inflation | `src\run_analysis.py` | `Table2_Moderation.csv` — BH *q* and Bonferroni *p* columns |
| 1.7 | APA 7 citation format | — | Declined: *Scientific Reports* uses numbered citations |
| 1.8 | **95% CIs for coefficients and effect sizes** | `src\run_analysis.py` | `Table2_Moderation.csv` (`CI_lower`, `CI_upper`); `DeltaR2_Bootstrap.csv` |
| 1.9 | Causal language | — | Manuscript text only |
| 1.10 | Redundancy, terminology | — | Manuscript text only |
| 1.11 | Limitations placed earlier | — | Manuscript structure |

---

## Reviewer 2

| # | Request | Command | Output |
|---|---|---|---|
| 2.1 | **Multiple-comparison correction** | `src\run_analysis.py` | `Table2_Moderation.csv` — both corrections reported for all 15 tests |
| 2.2 | **Power analysis** | `src\run_analysis.py` | `Sensitivity_Summary.csv`, `Replication_Planning.csv` — sensitivity analysis replaces post-hoc power (see note below) |
| 2.3a | **Composite reliability (Cronbach's α)** | `src\run_analysis.py` | `Composite_Reliability.csv` |
| 2.3b | **AU06 / AU12 correlation and individual-AU analyses** | `src\run_analysis.py` | `Component_Correlations.csv`, `SuppS1_Individual_AUs.csv` |
| 2.3c | **FEV operationalisation** | — | Renamed BAD; the distinction from temporal variability is stated in Methods |
| 2.4 | **Re-analyse at full frame rate** | Full-frame extraction and moderation re-analysis completed; `src\compare_sampling_rates.py` documents the 6-vs-30-fps comparison using the securely retained original 6-fps feature file | `rate_comparison_measures.csv`, `rate_comparison_models.csv`, `rate_comparison_summary.txt`, `fig_rate_comparison.png` |
| 2.5 | **PHQ-9 non-linearity** | `src\run_analysis.py` | `SuppS2_Linearity.csv` — quadratic and categorical models |
| 2.6 | Medication status | — | Discussion; not measured |
| 2.7 | **Johnson–Neyman boundary CI** | `src\run_analysis.py` | `Johnson_Neyman.csv` — 5,000-resample bootstrap CI |
| 2.8 | Alphabetical trait classification | — | Removed from data and manuscript |
| 2.9 | **High R² for DFI models** | `src\run_analysis.py` | `Variance_Decomposition.csv`, `Cross_Validation.csv` |
| 2.10 | Device variability | — | Discussion |
| 2.11 | **Figures 1–4** | `src\make_figures.py` | `outputs\figures\*.png` and `*.pdf`, 300 dpi |
| 2.12 | Trait–PHQ-9 correlations | `src\run_analysis.py` | `Trait_Correlations.csv` |
| 2.13 | Reference updates | — | Manuscript references |
| 2.14 | Severity distribution | `src\run_analysis.py` | `Severity_Distribution.csv` |

---

## Two requests answered differently from the way they were phrased

### 2.2 — Post-hoc power

The reviewer asked for post-hoc power computed from the observed effect sizes.
We report a **sensitivity analysis** instead.

Observed power computed from an effect that has already been estimated is a
monotone transformation of the *p*-value: a significant result necessarily
yields moderate-to-high observed power and a non-significant one necessarily
yields low observed power, irrespective of the true effect. It therefore cannot
support any inference about whether a study was underpowered
([Hoenig & Heisey, 2001, *The American Statistician* 55(1), 19–24](https://doi.org/10.1198/000313001300339897)).

The sensitivity analysis answers a question that does not depend on the result
obtained: *given this design, what is the smallest effect it could have
detected?* The answer, ΔR² ≥ .055, is **less favourable** to the manuscript than
the post-hoc figures would have been, and is reported for that reason.

The reviewer's underlying concern — that null results were over-interpreted —
is fully accepted and addressed.

### Provenance of the ΔR² correction

The ΔR² values in the reviewer's request (.067 and .047) were taken from the
submitted manuscript. They are not arithmetic errors: they correspond exactly to
a **two-degree-of-freedom** increment in which the trait main effect and the
interaction were entered together, rather than the one-degree-of-freedom
increment for the interaction alone that the Methods describe and that β₃ tests.

| Model | Neuroticism × PAS | Openness × DFI |
|---|---|---|
| R², depression + covariates | .2265 | .4335 |
| R², + trait | .2443 | .4643 |
| R², + trait + interaction | .2936 | .4808 |
| Increment for trait alone | .0177 | .0308 |
| **Increment for interaction alone (1 df) — correct** | **.0494** | **.0165** |
| Increment for both together (2 df) — as submitted | **.0671** | **.0473** |

Both submitted values are reproduced to three decimal places by the 2-df
specification, in both models. The reported ΔR² therefore did not correspond to
the effect being tested. The Methods specify that Step 1 includes the trait main
effect, so the correct increment isolates the interaction, and that is what
`Table2_Moderation.csv` now reports.

The same correction has been applied to the full-rate analysis on which the
revision is based.

### 1.7 — APA 7 citation format

*Scientific Reports* is a Nature Portfolio journal and specifies numbered
citations. Converting to author–date format would place the manuscript outside
the journal's requirements. The reviewer's substantive concern about statistical
reporting standards is addressed in full: 95% confidence intervals for all
coefficients, bootstrap intervals for effect sizes, and exact *p*-values
throughout.

---

## One request that cannot be met

### 1.3 — BFI-2-XS internal consistency

Item-level questionnaire responses were not retained in the analysis dataset;
only domain sums are available. Cronbach's α and McDonald's ω therefore cannot
be computed for this sample. This is stated plainly in the Methods as a
limitation of the dataset rather than omitted.

The likely direction of the resulting bias is nonetheless reported: measurement
error in a moderator would generally be expected to attenuate interaction
estimates and reduce power to detect moderation. The null results are therefore
correspondingly less informative than they would be under a more reliable
instrument. We do not claim that attenuation is guaranteed in every
circumstance, and we draw no inference from it about the reported interaction
beyond noting that low moderator reliability works against detection rather than
in favour of it.

Internal consistency **was** computed where the data allow it — for the AU
composites (`Composite_Reliability.csv`).

---

## What is and is not in `reference_outputs/`

All statistics and figures reported in the revised manuscript's primary
full-frame analysis are included as aggregate reference outputs and can be
reproduced from the deposited 30-fps participant-level dataset.

The original 6-fps participant-level feature file is retained securely by the
authors as analysis provenance and is not part of the deposited dataset. It is
not publicly released and is not required to reproduce the revised manuscript,
which uses the full-frame extraction throughout.

| Analysis | Data required | Status |
|---|---|---|
| Revised 30-fps manuscript analyses | deposited 30-fps participant-level file | **fully reproducible** |
| Sampling-rate comparison, 6 fps vs 30 fps | retained original 6-fps features + final 30-fps features | **aggregate comparison outputs provided** |
| Convergence across intermediate sampling rates | frame-level cache | depositor only |
| Temporal measures (velocity, dwell time, entropy) | frame-level cache | depositor only |

The sampling-rate comparison was performed to address the reviewer's concern
about the original temporal downsampling. Aggregate results for all 20 AUs, the
three composite measures and all 15 moderation models are provided in
`reference_outputs/`. These outputs document whether the substantive conclusions
changed after full-frame re-extraction.

The underlying original 6-fps participant-level feature file is retained by the
authors but is not deposited because it is not part of the final analysis dataset
reported in the revised manuscript. Accordingly, the 6-vs-30-fps comparison
itself cannot be independently re-run from the deposited dataset alone; the
deposited 30-fps file reproduces the revised manuscript analyses.

### A note on the 6 fps figures

Three sets of numbers exist for the 6-fps analysis, and they differ for documented
reasons rather than representing competing analyses:

| | *p* | ΔR² | Specification |
|---|---|---|---|
| As submitted | .011 | .067 | Exact age; 2-df increment (see above) |
| Corrected | .011 | .049 | Exact age; 1-df increment |
| In `rate_comparison_models.csv` | .0085 | .053 | **Banded** age; 1-df increment |

The first two differ only in how ΔR² was defined. The third additionally uses the
banded-age representation, so that both sides of the sampling-rate comparison use
the same covariate coding. The reported 30-fps result is *p* = .0046,
ΔR² = .0619, also using banded age.

The banded-age 6-fps comparison was generated from the securely retained original
6-fps participant-level feature file. That file is preserved as analysis
provenance but is not included in the Enlighten deposit.

### Age covariate and disclosure-control representation

Exact age is used only for the published aggregate sample description
(*M* = 21.71, *SD* = 1.87, range 18–25). The deposited participant-level file
uses three-year age bands as a disclosure-control measure. For regression,
age-band midpoints are used as the age covariate.

`age_banding_sensitivity.csv` compares all 15 moderation models under exact-age
and banded-age coding. No model changes nominal significance status, and the
maximum absolute change in an interaction coefficient is 0.00007.

`Sample_Age_Descriptives.csv` provides the non-disclosive aggregate exact-age
summary used in the manuscript. Midpoint-based descriptives in the analysis
pipeline are explicitly labelled as covariate descriptives and are not reported
as sample-age characteristics.

---

## Full frame-rate re-analysis (2.4)

The extraction was re-run over every available frame of all 103 recordings.

| | |
|---|---|
| Frames processed | 184,104 |
| Participants | 103 |
| Mean duration | 59.6 s (58.1–60.7) |
| Frame rate | 29.97 (29.84–30.06) |
| Overall face-detection rate | 99.96% |

The public sampling-rate comparison contrasts the original reduced-rate
participant-level features with the final full-frame features. Agreement between
the two sampling rates varies across action units: AU06 and AU12 agree closely
between 6 and 30 fps, while AU43 shows substantially lower agreement. This pattern
is consistent with greater sampling sensitivity for rapid transient AUs; we do
not claim that temporal dynamics alone account for the differences.

PAS agreed at *r* = .997 between the two sampling rates with an identical mean.
The Neuroticism × depression interaction on PAS remained in the same direction and
was somewhat larger under the denser sampling. In the banded-age comparison used
for the reproducibility analysis, ΔR² changed from .053 at 6 fps to .062 at 30 fps
and *p* changed from .0085 to .0046. No model changed nominal significance status
across the 15 moderation models.

With BH *q* = .068 in the final 30-fps analysis, the interaction remains
exploratory: robustness under re-extraction is not confirmation, and no result
survives correction for multiple comparisons.

All primary analyses in the revised manuscript use the full 30-fps extraction.
The original 6-fps analysis is retained only as a robustness/provenance comparison.

---

## Reproducing from raw video

This path is for the depositor only. It requires the original recordings and a
local questionnaire file holding depression, personality and demographic scores
keyed to the video filenames. Neither is deposited: the recordings were not
consented for release, and the questionnaire file carries direct identifiers.

Reviewers and reusers should start from `FVPD_participant_level.xlsx`, which
reproduces the complete primary full-frame analysis reported in the revised
manuscript in under five minutes.

```cmd
REM extraction environment
python src\check_setup.py --videos "<folder>" --personality data\questionnaires.xlsx
python src\repair_models.py --check
python src\extract_frames.py --videos "<folder>"

REM analysis environment
python src\convergence.py --personality data\questionnaires.xlsx
python src\temporal_features.py --personality data\questionnaires.xlsx
```

See `INSTALL.md` for the two-environment setup and `FRAME_RATE_ANALYSIS.md` for
the extraction workflow.

Extraction requires approximately 3.9 s per frame on a standard laptop CPU,
amounting to roughly 200 hours for the complete dataset; it was distributed
across multiple machines. Starting from `FVPD_participant_level.xlsx` instead
reproduces the complete primary full-frame manuscript analysis in under five
minutes.
