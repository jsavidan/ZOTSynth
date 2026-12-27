#!/usr/bin/env python3
"""gen_dump_scripts_t1t3.py — génère les 3 scripts de dump de transitions
NC-1 (demande MNS/S1b INBOX 2026-12-27-demande-stimulus-t1-t3, point 3) :
  - env_retrigger_course : forme 4 retriggée PENDANT la course ;
  - env_retrigger_hold   : forme 4 retriggée APRÈS stabilisation ;
  - env_cont1_vs_cont0   : forme 12 (CONT=1, wrap) puis forme 4 (CONT=0,
    maintien), même EP.

Programmes Z80 : scripts/z3b/*.asm assemblés par scripts/z80asm.py
(assembleur custom Z3). Scripts non-SPA (vecteurs baseline AY T1-T3,
chemin bypass) avec clé `stim 1` (trace de stimulus horodatée).
fA = 1 750 000 Hz (ADR-HORLOGE), fs = 48 000 Hz, u16le + sidecar.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import z80asm  # noqa: E402

OUT_DIR = os.path.join(HERE, "dumps-t1t3")
ASM_DIR = os.path.join(HERE, "z3b")

FA = 1750000
FS = 48000

VECTORS = [
    ("env_retrigger_course",
     "NC-1 — forme 4 retriggée PENDANT la course montante (EP=256, "
     "retrigger à ~24 ms) : nouvelle course depuis 0 puis maintien à 31",
     100,
     "Attendu : montée, chute à ~0 au retrigger (~24 ms, niveau DAC ~44), "
     "nouvelle montée (~36 ms), maintien à 255."),
    ("env_retrigger_hold",
     "NC-1 — forme 4 retriggée APRÈS stabilisation (maintien à 31, "
     "retrigger à ~50 ms) : nouvelle course puis maintien à 31",
     130,
     "Attendu : montée puis plateau 255, chute à ~0 au retrigger "
     "(~50 ms), nouvelle montée, plateau 255."),
    ("env_cont1_vs_cont0",
     "NC-1 — forme 12 (CONT=1, wrap) ~80 ms puis forme 4 (CONT=0, "
     "maintien) ~80 ms, même EP=256 : le patch formes 4-7 ne doit pas "
     "affecter CONT=1",
     180,
     "Attendu : phase 1 = dents de scie (≥ 2 wraps 255→0) ; phase 2 = "
     "une seule montée puis plateau 255 sans wrap."),
]


def hexstr(b):
    return " ".join(f"{x:02X}" for x in b)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, desc, duration_ms, expected in VECTORS:
        asm_path = os.path.join(ASM_DIR, name + ".asm")
        with open(asm_path) as f:
            source = f.read()
        prog, listing, labels = z80asm.assemble(source)

        lines = []
        lines.append(f"# {name} — {desc}")
        lines.append("# Généré par scripts/gen_dump_scripts_t1t3.py (ZOTSynth z3b).")
        lines.append(f"# Source : scripts/z3b/{name}.asm assemblée par scripts/z80asm.py.")
        lines.append("# Vecteur baseline AY (non-SPA, chemin bypass T1-T3) + trace de stimulus.")
        lines.append("# Listing :")
        for addr, data, srcline in listing:
            lines.append(f"#   {addr:04X}  {data.hex(' ').upper():<20} {srcline}")
        for cl in expected.splitlines():
            lines.append(f"# {cl}")
        lines.append(f"name {name}")
        lines.append(f"desc {desc}")
        lines.append("load 0x8000")
        lines.append(f"duration_ms {duration_ms}")
        lines.append(f"fa {FA}")
        lines.append(f"fs {FS}")
        lines.append("stim 1")
        lines.append(f"hex {hexstr(prog)}")
        lines.append("")
        path = os.path.join(OUT_DIR, name + ".txt")
        with open(path, "w") as f:
            f.write("\n".join(lines))
        print(f"écrit {path} ({len(prog)} octets)")


if __name__ == "__main__":
    main()
