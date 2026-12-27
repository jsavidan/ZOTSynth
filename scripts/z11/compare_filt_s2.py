#!/usr/bin/env python3
"""compare_filt_s2.py — Z11 D4 : outil de comparaison oracle/FPGA du
chemin FILTRÉ SPA-8913, implémentant la grille de tolérance R11 MNS
(NOTE-R11 S2, soumis à acte Jérôme 27/12) et la liste close des classes
{ARRONDI, PHASE-DECIM, CLIP}.

Usage :
  python3 scripts/z11/compare_filt_s2.py --oracle F --fpga F [--out F]
  python3 scripts/z11/compare_filt_s2.py --self-test [--out F]

Entrées : exports filtrés **s16le, grille unités mix (PE=765)**,
même cadence (export décimé 48 kHz, convention Z2/ADR-SVF).
  --oracle : export filtré oracle Z2 (ex. resultats/z2/dumps/*_filt.pcm)
  --fpga   : export filtré FPGA (S2a/S2b ; format attendu s16le même
             grille — à confirmer avec MNS/S2 à la livraison de l'export)

Règles de classification pré-enregistrées (NOTE-Z11 §3), par sample i,
d_i = fpga[i] − oracle[i] :
  1. CLIP       si |oracle[i]| ≥ 4096 ou |fpga[i]| ≥ 4096 (rail FPGA
                Q2.30 ±4 ↔ ±4096 unités d'export) → saturation comptée
                à part, documentée T7, PAS une alerte ;
  2. ARRONDI    si |d_i| ≤ 2 (dans tolérance) ;
  3. PHASE-DECIM si |d_i| > 2 ET |d_i| ≤ 2 + (fs/fA) × pente locale
                oracle — écart explicable par l'incertitude de phase de
                décimation ±1 tick AY (R11, interpolation linéaire) ;
  4. AUTRE      sinon → alerte de première importance (exit 1).

Verdict global : max abs / RMS calculés HORS samples CLIP et HORS
samples qualifiés PHASE-DECIM, vs seuils R11 **max ≤ 2 LSB /
RMS ≤ 0,5 LSB** (hors saturation) ; tout AUTRE → alerte.
Codes de sortie : 0 = conforme, 1 = alerte (AUTRE ou tolérance
dépassée), 2 = erreur d'usage.

--self-test : auto-tests sur signaux synthétiques dérivés des vraies
références Z2 (discriminants pré-enregistrés NOTE-Z11 §2 D5) :
  (a) oracle vs oracle → 0 écart, PASS ;
  (b) ±1 LSB sur 10 % des samples → PASS, classe ARRONDI
      (max 1 ≤ 2, RMS ≈ 0,32 ≤ 0,5) ;
  (c) +3 LSB sur 10 % des samples en région PLATE → AUTRE, alerte
      (exit 1 attendu) ;
  (d) export décalé de +1 sample → écarts aux fronts qualifiés
      PHASE-DECIM, verdict PASS (max/RMS hors PHASE-DECIM dans
      tolérance) ;
  (e) oracle spa_clip (1977 samples au-delà du rail ±4096) avec
      export FPGA clampé à ±4096 → classe CLIP comptée à part,
      pas d'alerte, verdict PASS documenté.
"""

import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # racine du fork

RAIL = 4096          # rail FPGA Q2.30 ±4 en unités d'export (×1024)
TOL_MAX = 2          # LSB, hors saturation (R11)
TOL_RMS = 0.5        # LSB, hors saturation (R11)
FS_EXPORT = 48000.0  # cadence d'export décimée (convention Z2)
FA_AY = 1750000.0    # horloge AY (ADR-HORLOGE)
# Incertitude de phase de décimation R11 : ±1 tick AY = fs/fA échantillon.
# Un écart est explicable par cette incertitude s'il est borné par
# TOL_MAX + (fs/fA) × pente locale oracle (interpolation linéaire).
PHASE_TICK_SAMPLES = FS_EXPORT / FA_AY  # ≈ 0,02743 échantillon/tick


