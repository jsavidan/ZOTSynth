#!/usr/bin/env python3
"""readiness_z2.py — Z11 D1 : vérifie que les références oracle Z2
(resultats/z2/dumps/) sont prêtes pour la comparaison S2 (grille R11 MNS).

Contrôles pré-enregistrés (NOTE-Z11 §2 D1) sur les 8 sidecars :
  - fa_hz == 1 750 000 (ADR-HORLOGE) ;
  - fs_filter_hz == 1 750 000 (1 pas TPT/tick AY, ADR-SVF) ;
  - export décimé fs_export 48 kHz (fs_hz) ;
  - filt_format = s16le unités mix (PE=765), scaling Q1 acté ;
  - filt_samples == samples ;
  - présence des fichiers .pcm brut + _filt.pcm + .reglog ;
  - manifeste SHA256 resultats/z2/dumps/SHA256SUMS.txt identique à HEAD.
Code de sortie 0 si tout est prêt, 1 sinon.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # racine du fork
DUMPS = os.path.join(ROOT, "resultats", "z2", "dumps")

EXPECTED = {
    "fa_hz": 1750000.0,
    "fs_filter_hz": 1750000.0,
    "fs_hz": 48000.0,
}

checks = 0
failures = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"FAIL {msg}")


def main():
    names = sorted(f[:-5] for f in os.listdir(DUMPS) if f.endswith(".json"))
    print(f"Sidecars Z2 trouvés : {len(names)}")
    check(len(names) == 8, f"8 vecteurs Z2 attendus (trouvés {len(names)})")

    for n in names:
        d = json.load(open(os.path.join(DUMPS, n + ".json")))
        for k, v in EXPECTED.items():
            check(d.get(k) == v, f"{n}: {k} == {v} (trouvé {d.get(k)})")
        ff = d.get("filt_format", "")
        check("s16le" in ff and "765" in ff,
              f"{n}: filt_format s16le unités mix PE=765 (trouvé {ff[:60]}...)")
        check(d.get("filt_samples") == d.get("samples"),
              f"{n}: filt_samples == samples "
              f"({d.get('filt_samples')} vs {d.get('samples')})")
        for suffix in (".pcm", "_filt.pcm", ".reglog"):
            check(os.path.exists(os.path.join(DUMPS, n + suffix)),
                  f"{n}: fichier {suffix} présent")
        print(f"  {n}: fa={d.get('fa_hz')} fs_filt={d.get('fs_filter_hz')} "
              f"export={d.get('fs_hz')} samples={d.get('samples')} OK")

    # manifeste SHA256 vs HEAD
    m = os.path.join(DUMPS, "SHA256SUMS.txt")
    try:
        head = subprocess.run(["git", "show", f"HEAD:resultats/z2/dumps/SHA256SUMS.txt"],
                              cwd=ROOT, capture_output=True, text=True)
        cur = open(m).read()
        check(head.returncode == 0 and head.stdout == cur,
              "manifeste SHA256 Z2 identique à HEAD")
        print(f"  manifeste SHA256 Z2 : {'identique à HEAD' if head.stdout == cur else 'DIFFÈRE'}")
    except Exception as e:
        check(False, f"manifeste SHA256 Z2 : erreur {e}")

    print(f"\nTotal: {checks} contrôles, {len(failures)} échecs")
    print("READINESS Z2 : PRÊT pour S2" if not failures else "READINESS Z2 : ÉCHECS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
