#!/usr/bin/env python3
"""Exécute le wrapper Phantasie III sous STonSynth (lecture seule :
l'émulateur tourne depuis son propre répertoire, tous ses fichiers
temporaires sont dans /tmp) et capture la trace YM interleaved
(« W sel val » / « M off val ») dans resultats/z13/ym_trace.txt.

La trace est le point d'entrée de tools/phantasie/extract_events.py.

Usage : python3 tools/phantasie/run_capture.py [wrapper.tos] [trace_sortie]
Prérequis : build/stonsynth de STonSynth déjà compilé, et le wrapper
construit par tools/phantasie/build_wrap.py.
"""
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STON = "/Users/jerome/STonSynth"
sys.path.insert(0, os.path.join(STON, "tools"))
from stonsynth_drive import StonSynth  # noqa: E402

WRAP = os.path.join(ROOT, "resultats", "z13", "work", "phantasie3_wrap.tos")
OUT = os.path.join(ROOT, "resultats", "z13", "ym_trace.txt")
FRMS = 2898

wrap = sys.argv[1] if len(sys.argv) > 1 else WRAP
out = sys.argv[2] if len(sys.argv) > 2 else OUT

with StonSynth(program=wrap, settle=0.2) as st:
    print("STonSynth démarré, attente de l'exécution du player (2898 frames)...")
    deadline = time.time() + 60
    n_m = 0
    while time.time() < deadline:
        time.sleep(1)
        n_m = len(st.mmio_writes())
        if n_m >= FRMS:
            break
    writes = st.trace_writes()
    mmio = st.mmio_writes()
    print(f"écritures YM tracées : {len(writes)}")
    print(f"marqueurs MMIO (M) : {len(mmio)} (attendu {FRMS})")
    if n_m < FRMS:
        print("ATTENTION : trace incomplète (timeout)", file=sys.stderr)
    # la trace brute (W et M interleavés dans l'ordre temporel) est copiée
    shutil.copyfile(st.trace_path, out)
    print(f"trace copiée dans {out}")
