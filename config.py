"""
config.py — Study constants and column mapping.

To run this pipeline on a DIFFERENT dataset, edit COLUMN_MAP below. Nothing
else needs to change: every script reads its column names from here.
"""
from pathlib import Path

# ============================================================================
# PATHS
# ============================================================================
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUTS = ROOT / "outputs"
FIGURES = OUTPUTS / "figures"

for _p in (DATA, OUTPUTS, FIGURES):
    _p.mkdir(parents=True, exist_ok=True)

# ============================================================================
# COLUMN MAPPING — edit this section to use your own dataset
# ============================================================================
# Left side  = the internal name the pipeline uses (do not change).
# Right side = the column name in YOUR file. Case-insensitive; punctuation,
#              spaces and line breaks are ignored when matching, so "PHQ-9",
#              "PHQ 9" and "phq9" all match "PHQ-9".
# Defaults match the deposited analysis-ready file
# (FVPD_participant_level.xlsx), which is self-contained.
COLUMN_MAP = {
    "participant_id": "participant_id",
    "depression":     "phq9_total",
    "age":            "age_band",
    "sex":            "sex",
    "openness":       "bfi_openness",
    "conscientiousness": "bfi_conscientiousness",
    "extraversion":   "bfi_extraversion",
    "agreeableness":  "bfi_agreeableness",
    "neuroticism":    "bfi_neuroticism",
}

# Age is deposited as three-year bands for disclosure control. The pipeline
# converts each band to its midpoint for use as a continuous covariate.
# Set to None if your file holds exact age in years.
AGE_BAND_MIDPOINTS = {"18-20": 19.0, "21-22": 21.5, "23-25": 24.0}

# Value in the sex column that denotes male (used to build the 0/1 covariate).
MALE_CODE = "M"

# ============================================================================
# ACTION UNITS
# ============================================================================
AU_COLUMNS = [
    "AU01", "AU02", "AU04", "AU05", "AU06", "AU07", "AU09", "AU10",
    "AU11", "AU12", "AU14", "AU15", "AU17", "AU20", "AU23", "AU24",
    "AU25", "AU26", "AU28", "AU43",
]

AU_LABELS = {
    "AU01": "Inner brow raiser",   "AU02": "Outer brow raiser",
    "AU04": "Brow lowerer",        "AU05": "Upper lid raiser",
    "AU06": "Cheek raiser",        "AU07": "Lid tightener",
    "AU09": "Nose wrinkler",       "AU10": "Upper lip raiser",
    "AU11": "Nasolabial deepener", "AU12": "Lip corner puller",
    "AU14": "Dimpler",             "AU15": "Lip corner depressor",
    "AU17": "Chin raiser",         "AU20": "Lip stretcher",
    "AU23": "Lip tightener",       "AU24": "Lip pressor",
    "AU25": "Lips part",           "AU26": "Jaw drop",
    "AU28": "Lip suck",            "AU43": "Eyes closed",
}

# ============================================================================
# DEPENDENT VARIABLES
# ============================================================================
# DFI = mean of four depression-associated AUs
DFI_AUS = ["AU01", "AU04", "AU15", "AU17"]

# PAS = 1 - mean of the two Duchenne smile markers
PAS_AUS = ["AU06", "AU12"]

# BAD = SD across the 20 participant-mean AU intensities (ddof=1).
# Renamed from "FEV" in revision: this is BETWEEN-AU dispersion, computed on
# values already averaged over time. It contains no temporal information.
BAD_DDOF = 1

DVS = ["DFI", "PAS", "BAD"]
DV_LABELS = {
    "DFI": "Depressive Facial Index",
    "PAS": "Positive Affect Suppression",
    "BAD": "Between-AU Dispersion",
}

# ============================================================================
# TRAITS
# ============================================================================
TRAITS = ["O", "C", "E", "A", "N"]
TRAIT_LABELS = {
    "O": "Openness", "C": "Conscientiousness", "E": "Extraversion",
    "A": "Agreeableness", "N": "Neuroticism",
}
TRAIT_KEYS = {
    "O": "openness", "C": "conscientiousness", "E": "extraversion",
    "A": "agreeableness", "N": "neuroticism",
}

# Possible range of each trait score. BFI-2-XS: 3 items x 1-5 Likert = 3-15.
TRAIT_MIN, TRAIT_MAX = 3, 15

# ============================================================================
# INFERENCE
# ============================================================================
ALPHA = 0.05
N_PREDICTORS = 5          # depression, trait, interaction, sex, age
TARGET_POWER = 0.80
N_BOOTSTRAP = 5000
RANDOM_SEED = 20250624
CV_FOLDS = 5

# Probe interactions below this threshold with simple slopes and Johnson-Neyman.
PROBE_THRESHOLD = 0.10

# Effect-size shrinkage scenarios for replication planning. A first
# significant finding selected on significance overestimates the true effect,
# so replication should be powered on a deliberately shrunken estimate.
SHRINKAGE_SCENARIOS = [1.0, 0.7, 0.5]

# PHQ-9 severity bands (Kroenke et al., 2001)
SEVERITY_BANDS = [
    (0, 4, "Minimal (0-4)"),
    (5, 9, "Mild (5-9)"),
    (10, 14, "Moderate (10-14)"),
    (15, 19, "Moderately severe (15-19)"),
    (20, 27, "Severe (20-27)"),
]

# ============================================================================
# PROVENANCE OF THE REPORTED ANALYSIS
# ============================================================================
# The results in the revised manuscript come from a full-rate extraction of all
# 103 recordings:
#
#   frames processed      184,104
#   mean duration         59.6 s   (58.1-60.7)
#   frame rate            29.97    (29.84-30.06)
#   face-detection rate   99.96%
#   extraction cost       ~3.9 s per frame on a laptop CPU (~200 h total),
#                         distributed across multiple machines
#
# Starting from the deposited feature file instead reproduces every reported
# statistic in under five minutes.
# ============================================================================

# ============================================================================
# EXTRACTION (only used by src/extract_features.py)
# ============================================================================
PYFEAT_VERSION = "0.5.1"
FACE_DETECTOR = "retinaface"
LANDMARK_MODEL = "mobilefacenet"
AU_MODEL = "xgb"
EMOTION_MODEL = "resmasknet"
FACE_CONFIDENCE_THRESHOLD = 0.85
FRAME_STEP = 1            # 1 = every frame (30 fps). The revised manuscript
                          # is based on full-rate extraction, so this is the
                          # default. Pass --step 5 to reproduce the ~6 fps
                          # sampling used in the originally submitted version.
MIN_VALID_FRAMES = 30
