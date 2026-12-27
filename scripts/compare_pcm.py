#!/usr/bin/env python3
"""compare_pcm.py — métriques d'écart entre deux exports PCM (ADR-SVF,
option B : comparaison après décimation avec tolérance).

Usage : python3 scripts/compare_pcm.py <ref.s16le> <mes.s16le> [fs]

Les deux fichiers sont lus en s16le (format des exports filtrés Z2).
Métriques produites (par vecteur, pour la grille de verdict S2) :
  - erreur absolue max par échantillon (en LSB 16 bits et en fraction de
    pleine échelle) ;
  - erreur RMS relative (%) = RMS(ref-mes) / RMS(ref) ;
  - nombre d'échantillons comparés (les fichiers doivent avoir la même
    longueur ; sinon erreur).

Code de sortie 0 si les métriques sont calculées, 2 en cas d'usage/
fichier invalide. La tolérance (seuils de verdict) est actée dans la
NOTE S2 côté MNS — ce script ne juge pas, il mesure.
"""

import struct
import sys
import math


def load_s16le(path):
    with open(path, "rb") as f:
        raw = f.read()
    if len(raw) % 2:
        raise ValueError(f"{path}: taille impaire ({len(raw)} octets)")
    return struct.unpack("<%dh" % (len(raw) // 2), raw)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    ref = load_s16le(sys.argv[1])
    mes = load_s16le(sys.argv[2])
    if len(ref) != len(mes):
        print(f"erreur: longueurs différentes ({len(ref)} vs {len(mes)} "
              f"échantillons) — aligner la décimation d'abord")
        return 2
    n = len(ref)
    if n == 0:
        print("erreur: fichiers vides")
        return 2
    max_abs = 0
    sum_sq = 0.0
    sum_ref_sq = 0.0
    for a, b in zip(ref, mes):
        d = a - b
        if abs(d) > max_abs:
            max_abs = abs(d)
        sum_sq += d * d
        sum_ref_sq += a * a
    rms_err = math.sqrt(sum_sq / n)
    rms_ref = math.sqrt(sum_ref_sq / n)
    rel = (rms_err / rms_ref * 100.0) if rms_ref > 0 else float("nan")
    print(f"échantillons      : {n}")
    print(f"erreur abs max    : {max_abs} LSB ({max_abs / 32768 * 100:.4f} % FS)")
    print(f"erreur RMS        : {rms_err:.2f} LSB")
    print(f"erreur RMS rel.   : {rel:.4f} %" if rms_ref > 0 else
          "erreur RMS rel.   : n/a (référence nulle)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
