#!/usr/bin/env python3
"""Génère les scripts de dump Z6 (scripts/dumps-z6/*.txt) pour aydump.

Pilote instrument v3 (durcissement du v2 validé, NOTE-Z6) :
  - z6_t9b_sature    : même vecteur temporel que z5_t9b_sature
                       (40 octets @320 µs) → non-régression
                       fonctionnelle (T3) + latences rafale (T4).
  - z6_t9c_mapping   : Note On/Off @1 ms (référence latences).
  - z6_t9d_running   : running status @1 ms.
  - z6_t9e_multichan : G3 — 3 Note On canaux 1/2/3 (0x90/0x91/0x92)
                       → 3 mappings (6 écritures reglog).
  - z6_stress_soutenu: 100 octets @320 µs / 60 ms (T6, mesure
                       documentée, comparaison à rx_lost=22 du v2).

Fichiers RX copiés depuis scripts/dumps-z5/rx/ (auto-containment) +
multichan.mid nouveau. Memdumps : compteurs 0xF140 (16 o), cmd +
last_status 0xF480 (4 o), page RXFIFO 0xF200 (64 o) sur les vecteurs à
flux dense.
"""

import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import z80asm  # noqa: E402

OUT_DIR = os.path.join(HERE, "dumps-z6")
RX_DIR = os.path.join(OUT_DIR, "rx")
PILOTE_ASM = os.path.join(HERE, "z6", "pilote_v3.asm")
Z5_RX = os.path.join(HERE, "dumps-z5", "rx")

FA = 1750000
FS = 48000

# G3 : 3 Note On, canaux 1/2/3 (status 0x90/0x91/0x92)
RX_MULTICHAN = bytes([0x90, 0x3C, 0x40,     # ch1 : note 60 vel 64
                      0x91, 0x40, 0x41,     # ch2 : note 64 vel 65
                      0x92, 0x43, 0x42])    # ch3 : note 67 vel 66


def hexstr(b):
    return " ".join(f"{x:02X}" for x in b)


