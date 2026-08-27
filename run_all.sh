#!/usr/bin/env bash
# FVPD analysis pipeline - macOS / Linux
#
#   ./run_all.sh                          uses the synthetic dataset
#   ./run_all.sh myfile.csv               uses your own single file
#   ./run_all.sh feats.xlsx traits.xlsx   uses two files
set -euo pipefail

FEATURES="${1:-data/synthetic_FVPD.csv}"
PERSONALITY="${2:-}"

if [ ! -f "$FEATURES" ] && [ "$FEATURES" = "data/synthetic_FVPD.csv" ]; then
    echo "Generating the synthetic dataset..."
    python src/make_synthetic.py
fi
[ -f "$FEATURES" ] || { echo "ERROR: file not found: $FEATURES"; exit 1; }

echo "==================================================================="
echo "Input: $FEATURES"
echo "==================================================================="

if [ -z "$PERSONALITY" ]; then
    python src/run_analysis.py --features "$FEATURES"
    python src/make_figures.py --features "$FEATURES"
else
    python src/run_analysis.py --features "$FEATURES" --personality "$PERSONALITY"
    python src/make_figures.py --features "$FEATURES" --personality "$PERSONALITY"
fi

echo
echo "Done. See outputs/"
