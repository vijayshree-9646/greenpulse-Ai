"""GreenPulse AI - ML phase 2 (offline, reproducible analysis pipeline).

Kept separate from ``app``: the pipeline trains and validates the models offline and saves
its outputs to backend/data/ml, which the API (app/engine.py) only reads.
"""

import os

# The pipeline only writes figures to files. Without this, matplotlib.pyplot (used by SHAP's
# summary plots) picks the interactive Tk backend on Windows, and Tk objects finalised from
# worker threads abort the whole run ("Tcl_AsyncDelete: async handler deleted by the wrong thread").
# Colab is headless already, so this changes no result. MPLBACKEND set by the user still wins.
os.environ.setdefault("MPLBACKEND", "Agg")
