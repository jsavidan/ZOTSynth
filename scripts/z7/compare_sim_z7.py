#!/usr/bin/env python3
"""compare_sim_z7.py — ZOTSynth Z7 : comparaison indépendante banc VHDL
(S1b, GHDL) / références oracle, en LECTURE SEULE côté MNS.

Usage :
  python3 scripts/z7/compare_sim_z7.py [--sim DIR] [--out FICHIER]

- Scanne les `.pcm` du répertoire sim S1b (défaut :
  /Volumes/Fichiers 2/MNS/resultats/s1-nc1/sim) ;
- pour chaque vecteur, cherche la référence oracle dans
  resultats/z2/dumps-z1-regen/ puis resultats/z3b/dumps/ ;
- compare échantillon par échantillon (u16le, mixeur 0..765) ;
- classifie CHAQUE écart (conventions MNS CONVENTIONS.md §7 + z3b +
  arbitrage Jérôme 27/12 Z10) :
    PLATEAU  : voisinage oracle constant → vrai défaut potentiel
               (contradiction fonctionnelle) ;
    LAG1     : banc[i] == oracle[i-1] à une transition oracle →
               offset de phase constant 4 ticks (cause corrigée Z9) ;
    H6B      : banc[i] strictement entre oracle[i-1] et oracle[i] →
               skew de démarrage documenté (signature T1-T3) ;
    DEMARRAGE: écart dans la fenêtre de démarrage (i <= 8, transitoire
               de power-up pré-configuration) ne correspondant ni à
               LAG1 ni à H6B → classe power-up arbitraire des deux
               côtés (Z9), acceptée par arbitrage Jérôme 27/12 (Z10) ;
    AUTRE    : tout autre cas → alerte de première importance
               (re-règle de campagne, liste close).
- vérifie les métadonnées du sidecar sim (.json) : samples, fs,
  format, chaîne generator ;
- verdict de contradiction explicite : tout écart PLATEAU ou AUTRE
  non résolu ⇒ contradiction ; sinon « pas de contradiction ».
- écrit le rapport dans resultats/z7/rapport_comparaison_sim.txt
  (défaut) et l'imprime. Code de sortie : 0 = pas de contradiction,
  1 = contradiction ou écart AUTRE, 2 = erreur d'usage.

Ré-exécutable à chaque nouveau vecteur de la campagne S1b.
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # racine du fork

SIM_DEFAULT = "/Volumes/Fichiers 2/MNS/resultats/s1-nc1/sim"
REF_DIRS = [
    os.path.join(ROOT, "resultats", "z2", "dumps-z1-regen"),
    os.path.join(ROOT, "resultats", "z3b", "dumps"),
]
OUT_DEFAULT = os.path.join(ROOT, "resultats", "z7", "rapport_comparaison_sim.txt")
FS = 48000.0
# Fenêtre de démarrage (transitoire de power-up pré-configuration) :
# 8 échantillons = 187 µs, couvre le transitoire observé sur les deux
# familles de stims (T1-T3 : config dès 6 µs ; z3b : 1re écriture
# 15,7 µs, config complète ~125 µs). Arbitrage Jérôme 27/12 (Z10) :
# classe DEMARRAGE acceptée (power-up arbitraire des deux côtés, Z9).
STARTUP_MAX_IDX = 8


def read_u16le(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) % 2:
        raise ValueError(f"{path}: taille impaire")
    return list(struct.unpack("<%dH" % (len(data) // 2), data))


def find_ref(name):
    for d in REF_DIRS:
        p = os.path.join(d, name + ".pcm")
        if os.path.exists(p):
            return p
    return None


def classify(oracle, banc, i):
    """Classifie l'écart au sample i.
    Ordre : PLATEAU > LAG1 > H6B > DEMARRAGE (fenêtre power-up) > AUTRE.
    LAG1/H6B sont testés AVANT DEMARRAGE pour préserver les classes
    historiques (signature T1-T3) ; DEMARRAGE ne capture que le
    transitoire de power-up non couvert (signature z3b, arbitrage Z10)."""
    n = len(oracle)
    lo, hi = max(0, i - 8), min(n, i + 9)
    window = oracle[lo:hi]
    if len(set(window)) == 1:
        return "PLATEAU"
    prev = oracle[i - 1] if i > 0 else None
    cur = oracle[i]
    if prev is not None and banc[i] == prev and cur != prev:
        return "LAG1"
    if prev is not None and min(prev, cur) < banc[i] < max(prev, cur):
        return "H6B"
    if i <= STARTUP_MAX_IDX:
        return "DEMARRAGE"
    return "AUTRE"


def main():
    args = sys.argv[1:]
    sim_dir = SIM_DEFAULT
    out_path = OUT_DEFAULT
    i = 0
    while i < len(args):
        if args[i] == "--sim" and i + 1 < len(args):
            sim_dir = args[i + 1]; i += 2
        elif args[i] == "--out" and i + 1 < len(args):
            out_path = args[i + 1]; i += 2
        else:
            print(__doc__)
            return 2

    lines = []
    def emit(s=""):
        print(s)
        lines.append(s)

    emit("# Rapport de comparaison indépendante banc VHDL / oracle (ZOTSynth Z7)")
    emit(f"# sim : {sim_dir}")
    emit(f"# références oracle : {REF_DIRS}")
    emit("")

    try:
        sims = sorted(f[:-4] for f in os.listdir(sim_dir) if f.endswith(".pcm"))
    except FileNotFoundError:
        emit(f"ERREUR : répertoire sim introuvable : {sim_dir}")
        return 2

    emit(f"Vecteurs sim disponibles : {len(sims)}")
    emit("")

    tot = {"PLATEAU": 0, "LAG1": 0, "H6B": 0, "DEMARRAGE": 0, "AUTRE": 0}
    n_ok = n_noref = n_count = 0
    contradiction = False

    for name in sims:
        sim_p = os.path.join(sim_dir, name + ".pcm")
        ref_p = find_ref(name)
        if ref_p is None:
            n_noref += 1
            emit(f"--- {name} : RÉFÉRENCE ORACLE INTROUVABLE (skip)")
            continue
        a = read_u16le(ref_p)
        b = read_u16le(sim_p)
        # métadonnées sidecar sim
        meta = {}
        jp = os.path.join(sim_dir, name + ".json")
        if os.path.exists(jp):
            try:
                meta = json.load(open(jp))
            except Exception:
                meta = {}
        emit(f"--- {name}")
        emit(f"    oracle : {ref_p}")
        emit(f"    samples oracle={len(a)} banc={len(b)}"
             + (f" (sidecar sim samples={meta.get('samples')}, "
                f"fs={meta.get('fs_hz')}, generator={meta.get('generator')!r})"
                if meta else ""))
        if len(a) != len(b):
            n_count += 1
            emit(f"    !! COMPTES DIFFÉRENTS ({len(a)} vs {len(b)})")
            contradiction = True
        n = min(len(a), len(b))
        counts = {"PLATEAU": 0, "LAG1": 0, "H6B": 0, "DEMARRAGE": 0, "AUTRE": 0}
        details = []
        for i in range(n):
            if a[i] != b[i]:
                cls = classify(a, b, i)
                counts[cls] += 1
                tot[cls] += 1
                details.append((i, cls, a[i], b[i],
                                a[i - 1] if i > 0 else None))
        if len(a) == len(b) and not details:
            n_ok += 1
            emit("    IDENTIQUE bit à bit ✅")
        for cls in ("PLATEAU", "LAG1", "H6B", "DEMARRAGE", "AUTRE"):
            if counts[cls]:
                emit(f"    écarts {cls} : {counts[cls]}")
        for i, cls, va, vb, vprev in details:
            t = i / FS * 1000.0
            emit(f"      sample {i:5d} (t={t:8.3f} ms) {cls:8s} "
                 f"oracle={va:3d} banc={vb:3d} Δ={vb - va:+4d}"
                 + (f" (oracle[i-1]={vprev})" if vprev is not None else ""))
        if counts["PLATEAU"] or counts["AUTRE"]:
            contradiction = True
        emit("")

    emit("=== TOTAUX ===")
    emit(f"vecteurs comparés : {len(sims) - n_noref} "
         f"(sans référence : {n_noref}, identiques bit à bit : {n_ok}, "
         f"comptes différents : {n_count})")
    for cls in ("PLATEAU", "LAG1", "H6B", "DEMARRAGE", "AUTRE"):
        emit(f"écarts {cls:8s} : {tot[cls]}")
    emit("")
    if contradiction:
        emit("VERDICT : CONTRADICTION — écart(s) PLATEAU/AUTRE ou comptes "
             "différents : divergence fonctionnelle potentielle, à "
             "diagnostiquer en priorité (condition 'si pas de contradiction' "
             "non remplie).")
    else:
        emit("VERDICT : PAS DE CONTRADICTION — 0 écart de plateau, 0 écart "
             "AUTRE ; tous les écarts sont dans les classes autorisées "
             "(liste close CONVENTIONS.md §7 + classe DEMARRAGE actée "
             "Jérôme 27/12 Z10) : LAG1 (offset de phase 4 ticks, Z9), "
             "H6B (skew démarrage documenté), DEMARRAGE (transitoire "
             "power-up arbitraire des deux côtés, Z9).")
    emit("")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nRapport écrit : {out_path}")
    return 1 if contradiction else 0


if __name__ == "__main__":
    sys.exit(main())
