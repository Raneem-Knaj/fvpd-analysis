# Reviewer requests → code → output

Every analysis requested by the reviewers, the command that produces it, and
where the result appears. Anyone can re-run the whole set from the deposited
data.

**Two commands reproduce every statistic and figure reported in the revised
manuscript, from the deposited participant-level dataset:**

```cmd
python src\run_analysis.py --features FVPD_participant_level.xlsx
python src\make_figures.py --features FVPD_participant_level.xlsx
```

`FVPD_participant_level.xlsx` is the pseudonymised, analysis-ready file from the
dataset record. It is self-contained: no second input file is needed, and it
contains no identifiers or media links.

Add `--quick` to skip the bootstrap resampling while testing.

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
| 2.4 | **Re-analyse at full frame rate** | `src\compare_sampling_rates.py` | `rate_comparison_measures.csv`, `rate_comparison_models.csv`, `rate_comparison_summary.txt`, `fig_rate_comparison.png` |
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

Everything the manuscript reports is there, computed from the deposited
participant-level file, so any number can be checked without running anything.

Two analyses are **not** included because they require the frame-level cache
(184,104 rows of per-frame AU intensities), which is not deposited: the
recordings were not consented for release, and the cache is derived directly
from them.

| Analysis | Requires | Status |
|---|---|---|
| Sampling-rate comparison, 6 fps vs 30 fps | deposited files only | **included** |
| Convergence across 5 intermediate rates | frame cache | depositor only |
| Temporal measures (velocity, dwell time, entropy) | frame cache | depositor only |

The comparison that matters for the reviewer's request — whether the reported
findings change between the original sampling and the full frame rate — is
included in full, for all 20 AUs, all three constructs and all 15 models, as
aggregate outputs. The two participant-level files it was computed from are
held in the dataset record under its access conditions, so a researcher granted
access can re-run the comparison; they are deliberately absent from this
repository.

### A note on the 6 fps figures

Three sets of numbers exist for the 6 fps analysis, and they differ for reasons
that are documented rather than competing:

| | *p* | ΔR² | Specification |
|---|---|---|---|
| As submitted | .011 | .067 | Exact age; 2-df increment (see above) |
| Corrected | .011 | .049 | Exact age; 1-df increment |
| In `rate_comparison_models.csv` | .0085 | .053 | **Banded** age; 1-df increment |

The first two differ only in how ΔR² was defined. The third additionally uses
the banded-age representation, so that both sides of the sampling-rate
comparison use the same covariate coding and the comparison is reproducible
from deposited data. The reported 30 fps result is *p* = .0046, ΔR² = .0619,
also on banded age.

---

## Full frame-rate re-analysis (2.4)

The extraction was re-run over every frame of all 103 recordings.

| | |
|---|---|
| Frames processed | 184,104 |
| Participants | 103 |
| Mean duration | 59.6 s (58.1–60.7) |
| Frame rate | 29.97 (29.84–30.06) |
| Face-detection rate | 99.96% |

The convergence analysis compares participant-level estimates at 30, 15, 10, 6
and 3 fps from that single extraction and re-estimates all 15 models at each
rate. Agreement between the two sampling rates varies markedly across action units:
slow, sustained actions are essentially invariant (AU06 *r* = .999, AU12
*r* = .993), while rapid transient actions differ substantially, most notably
AU43 (eye closure, *r* = .633). This is consistent with greater sampling
sensitivity for rapid transient AUs, whose duration can fall below the coarser
sampling interval; we report the pattern without claiming that temporal
dynamics alone account for it.

Because the constructs on which the hypotheses rest are composed of slow-varying
AUs, PAS agreed at *r* = .997 between the two sampling rates with an identical
mean. The reported interaction was robust to full-frame re-extraction and became
somewhat larger under the denser sampling (ΔR² .049 → .062; *p* .011 → .005).
With BH *q* = .068 it remains exploratory: robustness under re-extraction is not
confirmation, and no result survives correction for multiple comparisons.

All analyses in the revised manuscript use the full 30 fps extraction.

---

## Reproducing from raw video

This path is for the depositor only. It requires the original recordings and a
local questionnaire file holding depression, personality and demographic scores
keyed to the video filenames. Neither is deposited: the recordings were not
consented for release, and the questionnaire file carries direct identifiers.
Reviewers and reusers should start from `FVPD_participant_level.xlsx` instead,
which reproduces every reported statistic in under five minutes.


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
reproduces every reported statistic in under five minutes.
