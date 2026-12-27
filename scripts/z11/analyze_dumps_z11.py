#!/usr/bin/env python3
"""analyze_dumps_z11.py — Z11 D3 : analyse des nouveaux vecteurs
spa_res_sweep_lp / spa_res_sweep_hp (resultats/z11/dumps/).

Contrôles pré-enregistrés (NOTE-Z11 §2 D3) :
  - sidecar : fa=1,75 MHz, fs_filter=1,75 MHz, export 48 kHz,
    filt_samples == samples, filt_format s16le unités mix ;
  - reglog : 16 écritures $12 (RESONANCE) aux valeurs 0x00..0x0F
    exactes, dans l'ordre ;
  - filtre actif : filt ≠ brut (au moins un sample diffère) ;
  - RMS par fenêtre : 16 fenêtres délimitées par les écritures
    RESONANCE du reglog, RMS du filtré **non constant** (le balayage a
    un effet mesurable) — tendance consignée honnêtement ;
  - CLIP : clip_final mesuré et consigné (attendu 0 à VOL=64) ;
  - brut LP == brut HP (le CONFIG ne change pas le mix brut).
Code de sortie 0 si tous les contrôles passent.
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "resultats", "z11", "dumps")
FS = 48000.0

checks = 0
failures = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"FAIL {msg}")


def read_u16(path):
    d = open(path, "rb").read()
    return struct.unpack("<%dH" % (len(d) // 2), d)


def read_s16(path):
    d = open(path, "rb").read()
    return struct.unpack("<%dh" % (len(d) // 2), d)


def rms(v):
    return (sum(x * x for x in v) / len(v)) ** 0.5 if v else 0.0


def main():
    bruts = {}
    for name in ("spa_res_sweep_lp", "spa_res_sweep_hp"):
        print(f"=== {name} ===")
        d = json.load(open(os.path.join(OUT, name + ".json")))
        check(d.get("fa_hz") == 1750000.0, f"{name}: fa=1,75 MHz")
        check(d.get("fs_filter_hz") == 1750000.0, f"{name}: fs_filter=1,75 MHz")
        check(d.get("fs_hz") == 48000.0, f"{name}: export 48 kHz")
        check(d.get("filt_samples") == d.get("samples"),
              f"{name}: filt_samples == samples")
        check("s16le" in d.get("filt_format", "") and "765" in d.get("filt_format", ""),
              f"{name}: filt_format s16le unités mix PE=765")

        brut = read_u16(os.path.join(OUT, name + ".pcm"))
        filt = read_s16(os.path.join(OUT, name + "_filt.pcm"))
        bruts[name] = brut
        check(len(brut) == len(filt) == d.get("samples"),
              f"{name}: longueurs cohérentes ({len(brut)}/{len(filt)}/{d.get('samples')})")
        check(any(b != f for b, f in zip(brut, filt)),
              f"{name}: filtre actif (filt ≠ brut)")

        # reglog : écritures RESONANCE $12
        writes = []
        with open(os.path.join(OUT, name + ".reglog")) as f:
            for line in f:
                p = line.strip().split(",")
                if len(p) == 4 and p[1] == "W" and p[2] == "12":
                    writes.append((int(p[0]), int(p[3], 16)))
        check(len(writes) == 16, f"{name}: 16 écritures RESONANCE (trouvé {len(writes)})")
        check([v for _, v in writes] == list(range(16)),
              f"{name}: valeurs RESONANCE 0..15 exactes dans l'ordre "
              f"(trouvé {[v for _, v in writes]})")

        # RMS par fenêtre délimitée par les écritures RESONANCE
        bounds = [s for s, _ in writes] + [len(filt)]
        rms_w = []
        for k in range(16):
            lo, hi = bounds[k], bounds[k + 1]
            if hi > lo:
                rms_w.append(rms(filt[lo:hi]))
        check(len(rms_w) == 16, f"{name}: 16 fenêtres RMS (trouvé {len(rms_w)})")
        if len(rms_w) == 16:
            non_const = max(rms_w) - min(rms_w) > 0.5
            check(non_const,
                  f"{name}: RMS par fenêtre non constant "
                  f"(min {min(rms_w):.2f} max {max(rms_w):.2f})")
            print(f"  RMS par fenêtre (RES 0→15) : "
                  + " ".join(f"{x:.1f}" for x in rms_w))
            trend = "croissant" if rms_w[-1] > rms_w[0] else \
                    "décroissant" if rms_w[-1] < rms_w[0] else "stable"
            print(f"  tendance première→dernière fenêtre : {trend} "
                  f"(consignée, pas un critère)")

        clip = d.get("clip_final")
        print(f"  clip_final = {clip} (attendu 0 à VOL=64)")
        check(clip == 0, f"{name}: clip_final == 0 (trouvé {clip})")

    check(bruts.get("spa_res_sweep_lp") == bruts.get("spa_res_sweep_hp"),
          "brut LP == brut HP (le CONFIG ne change pas le mix brut)")

    print(f"\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