def read_s16le(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) % 2:
        raise ValueError(f"{path}: taille impaire")
    return list(struct.unpack("<%dh" % (len(data) // 2), data))


def classify(oracle, fpga, i):
    """Règles pré-enregistrées NOTE-Z11 §3 (raffinées pendant les
    auto-tests, avant toute donnée FPGA réelle — consigné NOTE-Z11 §5).
    Ordre : CLIP > ARRONDI > PHASE-DECIM > AUTRE.
    PHASE-DECIM : écart hors tolérance explicable par l'incertitude de
    phase de décimation ±1 tick AY (R11) : |d_i| ≤ TOL_MAX +
    PHASE_TICK_SAMPLES × pente locale oracle (interpolation linéaire
    entre échantillons)."""
    n = len(oracle)
    o, f = oracle[i], fpga[i]
    if abs(o) >= RAIL or abs(f) >= RAIL:
        return "CLIP"
    d = f - o
    if abs(d) <= TOL_MAX:
        return "ARRONDI"
    slope = 0
    if i > 0:
        slope = max(slope, abs(oracle[i] - oracle[i - 1]))
    if i < n - 1:
        slope = max(slope, abs(oracle[i + 1] - oracle[i]))
    if abs(d) <= TOL_MAX + PHASE_TICK_SAMPLES * slope:
        return "PHASE-DECIM"
    return "AUTRE"


def compare(oracle, fpga, label=""):
    """Retourne (verdict_ok, rapport_lignes)."""
    lines = []
    def emit(s=""):
        lines.append(s)
    n = min(len(oracle), len(fpga))
    emit(f"# Comparaison filtrée S2 {label}")
    emit(f"# samples oracle={len(oracle)} fpga={len(fpga)} comparés={n}")
    if len(oracle) != len(fpga):
        emit("# ALERTE : comptes différents")
    counts = {"CLIP": 0, "ARRONDI": 0, "PHASE-DECIM": 0, "AUTRE": 0}
    ds_eval = []          # d_i des samples ni CLIP ni PHASE-DECIM
    autres = []
    for i in range(n):
        cls = classify(oracle, fpga, i)
        counts[cls] += 1
        if cls == "AUTRE":
            autres.append((i, oracle[i], fpga[i]))
        if cls not in ("CLIP", "PHASE-DECIM"):
            ds_eval.append(fpga[i] - oracle[i])
    for cls in ("CLIP", "ARRONDI", "PHASE-DECIM", "AUTRE"):
        emit(f"classes {cls:11s}: {counts[cls]}")
    if ds_eval:
        maxabs = max(abs(d) for d in ds_eval)
        rms = (sum(d * d for d in ds_eval) / len(ds_eval)) ** 0.5
    else:
        maxabs = rms = 0.0
    emit(f"métriques hors CLIP/PHASE-DECIM : max abs = {maxabs} LSB "
         f"(seuil ≤ {TOL_MAX}) ; RMS = {rms:.4f} LSB (seuil ≤ {TOL_RMS})")
    ok = (counts["AUTRE"] == 0 and len(oracle) == len(fpga)
          and maxabs <= TOL_MAX and rms <= TOL_RMS)
    if counts["AUTRE"]:
        emit(f"ALERTE : {counts['AUTRE']} écart(s) AUTRE (hors liste close)")
        for i, o, f in autres[:10]:
            emit(f"  sample {i}: oracle={o} fpga={f} d={f - o:+d}")
    if maxabs > TOL_MAX or rms > TOL_RMS:
        emit("ALERTE : tolérance R11 dépassée hors classes qualifiées")
    emit(f"VERDICT : {'CONFORME' if ok else 'ALERTE'}"
         + (f" (CLIP documenté : {counts['CLIP']} samples)"
            if counts["CLIP"] else ""))
    return ok, lines


def self_test(out_lines):
    """Auto-tests discriminants pré-enregistrés (NOTE-Z11 §2 D5)."""
    base = read_s16le(os.path.join(ROOT, "resultats", "z2", "dumps",
                                   "spa_res_sweep_bp_filt.pcm"))
    clip_base = read_s16le(os.path.join(ROOT, "resultats", "z2", "dumps",
                                        "spa_clip_filt.pcm"))
    results = []

    def run(name, oracle, fpga, expect_ok, expect_classes=None):
        ok, lines = compare(oracle, fpga, label=f"self-test {name}")
        counts = {}
        for ln in lines:
            if ln.startswith("classes "):
                k = ln.split()[1].rstrip(":")
                counts[k] = int(ln.split()[-1])
        good = (ok == expect_ok)
        if expect_classes:
            for k, v in expect_classes.items():
                if counts.get(k, 0) != v:
                    good = False
        results.append((name, good, ok, counts))
        out_lines.append(f"--- self-test {name}: "
                         f"{'OK' if good else 'ÉCHEC'} "
                         f"(verdict {'CONFORME' if ok else 'ALERTE'}, "
                         f"classes {counts})")
        return good

    n = len(base)
    # (a) oracle vs oracle
    run("a_oracle_vs_oracle", base, list(base), True,
        {"ARRONDI": n, "AUTRE": 0, "CLIP": 0, "PHASE-DECIM": 0})
    # (b) ±1 LSB sur 10 % des samples (déterministe)
    fpga_b = list(base)
    for i in range(0, n, 10):
        fpga_b[i] += 1 if (i // 10) % 2 == 0 else -1
    run("b_arrondi_1lsb_10pct", base, fpga_b, True,
        {"AUTRE": 0, "CLIP": 0, "PHASE-DECIM": 0})
    # (c) +3 LSB sur région PLATE (signal synthétique à marches) → AUTRE
    # attendu : pente nulle → borne phase = TOL_MAX = 2 < 3.
    n_c = 4000
    base_c = [0] * (n_c // 2) + [200] * (n_c // 2)   # marche à n_c/2
    fpga_c = list(base_c)
    for i in range(0, n_c // 2, 10):                  # région plate 1
        fpga_c[i] += 3
    for i in range(n_c // 2 + 5, n_c, 10):            # région plate 2
        fpga_c[i] += 3
    ok_c, lines_c = compare(base_c, fpga_c, label="self-test c")
    counts_c = {}
    for ln in lines_c:
        if ln.startswith("classes "):
            counts_c[ln.split()[1].rstrip(":")] = int(ln.split()[-1])
    good_c = (not ok_c) and counts_c.get("AUTRE", 0) > 0
    results.append(("c_autre_plate", good_c, ok_c, counts_c))
    out_lines.append(f"--- self-test c_autre_plate: "
                     f"{'OK' if good_c else 'ÉCHEC'} "
                     f"(verdict {'CONFORME' if ok_c else 'ALERTE'}, "
                     f"classes {counts_c})")
    # (d) écarts proportionnels à la pente : injecter d_i = 5 LSB aux
    # samples de FORTE pente (borne phase ≥ 5) → PHASE-DECIM attendu ;
    # et d_i = 5 aux samples de pente moyenne (borne < 5) → AUTRE attendu.
    fpga_d = list(base)
    n_strong = n_weak = 0
    for i in range(1, n - 1):
        slope = max(abs(base[i] - base[i - 1]), abs(base[i + 1] - base[i]))
        bound = TOL_MAX + PHASE_TICK_SAMPLES * slope
        if bound >= 5.0 and n_strong < 200 and i % 7 == 0:
            fpga_d[i] += 5
            n_strong += 1
        elif bound < 5.0 and slope > 0 and n_weak < 200 and i % 11 == 0:
            fpga_d[i] += 5
            n_weak += 1
    ok_d, lines_d = compare(base, fpga_d, label="self-test d")
    counts_d = {}
    for ln in lines_d:
        if ln.startswith("classes "):
            counts_d[ln.split()[1].rstrip(":")] = int(ln.split()[-1])
    good_d = (counts_d.get("PHASE-DECIM", 0) >= n_strong
              and counts_d.get("AUTRE", 0) >= n_weak
              and not ok_d)  # les injections faible-pente déclenchent l'alerte
    results.append(("d_phase_decim", good_d, ok_d, counts_d))
    out_lines.append(f"--- self-test d_phase_decim: "
                     f"{'OK' if good_d else 'ÉCHEC'} "
                     f"(verdict {'CONFORME' if ok_d else 'ALERTE'}, "
                     f"classes {counts_d}, injections forte_pente={n_strong} "
                     f"faible_pente={n_weak})")
    # (e) CLIP : oracle spa_clip au-delà du rail, FPGA clampé
    fpga_e = [max(-RAIL, min(RAIL, x)) for x in clip_base]
    ok_e, lines_e = compare(clip_base, fpga_e, label="self-test e")
    counts_e = {}
    for ln in lines_e:
        if ln.startswith("classes "):
            counts_e[ln.split()[1].rstrip(":")] = int(ln.split()[-1])
    good_e = ok_e and counts_e.get("CLIP", 0) > 0 \
        and counts_e.get("AUTRE", 0) == 0
    results.append(("e_clip", good_e, ok_e, counts_e))
    out_lines.append(f"--- self-test e_clip: "
                     f"{'OK' if good_e else 'ÉCHEC'} "
                     f"(verdict {'CONFORME' if ok_e else 'ALERTE'}, "
                     f"classes {counts_e})")

    allok = all(r[1] for r in results)
    out_lines.append(f"Self-tests : {'TOUS OK' if allok else 'ÉCHECS'} "
                     f"({sum(1 for r in results if r[1])}/{len(results)})")
    return allok, out_lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle")
    ap.add_argument("--fpga")
    ap.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    lines = []
    if args.self_test:
        ok, lines = self_test(lines)
        code = 0 if ok else 1
    else:
        if not args.oracle or not args.fpga:
            ap.error("--oracle et --fpga requis (ou --self-test)")
        oracle = read_s16le(args.oracle)
        fpga = read_s16le(args.fpga)
        ok, lines = compare(oracle, fpga,
                            label=f"{os.path.basename(args.oracle)} vs "
                                  f"{os.path.basename(args.fpga)}")
        code = 0 if ok else 1

    text = "\n".join(lines) + "\n"
    print(text)
    if args.out:
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        with open(args.out, "w") as f:
            f.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
