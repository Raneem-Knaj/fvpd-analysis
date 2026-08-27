# reference_outputs/

Every table and figure reported in the revised manuscript, produced by this
pipeline from the deposited participant-level dataset.

They are included so a reader can check any reported number without running
anything, and so anyone who does run the pipeline can confirm they obtained the
same result.

```cmd
python src\run_analysis.py --features FVPD_participant_level.xlsx
python src\make_figures.py --features FVPD_participant_level.xlsx
```

---

## Age: which figure to report

**`Table1_Descriptives.csv` does not report the ages of the sample.** Its age row
describes the band midpoints used as a regression covariate, and is labelled as
such. Reporting those statistics as sample demographics would misstate the
sample.

True sample age is in `Sample_Age_Descriptives.csv`, computed from the exact-age
record:

| | |
|---|---|
| **Sample age (report this)** | M = 21.71, SD = 1.87, range 18–25 |
| Band midpoints (covariate only) | M = 21.91, SD = 2.33, range 19–24 |

The manuscript reports the former in Table 1 and the Participants section, and
uses the latter only as a covariate. `Sample_Age_Descriptives.csv` holds
aggregate statistics only, so the published figure remains verifiable without
releasing any participant's age.

---

## Age banding

Age is deposited in three-year bands as a disclosure-control measure agreed with
the University of Glasgow Research Data Management team: exact age combined with
sex and PHQ-9 severity band left 19 of 103 participants in a unique cell.

Age enters the models only as a covariate, so this affects the interaction
estimates negligibly. `age_banding_sensitivity.csv` reports all 15 models under
both specifications:

| | exact age | banded age |
|---|---|---|
| Neuroticism × PHQ-9 → PAS, *b* | −0.00157 | −0.00162 |
| *p* | .0058 | .0046 |
| ΔR² | .0578 | .0619 |

Across all 15 models the largest difference in any interaction coefficient is
0.00007, and **no result changes significance status**. The values in this
folder — those from the banded file — are the ones the manuscript reports, so
that what is reported is exactly what a reader can reproduce.

---

## Sampling-rate comparison

The sampling-rate comparison was performed to address the reviewer's concern
about the original temporal downsampling. It compares the final 30-fps features
with the original 6-fps participant-level feature file retained securely by the
authors as analysis provenance. The original 6-fps participant-level file is
**not** part of the Enlighten deposit and is not public.

Accordingly, the 6-vs-30-fps comparison cannot be independently re-run from the
deposited full-frame dataset alone. The aggregate comparison outputs are included
here so the reported robustness results can be inspected directly.

Agreement between the two extractions varies across action units: PAS *r* = .997
with an identical mean, DFI *r* = .996, and the lowest agreement at AU43 (eye
closure, *r* = .633). This pattern is consistent with greater sampling sensitivity
for rapid transient AUs; we do not claim that temporal dynamics alone account for
the differences. No model changes nominal significance status between rates.

For provenance, the comparison can be re-run only by an authorised holder of the
retained original 6-fps feature file using `src/compare_sampling_rates.py`.

---

## Contents

| File | Contents |
|---|---|
| `Table1_Descriptives.csv` | Descriptive statistics (age row = band midpoints, see above) |
| `Sample_Age_Descriptives.csv` | **True sample age** (aggregate) — the figure Table 1 should report |
| `Table2_Moderation.csv` | The 15 models: coefficients, 95% CIs, uncorrected *p*, BH *q*, Bonferroni *p*, ΔR², *f*² |
| `Simple_Slopes.csv` | Conditional effects at ±1 SD with CIs |
| `Johnson_Neyman.csv` | Both roots, integer cut-point, bootstrap CI |
| `DeltaR2_Bootstrap.csv` | Bootstrap CIs for effect sizes |
| `Composite_Reliability.csv` | Cronbach's α for DFI, PAS, BAD |
| `Component_Correlations.csv` | Component AUs against depression |
| `Sensitivity_Summary.csv` | Minimum detectable effect for this design |
| `Replication_Planning.csv` | Required N under three shrinkage assumptions |
| `SuppS1_Individual_AUs.csv` | Moderation repeated on each of the 20 AUs |
| `SuppS2_Linearity.csv` | Quadratic and categorical specifications |
| `Variance_Decomposition.csv` | What drives model fit |
| `Cross_Validation.csv` | K-fold R², testing for overfitting |
| `Covariate_Summary.csv` | Where age and sex reached significance |
| `Trait_Correlations.csv` | Bivariate trait–depression correlations |
| `Severity_Distribution.csv` | PHQ-9 severity bands |
| `age_banding_sensitivity.csv` | All 15 models under exact vs banded age |
| `rate_comparison_measures.csv` | 6 fps vs 30 fps agreement for all 20 AUs and 3 constructs |
| `rate_comparison_models.csv` | All 15 models fitted at each sampling rate |
| `rate_comparison_summary.txt` | Narrative summary of the sampling-rate comparison |
| `figures/` | Figures 1–4 and the rate comparison, 300 dpi PNG and vector PDF |

All files in this folder are aggregate statistics. They contain no
participant-level values and no identifiers.

Run `python src/check_repo_safety.py` before committing: it inspects file
content rather than filenames, examines staged and untracked files alike, and
refuses any file carrying participant-level data.
