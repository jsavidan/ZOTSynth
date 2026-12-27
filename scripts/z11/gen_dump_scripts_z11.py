#!/usr/bin/env python3
"""gen_dump_scripts_z11.py — Z11 D2 : génère les scripts de dump des
nouveaux vecteurs de balayage RESONANCE en modes LP et HP
(scripts/dumps-z11/*.txt) pour aydump.

Comble le gap de couverture spec §7 T5 (« tests filtrés LP/BP/HP,
résonances 0..15 ») : les balayages RESONANCE 0..15 n'existaient qu'en
mode BP (spa_res_sweep_bp, Z2). Miroir exact de spa_res_sweep_bp :
CUTOFF=96 (fc≈2986 Hz), ton TP=37 (fT≈2956 Hz ≈ fc), VOL=64 (défaut),
16 pas RESONANCE 0..15 de ~62 ms, durée 1050 ms.

Protocole Z80 et helpers : identiques à scripts/gen_dump_scripts_z2.py
(autorité analogique = décodage du core MiST). Aucun changement du
cœur C : scripts aydump derrière le drapeau SPA existant.
"""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # racine du fork
OUT_DIR = os.path.join(ROOT, "scripts", "dumps-z11")

FA = 1750000  # ADR-HORLOGE
FS = 48000


def w(reg, val):
    """Écriture registre (58 T-states)."""
    return [0x01, 0xFD, 0xFF, 0x3E, reg, 0xED, 0x79,
            0x01, 0xFD, 0xBF, 0x3E, val, 0xED, 0x79]


def w16(reg_lo, reg_hi, val):
    return w(reg_lo, val & 0xFF) + w(reg_hi, (val >> 8) & 0xFF)


def delay_ms(ms):
    """Boucle de temporisation ~ms millisecondes à 3,5 MHz (26 T/it)."""
    n = round(ms * 3500 / 26)
    assert 0 < n <= 65535
    return ([0x01, n & 0xFF, (n >> 8) & 0xFF, 0x0B, 0x78, 0xB1, 0x20, 0xFB])


def hexstr(bytes_):
    return " ".join(f"{b:02X}" for b in bytes_)


def script(name, desc, prog, duration_ms, extra_comment=""):
    lines = []
    lines.append(f"# {name} — {desc}")
    lines.append("# Généré par scripts/z11/gen_dump_scripts_z11.py (ZOTSynth Z11).")
    lines.append("# Miroir de spa_res_sweep_bp (Z2) en mode %s — comble le gap" % name.split("_")[-1].upper())
    lines.append("# couverture spec §7 T5 (balayages RESONANCE 0..15 en LP/BP/HP).")
    lines.append("# Programme Z80 assemblé à la main, chargé en 0x8000, DI puis boucle.")
    if extra_comment:
        for cl in extra_comment.splitlines():
            lines.append(f"# {cl}")
    lines.append(f"name {name}")
    lines.append(f"desc {desc}")
    lines.append("load 0x8000")
    lines.append(f"duration_ms {duration_ms}")
    lines.append(f"fa {FA}")
    lines.append(f"fs {FS}")
    lines.append("spa 1")
    lines.append(f"hex {hexstr(prog)}")
    lines.append("")
    return "\n".join(lines)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    fc96 = 40 * (300 ** (96 / 127))
    f_t37 = FA / (16 * 37)
    scripts = {}

    for mode, mname in ((0x00, "lp"), (0x04, "hp")):
        prog = [0xF3]
        prog += w(7, 0x3E)          # ton A actif, bruits off, B/C off
        prog += w(8, 0x0F)          # vol A = 15
        prog += w16(0, 1, 37)       # TP=37 → fT ≈ 2956 Hz ≈ fc
        prog += w(0x10, mode)       # CONFIG MODE (RES=0, VOL=64 : défauts)
        prog += w(0x11, 96)         # CUTOFF=96 → fc ≈ 2986 Hz
        for res in range(16):
            prog += w(0x12, res)    # RESONANCE 0..15
            prog += delay_ms(62)
        prog += [0x18, 0xFE]        # JR $
        name = f"spa_res_sweep_{mname}"
        scripts[name] = script(
            name,
            f"T5 (Z11) — balayage RESONANCE 0..15 (~62 ms/pas), CUTOFF=96 "
            f"(fc≈{fc96:.0f} Hz), ton TP=37 (fT≈{f_t37:.0f} Hz ≈ fc), "
            f"mode {mname.upper()}, VOL=64 — comble le gap couverture §7 T5",
            prog, 1050,
            extra_comment=(
                "Attendu : reglog 16 écritures $12 = 00..0F aux valeurs\n"
                "exactes ; filtre actif (filt ≠ brut) ; RMS par fenêtre\n"
                "(16 fenêtres délimitées par le reglog) non constant ;\n"
                "CLIP mesuré et consigné (attendu 0 à VOL=64)."))

    for name, content in scripts.items():
        with open(os.path.join(OUT_DIR, name + ".txt"), "w") as f:
            f.write(content)
        print(f"  {name}.txt")


if __name__ == "__main__":
    main()
