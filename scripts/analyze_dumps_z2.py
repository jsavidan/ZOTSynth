#!/usr/bin/env python3
"""analyze_dumps_z2.py — vérifie les dumps PCM de référence Z2 (preuve mesurée).

Contrôles :
  A. Conformité sidecar (tous dumps Z2) : champs SPA obligatoires, SHA256
     recalculés identiques (pcm, filt, reglog, script), samples cohérents.
  B. spa_detect (T4) : valeurs lues dans le reglog (ID=$89, REV=$01,
     W stricts = 0, réservé/hors carte = 0, UART idle) et écritures tracées.
  C. spa_default_tone / spa_default_env (point de contrôle §5, défauts
     CUTOFF=127/RES=0/VOL=64/LP) : quasi-transparence mesurée (moyenne DC
     préservée, fronts adoucis, pas d'écrêtage, convergence DC).
  D. Balayages T5 : RMS AC par fenêtre délimitée par le reglog — LP
     croissant, HP décroissant, BP pic au milieu (fc ≈ fT), résonance
     croissante (ratio ≈ Q(15)/Q(0) = 8).
  E. spa_clip (T7) : raw max = 765 (3 canaux cohérents), filtré au-delà du
     rail ±4096 (l'oracle voit tout, pas de clamp), lectures STATUS
     alternant $02 (sticky) / $00 (auto-effacé puis re-déclenché).
  F. Non-régression W2 : SHA256 des PCM bruts du replay SPA identiques à
     resultats/z2/dumps-z1-regen/.

Usage : python3 scripts/analyze_dumps_z2.py [dumps_dir]
Code de sortie 0 si tous les contrôles passent, 1 sinon.
"""

import json
import hashlib
import struct
import sys
import os
import math

DUMPS = sys.argv[1] if len(sys.argv) > 1 else "resultats/z2/dumps"
NONREG = "resultats/z2/dumps-nonreg"
REF = "resultats/z2/dumps-z1-regen"

