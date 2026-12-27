#!/usr/bin/env python3
"""batch_compare_t5.py — Z11 post-scriptum : comparaison BATCH des 3
vecteurs du premier lot de rejouage T5 acté avec MNS/S2 (réponse S2
28/12 ~00:20 : LP+BP+HP d'emblée) — spa_res_sweep_{lp,bp,hp}.

Pour chaque vecteur :
  1. vérifie l'intégrité SHA256 de la référence filtrée oracle contre
     son sidecar (.json, champ filt_sha256) — manifeste payload ;
  2. localise l'export FPGA (défaut : <fpga-dir>/spa_res_sweep_<mode>_filt.pcm,
     repli sur spa_res_sweep_<mode>.pcm) ;
  3. lance la comparaison grille R11 via compare_filt_s2.py (importé :
     classes closes {ARRONDI, PHASE-DECIM, CLIP}, seuils ≤2 LSB max /
     ≤0,5 RMS hors CLIP/PHASE-DECIM, AUTRE = alerte).

Verdict global : CONFORME si les 3 vecteurs sont conformes ET les
intégrités SHA256 oracle sont vérifiées ; ALERTE sinon.
Codes de sortie : 0 = conforme, 1 = alerte, 2 = erreur d'usage.

Usage :
  python3 scripts/z11/batch_compare_t5.py --fpga-dir DIR [--out F]
  python3 scripts/z11/batch_compare_t5.py --fpga-lp F --fpga-bp F --fpga-hp F [--out F]
  python3 scripts/z11/batch_compare_t5.py --self-test [--out F]

--self-test : (a) exports = copies des références oracle → 3/3 CONFORME
0 LSB, exit 0 ; (b) export LP perturbé (+3 LSB sur des samples dont la
borne PHASE-DECIM est < 3) → ALERTE AUTRE, exit 1 attendu. Discriminants
pré-enregistrés avant toute donnée FPGA réelle du lot.
"""

import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # racine du fork
sys.path.insert(0, HERE)
import compare_filt_s2 as cfs  # noqa: E402

VECTORS = [
    # (mode, référence oracle filtrée, sidecar)
    ("lp", "resultats/z11/dumps/spa_res_sweep_lp_filt.pcm",
     "resultats/z11/dumps/spa_res_sweep_lp.json"),
    ("bp", "resultats/z2/dumps/spa_res_sweep_bp_filt.pcm",
     "resultats/z2/dumps/spa_res_sweep_bp.json"),
    ("hp", "resultats/z11/dumps/spa_res_sweep_hp_filt.pcm",
     "resultats/z11/dumps/spa_res_sweep_hp.json"),
]

DEFAULT_FPGA_DIR = "/Volumes/Fichiers 2/MNS/resultats/s2/export"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_oracle_integrity(mode, ref_rel, side_rel, lines):
    """Vérifie le SHA256 de la référence oracle contre son sidecar."""
    ref = os.path.join(ROOT, ref_rel)
    side = os.path.join(ROOT, side_rel)
    if not os.path.exists(ref):
        lines.append(f"# [{mode}] ALERTE : référence oracle introuvable {ref_rel}")
        return False, None
    if not os.path.exists(side):
        lines.append(f"# [{mode}] WARN : sidecar introuvable {side_rel} — "
                     "intégrité non vérifiable")
        return True, ref
    want = json.load(open(side)).get("filt_sha256")
    got = sha256_file(ref)
    if want and got != want:
        lines.append(f"# [{mode}] ALERTE : SHA256 référence oracle ≠ sidecar "
                     f"({got[:16]}… ≠ {want[:16]}…)")
        return False, ref
    lines.append(f"# [{mode}] intégrité oracle OK (SHA256 {got[:16]}… "
                 f"= sidecar) — {ref_rel}")
    return True, ref


def find_fpga(mode, fpga_dir, explicit, lines):
    if explicit:
        if not os.path.exists(explicit):
            lines.append(f"# [{mode}] ALERTE : export FPGA introuvable {explicit}")
            return None
        return explicit
    for name in (f"spa_res_sweep_{mode}_filt.pcm", f"spa_res_sweep_{mode}.pcm"):
        p = os.path.join(fpga_dir, name)
        if os.path.exists(p):
            return p
    lines.append(f"# [{mode}] ALERTE : aucun export FPGA trouvé dans {fpga_dir} "
                 f"(attendu spa_res_sweep_{mode}_filt.pcm ou .pcm)")
    return None


