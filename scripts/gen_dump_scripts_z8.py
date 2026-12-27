#!/usr/bin/env python3
"""Génère les scripts de dump Z8 (scripts/dumps-z8/*.txt) pour aydump.

Pilote instrument v4 (Z8 : priorité cmd > TX en backlog CMDFIFO,
orientation Jérôme 27/12 actée, NOTE-Z8) :
  - z8_t9b_sature    : même vecteur temporel RX que z6_t9b_sature
                       (40 octets @320 µs dès 5 ms) → non-régression
                       fonctionnelle (T3) + latences rafale (T4,
                       cible ≤ 3 ms CONSERVÉE). Durée étendue
                       40 → 60 ms (NOTE-Z8 §4 H2 : laisser l'écho TX
                       différé se terminer dans la fenêtre ; les
                       latences T4 sont < 30 ms, comparabilité
                       préservée).
  - z8_t9c_mapping   : Note On/Off @1 ms (référence latences).
  - z8_t9d_running   : running status @1 ms.
  - z8_t9e_multichan : 3 Note On canaux 1/2/3 (0x90/0x91/0x92).
  - z8_stress_soutenu: 100 octets @320 µs / 60 ms (T6, re-mesure à
                       l'identique — ISR hors scope, décision Jérôme ;
                       attendu rx_lost=22 ; tx_ovf mesuré, risque H3).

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

OUT_DIR = os.path.join(HERE, "dumps-z8")
RX_DIR = os.path.join(OUT_DIR, "rx")
PILOTE_ASM = os.path.join(HERE, "z8", "pilote_v4.asm")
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
    lines.append("# Généré par scripts/gen_dump_scripts_z8.py (ZOTSynth Z8).")
    lines.append("# Programme : scripts/z8/pilote_v4.asm assemblé par")
    lines.append("# scripts/z80asm.py (priorité cmd > TX en backlog CMDFIFO,")
    lines.append("# orientation Jérôme 27/12 actée, NOTE-Z8).")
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
    print(f"pilote_v4.asm assemblé : {len(prog)} octets, "
          f"{len(labels)} labels")

    # fichiers RX : copiés depuis Z5 + nouveau multichan
    for fname in ("saturation.mid", "mapping.mid", "running.mid",
                  "stress.mid"):
        shutil.copyfile(os.path.join(Z5_RX, fname),
                        os.path.join(RX_DIR, fname))
    with open(os.path.join(RX_DIR, "multichan.mid"), "wb") as f:
        f.write(RX_MULTICHAN)

    rxrel = lambda fname: os.path.join("scripts", "dumps-z8", "rx", fname)

    def keys_for(name, rxfile, gap_us, data_dump=False):
        ks = [("rxfile", rxrel(rxfile)), ("txfile", f"{name}.mid"),
              ("rxdelay_ms", "5"), ("rxgap_us", str(gap_us)),
              ("memdump", f"0xF140 16 {name}.mem"),
              ("memdump", f"0xF480 4 {name}_cmd.mem")]
        if data_dump:
            ks.append(("memdump", f"0xF200 64 {name}_rxfifo.mem"))
        return ks

    scripts = {}
    scripts["z8_t9b_sature"] = script(
        "z8_t9b_sature",
        "T3/T4 — même vecteur temporel RX que z6_t9b_sature (40 octets "
        "@320 µs dès 5 ms) avec le pilote v4 (priorité cmd > TX en "
        "backlog) : non-régression fonctionnelle + latences rafale. "
        "Durée étendue 40 → 60 ms (NOTE-Z8 §4 H2 : écho TX différé)",
        prog, listing, 60,
        keys_for("z8_t9b_sature", "saturation.mid", 320, data_dump=True),
        extra=("Attendu : rx_lost=0, rx_bytes=40, push=pop=40, "
               "isr_cnt>=2, ovf rx/cmd nuls, RXFIFO==flux, 38 mappings aux "
               "valeurs exactes, CMDFIFO 38/38, TX 320 µs, départs "
               "≥ 320 µs ; tx_bytes=43 à 60 ms (écho différé pendant le "
               "backlog, trade-off acté) — à défaut conservation "
               "tx_bytes+occupation+en-cours=43 ; drain CMDFIFO étalé "
               "≤ 3 ms (cible CONSERVÉE, actée Jérôme ; v3 : 3,04 ms), "
               "1re arrivée→1er mapping ≤ 24 ms, dernière arrivée→"
               "dernier mapping ≤ 12 ms."))

    scripts["z8_t9c_mapping"] = script(
        "z8_t9c_mapping",
        "Mapping Note On/Off @1 ms avec le pilote v4 (référence "
        "latences : W$11=3C, W$13=40, W$13=00)",
        prog, listing, 40,
        keys_for("z8_t9c_mapping", "mapping.mid", 1000),
        extra=("Attendu : reglog W$11=3C, W$13=40, W$13=00 ; "
               "tx_bytes=9 ; rx_lost=0."))

    scripts["z8_t9d_running"] = script(
        "z8_t9d_running",
        "Running status @1 ms avec le pilote v4 (W$11=3C, W$13=40, "
        "W$11=3E, W$13=41)",
        prog, listing, 40,
        keys_for("z8_t9d_running", "running.mid", 1000),
        extra=("Attendu : reglog W$11=3C, W$13=40, W$11=3E, W$13=41 ; "
               "tx_bytes=8 ; rx_lost=0."))

    scripts["z8_t9e_multichan"] = script(
        "z8_t9e_multichan",
        "Multi-canaux : 3 Note On canaux 1/2/3 (0x90/0x91/0x92) "
        "→ 3 mappings (6 écritures reglog), filtre partagé dernière "
        "note gagne",
        prog, listing, 40,
        keys_for("z8_t9e_multichan", "multichan.mid", 1000),
        extra=("Attendu : reglog W$11=3C, W$13=40, W$11=40, W$13=41, "
               "W$11=43, W$13=42 (dans l'ordre) ; tx_bytes=12 (3+9) ; "
               "rx_lost=0."))

    scripts["z8_stress_soutenu"] = script(
        "z8_stress_soutenu",
        "T6 — stress soutenu 100 octets @320 µs / 60 ms avec le "
        "pilote v4 : rx_lost re-mesuré à l'identique (ISR hors scope, "
        "décision Jérôme — attendu 22) ; tx_ovf mesuré (risque H3 du "
        "différé TX, NOTE-Z8 §4)",
        prog, listing, 60,
        keys_for("z8_stress_soutenu", "stress.mid", 320, data_dump=True),
        extra=("Attendu : rx_lost quantifié (v3 : 22, ISR inchangé) ; "
               "conservation tx_bytes+occupation+en-cours == 3+push_cnt ; "
               "ovf rx/cmd nuls ; tx_ovf mesuré et documenté."))

    for name, content in scripts.items():
        with open(os.path.join(OUT_DIR, name + ".txt"), "w") as f:
            f.write(content)
        print(f"  {name}.txt")


if __name__ == "__main__":
    main()