failures = []
checks = 0


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"FAIL: {msg}")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load(name):
    with open(os.path.join(DUMPS, name + ".json")) as f:
        meta = json.load(f)
    with open(os.path.join(DUMPS, name + ".pcm"), "rb") as f:
        raw = f.read()
    mix = struct.unpack("<%dH" % (len(raw) // 2), raw)
    with open(os.path.join(DUMPS, name + "_filt.pcm"), "rb") as f:
        flt = f.read()
    y = struct.unpack("<%dh" % (len(flt) // 2), flt)
    reglog = []
    rp = os.path.join(DUMPS, name + ".reglog")
    if os.path.exists(rp):
        for line in open(rp):
            line = line.strip()
            if line:
                s, op, r, v = line.split(",")
                reglog.append((int(s), op, int(r, 16), int(v, 16)))
    return meta, mix, y, reglog


def ac_rms(seg):
    if not seg:
        return 0.0
    m = sum(seg) / len(seg)
    return math.sqrt(sum((v - m) ** 2 for v in seg) / len(seg))


def main():
    names = ["spa_detect", "spa_default_tone", "spa_default_env",
             "spa_cutoff_sweep_lp", "spa_cutoff_sweep_bp", "spa_cutoff_sweep_hp",
             "spa_res_sweep_bp", "spa_clip"]

    # --- A. conformité sidecar ---
    for name in names:
        meta, mix, y, reglog = load(name)
        check(meta.get("spa") is True, f"{name} : sidecar spa=true")
        check(abs(meta.get("fa_hz", 0) - 1750000.0) < 1e-6,
              f"{name} : fa_hz = 1750000")
        check(abs(meta.get("fs_filter_hz", 0) - 1750000.0) < 1e-6,
              f"{name} : fs_filter_hz = 1750000 (1 pas TPT/tick AY)")
        check(abs(meta.get("fs_export_hz", 0) - 48000.0) < 1e-6,
              f"{name} : fs_export_hz = 48000")
        check(meta.get("pcm_sha256") == sha256_file(
            os.path.join(DUMPS, name + ".pcm")), f"{name} : pcm_sha256")
        check(meta.get("filt_sha256") == sha256_file(
            os.path.join(DUMPS, name + "_filt.pcm")), f"{name} : filt_sha256")
        check(meta.get("reglog_sha256") == sha256_file(
            os.path.join(DUMPS, name + ".reglog")), f"{name} : reglog_sha256")
        check(meta.get("samples") == len(mix) == len(y),
              f"{name} : samples cohérents ({meta.get('samples')})")
        check(meta.get("script_sha256") == sha256_file(
            os.path.join("scripts/dumps-z2", name + ".txt")),
            f"{name} : script_sha256")

    # --- B. T4 : détection ---
    meta, mix, y, reglog = load("spa_detect")
    reads = {}
    writes = []
    for s, op, r, v in reglog:
        if op == "R":
            reads.setdefault(r, []).append(v)
        else:
            writes.append((r, v))
    check(reads.get(0x16) == [0x89, 0x89], "T4 : ID lu = $89 (×2)")
    check(reads.get(0x17) == [0x01], "T4 : REV lu = $01")
    check(reads.get(0x15) == [0x00, 0x00], "T4 : STATUS lu = $00 (pas de CLIP)")
    check(reads.get(0x14) == [0x00], "T4 : $14 réservé lu = 0")
    check(reads.get(0x1A) == [0x00] and reads.get(0xFF) == [0x00],
          "T4 : lectures hors carte = 0")
    check(all(reads.get(r) == [0x00] for r in (0x10, 0x11, 0x12, 0x13)),
          "T4 : lectures registres W strictes = 0")
    check(reads.get(0x18) == [0x00] and reads.get(0x19) == [0x00],
          "T4 : UART idle (MDATA=0, MSTATUS=$00)")
    for r, v in ((0x14, 0xFF), (0x1A, 0xFF), (0xFF, 0xFF), (0x11, 200),
                 (0x12, 0xFF), (0x13, 200), (0x10, 0x02), (0x18, 0x90)):
        check((r, v) in writes, f"T4 : écriture ${r:02X}=${v:02X} tracée")

    # --- C. point de contrôle §5 ---
    meta, mix, y, reglog = load("spa_default_tone")
    n = len(mix)
    mean_raw = sum(mix) / n
    mean_flt = sum(y) / n
    check(abs(mean_flt - mean_raw) <= 0.02 * mean_raw,
          f"§5 ton : moyenne DC préservée ({mean_raw:.1f} vs {mean_flt:.1f})")
    j_raw = sum(1 for i in range(1, n) if abs(mix[i] - mix[i - 1]) > 128)
    j_flt = sum(1 for i in range(1, n) if abs(y[i] - y[i - 1]) > 128)
    check(j_flt < j_raw, f"§5 ton : fronts adoucis ({j_raw} → {j_flt} sauts)")
    check(max(abs(v) for v in y) <= max(mix) + 8,
          "§5 ton : pas d'amplification (défauts = transparence)")
    check(meta.get("clip_final") == 0, "§5 ton : pas de CLIP")

    meta, mix, y, reglog = load("spa_default_env")
    check(all(v == 255 for v in mix[-50:]), "§5 env : brut tenu à 255 (forme 4)")
    check(all(250 <= v <= 256 for v in y[-50:]),
          f"§5 env : filtré converge vers 255 (min={min(y[-50:])}, "
          f"max={max(y[-50:])})")
    check(meta.get("clip_final") == 0, "§5 env : pas de CLIP")

    # --- D. balayages T5 ---
    def sweep_windows(name, reg):
        meta, mix, y, reglog = load(name)
        bounds = [s for s, op, r, v in reglog if op == "W" and r == reg]
        bounds.append(len(y))
        return [ac_rms(y[bounds[i] + 30:bounds[i + 1]])
                for i in range(len(bounds) - 1)]

    def inversions(rms, factor, rising):
        """Inversions de tendance : hausse attendue → baisse > (1−factor) ;
        baisse attendue → hausse > factor."""
        inv = 0
        for i in range(len(rms) - 1):
            if rising and rms[i + 1] < rms[i] * factor:
                inv += 1
            if not rising and rms[i + 1] > rms[i] * factor:
                inv += 1
        return inv

    rms = sweep_windows("spa_cutoff_sweep_lp", 0x11)
    check(len(rms) == 16, "T5 LP : 16 fenêtres")
    check(rms[-1] > 3 * rms[1], f"T5 LP : RMS croissant ({rms[1]:.0f} → {rms[-1]:.0f})")
    check(inversions(rms[1:], 0.8, True) <= 2, "T5 LP : monophase (≤2 inversions)")

    rms = sweep_windows("spa_cutoff_sweep_hp", 0x11)
    check(rms[0] > 3 * rms[-1], f"T5 HP : RMS décroissant ({rms[0]:.0f} → {rms[-1]:.0f})")
    check(inversions(rms, 1.25, False) <= 2, "T5 HP : monophase (≤2 inversions)")

    rms = sweep_windows("spa_cutoff_sweep_bp", 0x11)
    peak = max(range(len(rms)), key=lambda i: rms[i])
    check(4 <= peak <= 9, f"T5 BP : pic au milieu (fenêtre {peak})")
    check(rms[peak] > 3 * min(rms[0], rms[-1]),
          f"T5 BP : pic net ({rms[peak]:.0f} vs bords {rms[0]:.0f}/{rms[-1]:.0f})")

    rms = sweep_windows("spa_res_sweep_bp", 0x12)
    check(len(rms) == 16, "T5 RES : 16 fenêtres")
    ratio = rms[-1] / rms[0]
    check(5.0 <= ratio <= 10.0,
          f"T5 RES : ratio {ratio:.2f} ≈ Q(15)/Q(0) = 8")
    check(inversions(rms, 0.9, True) <= 2, "T5 RES : croissant (≤2 inversions)")

    # --- E. T7 : CLIP ---
    meta, mix, y, reglog = load("spa_clip")
    check(max(mix) == 765, f"T7 : raw max = 765 (3 canaux cohérents), mesuré {max(mix)}")
    check(max(y) > 4096,
          f"T7 : filtré au-delà du rail +4096 (oracle voit tout), mesuré {max(y)}")
    st = [v for s, op, r, v in reglog if op == "R" and r == 0x15]
    check(len(st) == 74, f"T7 : 74 lectures STATUS, mesuré {len(st)}")
    check(sum(1 for v in st if v == 0x02) >= 1, "T7 : au moins une lecture $02 (sticky)")
    first_clip = next((i for i, v in enumerate(st) if v == 0x02), None)
    check(first_clip is not None and 0x00 in st[first_clip + 1:],
          "T7 : auto-effacement observable ($00 après un $02)")
    check(first_clip is not None and 0x02 in st[first_clip + 1:],
          "T7 : re-déclenchement observable ($02 après auto-effacement)")

    # --- F. non-régression W2 ---
    if os.path.isdir(NONREG) and os.path.isdir(REF):
        ok = 0
        total = 0
        for fn in sorted(os.listdir(REF)):
            if not fn.endswith(".pcm"):
                continue
            total += 1
            if sha256_file(os.path.join(REF, fn)) == sha256_file(
                    os.path.join(NONREG, fn)):
                ok += 1
            else:
                check(False, f"W2 : {fn} diffère entre replay SPA et référence Z1")
        check(total == 24 and ok == 24, f"W2 : {ok}/{total} PCM bruts identiques")

    print(f"---\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
