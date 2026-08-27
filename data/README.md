# data/

## synthetic_FVPD.csv

A synthetic dataset with the same schema, variable ranges, and approximate
marginal distributions as the real study data, generated from published
aggregate statistics under a fixed seed (`config.RANDOM_SEED`).

**It exercises every code path. It does NOT reproduce the published estimates
and must never be cited as though it did.**

Regenerate or resize it:

```
python src/make_synthetic.py
python src/make_synthetic.py --n 250 --seed 99
```

## Your own data

Place your files here (or anywhere) and pass the path:

```
python src/run_analysis.py --features data/mydata.csv
```

`.gitignore` excludes `data/*.xlsx` and `data/raw/` so that real participant
data cannot be committed by accident. Check `git status` before your first
commit regardless.

## Never commit

- Files containing participant names or other direct identifiers
- Video or audio recordings
- Linkage keys mapping pseudonyms to identities