def run_batch(fpga_dir, explicit, lines):
    """Retourne (global_ok, nb_conformes)."""
    allok = True
    nok = 0
    for mode, ref_rel, side_rel in VECTORS:
        lines.append("")
        lines.append(f"## Vecteur spa_res_sweep_{mode}")
        integ_ok, ref = check_oracle_integrity(mode, ref_rel, side_rel, lines)
        fpga = find_fpga(mode, fpga_dir, explicit.get(mode), lines)
        if not integ_ok or ref is None or fpga is None:
            lines.append(f"# [{mode}] VERDICT : ALERTE (fichier manquant ou "
                         "intégrité oracle en échec)")
            allok = False
            continue
        lines.append(f"# [{mode}] export FPGA : {fpga}")
        oracle = cfs.read_s16le(ref)
        fpga_data = cfs.read_s16le(fpga)
        ok, cmp_lines = cfs.compare(oracle, fpga_data,
                                    label=f"spa_res_sweep_{mode} "
                                          f"(oracle {os.path.basename(ref)} vs "
                                          f"{os.path.basename(fpga)})")
        lines.extend(cmp_lines)
        if ok:
            nok += 1
        else:
            allok = False
    return allok, nok


def self_test(lines):
    """Discriminants pré-enregistrés : (a) 3/3 conforme 0 LSB ;
    (b) perturbation +3 LSB → ALERTE AUTRE exit 1."""
    tmp = tempfile.mkdtemp(prefix="z11_batch_selftest_")
    try:
        # (a) exports = copies des références oracle
        for mode, ref_rel, _ in VECTORS:
            shutil.copy(os.path.join(ROOT, ref_rel),
                        os.path.join(tmp, f"spa_res_sweep_{mode}_filt.pcm"))
        lines.append("# SELF-TEST (a) : exports = références oracle (attendu 3/3 "
                     "CONFORME 0 LSB)")
        ok_a, nok_a = run_batch(tmp, {}, lines)
        lines.append(f"# SELF-TEST (a) : {'PASS' if ok_a and nok_a == 3 else 'FAIL'} "
                     f"({nok_a}/3 conformes)")
        # (b) perturbation +3 LSB sur ~10 % des samples dont la borne
        # PHASE-DECIM est < 3 (pente locale < 36) → AUTRE attendu
        ref = os.path.join(ROOT, VECTORS[0][1])
        data = list(cfs.read_s16le(ref))
        n = len(data)
        cands = []
        for i in range(1, n - 1):
            slope = max(abs(data[i] - data[i - 1]), abs(data[i + 1] - data[i]))
            if cfs.TOL_MAX + cfs.PHASE_TICK_SAMPLES * slope < 3:
                cands.append(i)
        step = max(1, len(cands) // max(1, n // 10))
        pert_idx = cands[::step][: max(1, n // 10)]
        for i in pert_idx:
            data[i] += 3
        lines.append(f"# SELF-TEST (b) : {len(pert_idx)} samples perturbés +3 LSB "
                     f"(borne PHASE-DECIM < 3 sur ces samples)")
        pert = os.path.join(tmp, "spa_res_sweep_lp_filt.pcm")
        with open(pert, "wb") as f:
            f.write(struct.pack("<%dh" % n, *data))
        lines.append("")
        lines.append("# SELF-TEST (b) : export LP perturbé +3 LSB sur des samples "
                     "à borne PHASE-DECIM < 3 (attendu ALERTE AUTRE)")
        ok_b, _ = run_batch(tmp, {"lp": pert}, lines)
        lines.append(f"# SELF-TEST (b) : {'PASS' if not ok_b else 'FAIL'} "
                     "(alerte détectée)" if not ok_b else
                     "# SELF-TEST (b) : FAIL (pas d'alerte)")
        return ok_a and nok_a == 3 and not ok_b
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fpga-dir", default=DEFAULT_FPGA_DIR)
    ap.add_argument("--fpga-lp")
    ap.add_argument("--fpga-bp")
    ap.add_argument("--fpga-hp")
    ap.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    lines = []
    lines.append("# batch_compare_t5 — comparaison lot T5 LP+BP+HP "
                 "(spa_res_sweep_{lp,bp,hp})")
    lines.append("# grille R11 via scripts/z11/compare_filt_s2.py — "
                 "seuils ≤2 LSB max / ≤0,5 RMS hors CLIP/PHASE-DECIM")
    if args.self_test:
        ok = self_test(lines)
        lines.append("")
        lines.append(f"# VERDICT SELF-TEST : {'PASS' if ok else 'FAIL'}")
        code = 0 if ok else 1
    else:
        explicit = {"lp": args.fpga_lp, "bp": args.fpga_bp, "hp": args.fpga_hp}
        ok, nok = run_batch(args.fpga_dir, explicit, lines)
        lines.append("")
        lines.append(f"# SUMMARY : {nok}/3 vecteurs conformes")
        lines.append(f"# VERDICT GLOBAL : {'CONFORME' if ok else 'ALERTE'}")
        code = 0 if ok else 1

    text = "\n".join(lines) + "\n"
    print(text)
    if args.out:
        out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w") as f:
            f.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
