#!/usr/bin/env python3
"""Génère resultats/z2/expected_filt.h : séquences de sortie du filtre SVF
TPT ATTENDUES, calculées par une implémentation Python INDÉPENDANTE des
formules de la spec AT2150A §5.5 (reprises SPA §6bis) — preuve croisée
pour ay_test (grille W5/W6/W8).

Modèle (double, sans clamp — l'oracle voit tout) :
  fc(c) = 40 * 300^(c/127)          (§5.2)
  Q(r)  = 0.5 + 3.5*r/15, k = 1/Q    (§5.3)
  g = tan(pi*fc/fs), a1 = 1/(1+g(g+k)), a2 = g*a1, a3 = g*a2   (§5.5)
  v3 = x - ic2 ; v1 = a1*ic1 + a2*v3 ; v2 = ic2 + a2*ic1 + a3*v3
  ic1 = 2*v1 - ic1 ; ic2 = 2*v2 - ic2
  LP = v2, BP = v1, HP = x - k*v1 - v2, MODE=3 -> LP
  y = sortie * (volume/64)

Cadence : 1 pas par tick AY, fs = fA = 1 750 000 Hz (NOTE-Z2 §4bis,
ADR-HORLOGE action 3). Entrée x = mix/1024 (scaling Q1 acté <<20).

Scénario partagé avec ay_test.c (documenté des deux côtés) :
  600 ticks : 200 ticks mix=0, 200 ticks mix=765 (3 canaux DC vol 15),
  200 ticks mix=255 (1 canal DC vol 15). Reset : ic1=ic2=0.
Scénarios : (MODE, VOLUME) = (LP,64), (BP,64), (HP,64), (MODE3,64),
(LP,127) — tous à CUTOFF=64, RESONANCE=4.
"""

import math

FA = 1750000.0
CUTOFF = 64
RESONANCE = 4
SCHEDULE = [0] * 200 + [765] * 200 + [255] * 200   # mix par tick
SCENARIOS = [("LP", 0, 64), ("BP", 1, 64), ("HP", 2, 64),
             ("MODE3", 3, 64), ("LP", 0, 127)]


def coeffs(cutoff, resonance, fs):
    fc = 40.0 * (300.0 ** (cutoff / 127.0))
    Q = 0.5 + 3.5 * resonance / 15.0
    k = 1.0 / Q
    g = math.tan(math.pi * fc / fs)
    a1 = 1.0 / (1.0 + g * (g + k))
    a2 = g * a1
    a3 = g * a2
    return a1, a2, a3, k


def run_scenario(mode, volume, cutoff=CUTOFF, resonance=RESONANCE):
    a1, a2, a3, k = coeffs(cutoff, resonance, FA)
    ic1 = ic2 = 0.0
    out = []
    for mix in SCHEDULE:
        x = mix / 1024.0
        v3 = x - ic2
        v1 = a1 * ic1 + a2 * v3
        v2 = ic2 + a2 * ic1 + a3 * v3
        ic1 = 2.0 * v1 - ic1
        ic2 = 2.0 * v2 - ic2
        if mode == 1:
            y = v1
        elif mode == 2:
            y = x - k * v1 - v2
        else:                      # LP et MODE=3
            y = v2
        out.append(y * (volume / 64.0))
    return out


def main():
    lines = []
    lines.append("/* Généré par resultats/z2/gen_expected_filt.py — modèle")
    lines.append(" * Python indépendant (spec AT2150A §5.5). Ne pas éditer. */")
    lines.append("#ifndef EXPECTED_FILT_H")
    lines.append("#define EXPECTED_FILT_H")
    lines.append("")
    lines.append("#define FILT_N_TICKS 600")
    lines.append("#define FILT_N_SCENARIOS 5")
    lines.append("")
    # coefficients attendus pour quelques (cutoff, resonance)
    lines.append("/* Coefficients attendus : {cutoff, resonance, a1, a2, a3, k} */")
    lines.append("static const double expected_coeffs[][6] = {")
    for c, r in [(127, 0), (64, 0), (64, 4), (0, 15), (96, 8), (32, 12)]:
        a1, a2, a3, k = coeffs(c, r, FA)
        lines.append("    {%d, %d, %.17g, %.17g, %.17g, %.17g}," % (c, r, a1, a2, a3, k))
    lines.append("};")
    lines.append("#define EXPECTED_N_COEFFS %d" % 6)
    lines.append("")
    lines.append("/* Séquences filt_y attendues [scénario][tick] (600 ticks).")
    lines.append(" * Scénarios : 0=LP/vol64, 1=BP/vol64, 2=HP/vol64, 3=MODE3/vol64,")
    lines.append(" * 4=LP/vol127 — tous CUTOFF=64, RESONANCE=4, fs=fA=1750000. */")
    lines.append("static const double expected_filt[FILT_N_SCENARIOS][FILT_N_TICKS] = {")
    for name, mode, vol in SCENARIOS:
        seq = run_scenario(mode, vol)
        lines.append("    /* %s vol=%d */" % (name, vol))
        lines.append("    {")
        for i in range(0, len(seq), 6):
            chunk = ", ".join("%.17g" % v for v in seq[i:i + 6])
            lines.append("        " + chunk + ",")
        lines.append("    },")
    lines.append("};")
    lines.append("")
    lines.append("#endif /* EXPECTED_FILT_H */")
    out = "\n".join(lines) + "\n"
    with open("resultats/z2/expected_filt.h", "w") as f:
        f.write(out)
    print("écrit resultats/z2/expected_filt.h (%d octets)" % len(out))
    # aperçu
    seq = run_scenario(0, 64)
    print("LP vol64 : y[0..5] =", ["%.6g" % v for v in seq[:6]])
    print("LP vol64 : y[200..205] =", ["%.6g" % v for v in seq[200:206]])
    print("LP vol64 : y[400..405] =", ["%.6g" % v for v in seq[400:406]])
    seq = run_scenario(2, 64)
    print("HP vol64 : min=%.6g max=%.6g" % (min(seq), max(seq)))


if __name__ == "__main__":
    main()
