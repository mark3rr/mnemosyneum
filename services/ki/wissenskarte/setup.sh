#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- Einrichtung des Projektions-venv der Wissenskarte (ADR-0122)
# -----------------------------------------------------------------------------
# Datei : services/ki/wissenskarte/setup.sh (Paket-Vorlage)
#         Wird vom Installer (Phase python) aufgerufen; legt das venv an.
# Warum : Die 2D-Projektion (scripts/rag/wissenskarte_projektion.py) moechte
#         UMAP (scikit-learn/umap-learn) fuer die schoenste lokale Struktur.
#         Diese Pakete lassen sich im System-Python nicht halten (Debian 12,
#         PEP 668: pip ist extern verwaltet) -- ohne sie faellt die Projektion
#         auf den numpy-PCA-Zweig zurueck. Ein eigenes venv entkoppelt die
#         schweren Pakete sauber vom System.
# Wo    : generated/wissenskarte/venv -- REPRODUZIERBAR und daher bewusst NICHT
#         im Paket/Git (generated/ ist gitignored). Dieses Skript stellt es her.
# Lauf  : einmalig; danach nutzt die Nachtschicht-Aufgabe
#         (scripts/nachtschicht/aufgaben/wissenskarte.py) ./venv/bin/python per
#         Subprozess, um die Projektion mit UMAP zu rechnen.
# Keine privaten Daten: hier entsteht nur ein venv, keine Nutzer-/Gastdaten.
# =============================================================================
set -e

# --- Abschnitt: Zielordner unter generated/ (gitignored) ---------------------
ZIEL=/Mnemosyneum/generated/wissenskarte
mkdir -p "$ZIEL"
cd "$ZIEL"

# --- Abschnitt: venv anlegen -------------------------------------------------
echo "[$(date +%H:%M)] venv anlegen ($ZIEL/venv)"
python3 -m venv venv
./venv/bin/pip install -q --upgrade pip wheel

# --- Abschnitt: Projektions-Pakete ------------------------------------------
# umap-learn bringt scikit-learn/scipy/numba/numpy als Abhaengigkeiten mit;
# scikit-learn ist zusaetzlich fuer den t-SNE-Zwischenfallback gut. requests
# brauchen die Projektion und rag.core, um die Vektoren aus Qdrant zu lesen.
echo "[$(date +%H:%M)] umap-learn, scikit-learn, numpy, requests installieren"
./venv/bin/pip install -q umap-learn scikit-learn numpy requests

echo "[$(date +%H:%M)] FERTIG Setup (UMAP-Projektion einsatzbereit)"
