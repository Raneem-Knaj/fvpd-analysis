# Changelog

## v1.0.1 — 2026-08-27

Documentation/governance update only; no statistical-analysis code or reference
result values changed.

- Updated `REVIEWER_MAP.md` to reflect the final data-deposit decision: only the
  full-frame (~30 fps) participant-level dataset is deposited.
- Clarified that the original 6-fps participant-level feature file is retained
  securely by the authors as provenance and is not deposited or public.
- Clarified the reproducibility boundary: primary revised-manuscript analyses are
  reproducible from the deposited full-frame dataset; the 6-vs-30-fps comparison
  is supplied as aggregate reference output but cannot be independently re-run
  from the deposited dataset alone.
- Corrected disclosure-control wording: age banding reduces unique
  age × sex × PHQ-9-severity cells from 19 participants to 8; it does not reduce
  them to zero.
- Switched the package citation metadata to the stable Zenodo concept DOI
  `10.5281/zenodo.22120732`; exact archived releases retain their own version DOI.