def script(name, desc, prog, listing, duration_ms, keys, extra=""):
    lines = []
    lines.append(f"# {name} — {desc}")
    lines.append("# Généré par scripts/gen_dump_scripts_z6.py (ZOTSynth Z6).")
    lines.append("# Programme : scripts/z6/pilote_v3.asm assemblé par")
    lines.append("# scripts/z80asm.py (durcissement du v2 validé, NOTE-Z6).")
    lines.append("# Listing de l'assembleur :")
    for addr, data, srcline in listing:
        lines.append(f"#   {addr:04X}  {data.hex(' ').upper():<20} {srcline}")
    if extra:
        for cl in extra.splitlines():
            lines.append(f"# {cl}")
    lines.append(f"name {name}")
    lines.append(f"desc {desc}")
    lines.append("load 0x8000")
    lines.append(f"duration_ms {duration_ms}")
    lines.append(f"fa {FA}")
    lines.append(f"fs {FS}")
    lines.append("spa 1")
    for k, v in keys:
        lines.append(f"{k} {v}")
    lines.append(f"hex {hexstr(prog)}")
    lines.append("")
    return "\n".join(lines)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(RX_DIR, exist_ok=True)

    with open(PILOTE_ASM) as f:
        source = f.read()
    prog, listing, labels = z80asm.assemble(source)
    print(f"pilote_v3.asm assemblé : {len(prog)} octets, "
          f"{len(labels)} labels")

    # fichiers RX : copiés depuis Z5 + nouveau multichan
    for fname in ("saturation.mid", "mapping.mid", "running.mid",
                  "stress.mid"):
        shutil.copyfile(os.path.join(Z5_RX, fname),
                        os.path.join(RX_DIR, fname))
    with open(os.path.join(RX_DIR, "multichan.mid"), "wb") as f:
        f.write(RX_MULTICHAN)

    rxrel = lambda fname: os.path.join("scripts", "dumps-z6", "rx", fname)

    def keys_for(name, rxfile, gap_us, data_dump=False):
        ks = [("rxfile", rxrel(rxfile)), ("txfile", f"{name}.mid"),
              ("rxdelay_ms", "5"), ("rxgap_us", str(gap_us)),
              ("memdump", f"0xF140 16 {name}.mem"),
              ("memdump", f"0xF480 4 {name}_cmd.mem")]
        if data_dump:
            ks.append(("memdump", f"0xF200 64 {name}_rxfifo.mem"))
        return ks

    scripts = {}
    scripts["z6_t9b_sature"] = script(
        "z6_t9b_sature",
        "T3/T4 — même vecteur temporel que z5_t9b_sature (40 octets "
        "@320 µs) avec le pilote v3 : non-régression fonctionnelle + "
        "latences rafale (drain CMDFIFO conditionnel G2)",
        prog, listing, 40,
        keys_for("z6_t9b_sature", "saturation.mid", 320, data_dump=True),
        extra=("Attendu : rx_lost=0, tx_bytes=43, push=pop=40, "
               "isr_cnt>=2, ovf nuls, RXFIFO==flux, 38 mappings aux "
               "valeurs exactes, TX 320 µs ; drain CMDFIFO étalé "
               "≤ 3 ms ( garde 4), 1re arrivée→1er mapping ≤ 20 ms + "
               "passe ISR, dernière arrivée→dernier mapping ≤ 12 ms."))

    scripts["z6_t9c_mapping"] = script(
        "z6_t9c_mapping",
        "Mapping Note On/Off @1 ms avec le pilote v3 (référence "
        "latences : W$11=3C, W$13=40, W$13=00)",
        prog, listing, 40,
        keys_for("z6_t9c_mapping", "mapping.mid", 1000),
        extra=("Attendu : reglog W$11=3C, W$13=40, W$13=00 ; "
               "tx_bytes=9 ; rx_lost=0."))

    scripts["z6_t9d_running"] = script(
        "z6_t9d_running",
        "Running status @1 ms avec le pilote v3 (W$11=3C, W$13=40, "
        "W$11=3E, W$13=41)",
        prog, listing, 40,
        keys_for("z6_t9d_running", "running.mid", 1000),
        extra=("Attendu : reglog W$11=3C, W$13=40, W$11=3E, W$13=41 ; "
               "tx_bytes=8 ; rx_lost=0."))

    scripts["z6_t9e_multichan"] = script(
        "z6_t9e_multichan",
        "G3 — multi-canaux : 3 Note On canaux 1/2/3 (0x90/0x91/0x92) "
        "→ 3 mappings (6 écritures reglog), filtre partagé dernière "
        "note gagne",
        prog, listing, 40,
        keys_for("z6_t9e_multichan", "multichan.mid", 1000),
        extra=("Attendu : reglog W$11=3C, W$13=40, W$11=40, W$13=41, "
               "W$11=43, W$13=42 (dans l'ordre) ; tx_bytes=12 (3+9) ; "
               "rx_lost=0."))

    scripts["z6_stress_soutenu"] = script(
        "z6_stress_soutenu",
        "T6 — stress soutenu 100 octets @320 µs / 60 ms avec le "
        "pilote v3 : rx_lost mesuré et comparé au v2 (22) — la cause "
        "racine (passes ISR) n'est pas adressée en Z6 (NOTE-Z6 §5)",
        prog, listing, 60,
        keys_for("z6_stress_soutenu", "stress.mid", 320, data_dump=True),
        extra=("Attendu (mesure documentée) : rx_lost quantifié "
               "(v2 : 22) ; tx_bytes == 3 + push_cnt ; ovf RAM nuls."))

    for name, content in scripts.items():
        with open(os.path.join(OUT_DIR, name + ".txt"), "w") as f:
            f.write(content)
        print(f"  {name}.txt")


if __name__ == "__main__":
    main()
