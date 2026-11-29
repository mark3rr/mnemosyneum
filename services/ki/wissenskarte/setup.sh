#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- set up the projection venv of the knowledge map (ADR-0122)
# -----------------------------------------------------------------------------
# File  : services/ki/wissenskarte/setup.sh (package template)
#         Called by the installer (phase python); creates the venv.
# Why   : the 2D projection (scripts/rag/wissenskarte_projektion.py) wants
#         UMAP (scikit-learn/umap-learn) for the nicest local structure.
#         These packages can't be kept in the system Python (Debian 12,
#         PEP 668: pip is externally managed) -- without them the projection falls
#         back to the numpy PCA branch. A venv of its own decouples the
#         heavy packages cleanly from the system.
# Where : generated/wissenskarte/venv -- REPRODUCIBLE and therefore deliberately NOT
#         in the package/Git (generated/ is gitignored). This script creates it.
# Runs  : once; afterwards the night shift task
#         (scripts/nachtschicht/aufgaben/wissenskarte.py) uses ./venv/bin/python via
#         subprocess to compute the projection with UMAP.
# No private data: only a venv is created here, no user/guest data.
# =============================================================================
set -e

# --- Section: target folder under generated/ (gitignored) --------------------
ZIEL=/Mnemosyneum/generated/wissenskarte
mkdir -p "$ZIEL"
cd "$ZIEL"

# --- Section: create the venv ------------------------------------------------
echo "[$(date +%H:%M)] venv anlegen ($ZIEL/venv)"
python3 -m venv venv
./venv/bin/pip install -q --upgrade pip wheel

# --- Section: projection packages --------------------------------------------
# umap-learn brings scikit-learn/scipy/numba/numpy as dependencies;
# scikit-learn is also good for the intermediate t-SNE fallback. The
# projection and rag.core need requests to read the vectors from Qdrant.
echo "[$(date +%H:%M)] umap-learn, scikit-learn, numpy, requests installieren"
./venv/bin/pip install -q umap-learn scikit-learn numpy requests

echo "[$(date +%H:%M)] FERTIG Setup (UMAP-Projektion einsatzbereit)"
