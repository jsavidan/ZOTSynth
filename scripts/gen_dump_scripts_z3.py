#!/usr/bin/env python3
"""Génère les scripts de dump Z3 (scripts/dumps-z3/*.txt) pour aydump.

Vecteurs UART MIDI (spec §3bis, tests T8/T9 + pilote prototype) :
  - uart_t8_tx     : TX seul — trame de démarrage 90 3C 40 émise en
                     pollant TXBUSY ; preuve = fichier TX + txlog
                     (émission 320 µs, départs ≥ 320 µs).
  - uart_t9_echo   : RX 6 octets (CC) à gap 1 ms → écho RX→TX complet,
                     RXRDY set/effacé (reglog).
  - uart_t9_burst  : RX 3 octets au même instant (rxgap_us 0) → 1 lu,
                     2 perdus silencieusement, aucun flag d'overrun.
  - uart_t9_rate   : RX 10 octets à la cadence réelle 320 µs → le driver
                     polling-echo ne tient pas la cadence full-duplex :
                     pertes silencieuses mesurées (documenté, spec §3bis
                     « le logiciel doit drainer en interruption ou par
                     polling serré »).
  - uart_pilote    : RX Note On/Off → mapping note→CUTOFF ($11),
                     vélocité→VOLUME ($13) visible dans le reglog ;
                     écho TX de tous les octets.

Le programme Z80 (scripts/z3/pilote.asm) est assemblé par
scripts/z80asm.py (assembleur custom, arbitrage Jérôme 27/12/2026) ;
le listing est embarqué en commentaires et le hex commité fait foi
(rejouabilité indépendante de l'outil).

Clés UART des scripts (arbitrage Q2 NOTE-Z3) :
  rxfile <chemin>     octets RX bruts injectés (binaire)
  txfile <nom>        fichier TX de sortie (octets bruts, écrit dans
                      le outdir sous ce nom) + <name>.txlog CSV
  rxdelay_ms <f>      instant de la 1re arrivée RX (défaut 0)
  rxgap_us <f>        gap entre arrivées (défaut 320 = cadence réelle ;
                      0 = burst)
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import z80asm  # noqa: E402

OUT_DIR = os.path.join(HERE, "dumps-z3")
RX_DIR = os.path.join(OUT_DIR, "rx")
PILOTE_ASM = os.path.join(HERE, "z3", "pilote.asm")

FA = 1750000
FS = 48000

# Flux RX (octets bruts MIDI)
RX_ECHO = bytes([0xB0, 0x07, 0x64, 0xB0, 0x07, 0x40])           # 2 CC ch1
RX_BURST = bytes([0x11, 0x22, 0x33])                             # 3 d'un coup
RX_RATE = bytes([0xB0, 0x07, 0x64, 0xB0, 0x07, 0x40,
                 0xB0, 0x07, 0x20, 0xB0, 0x07, 0x60,
                 0xB0, 0x07, 0x10, 0xB0, 0x07, 0x70,
                 0xB0, 0x07])                                    # 20 à 320 µs
RX_PILOTE = bytes([0x90, 0x3C, 0x40,       # Note On  note 60 vel 64
                    0x90, 0x40, 0x60,       # Note On  note 64 vel 96
                    0x80, 0x3C, 0x40])      # Note Off note 60 vel 64


def hexstr(b):
    return " ".join(f"{x:02X}" for x in b)


def script(name, desc, prog, listing, duration_ms, uart_keys, extra=""):
    lines = []
    lines.append(f"# {name} — {desc}")
    lines.append("# Généré par scripts/gen_dump_scripts_z3.py (ZOTSynth Z3).")
    lines.append("# Programme : scripts/z3/pilote.asm assemblé par scripts/z80asm.py")
    lines.append("# (assembleur custom Python, arbitrage Jérôme 27/12/2026).")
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
    for k, v in uart_keys:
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
    print(f"pilote.asm assemblé : {len(prog)} octets, "
          f"{len(labels)} labels")

    # fichiers RX binaires
    for fname, data in (("echo.mid", RX_ECHO), ("burst.mid", RX_BURST),
                        ("rate.mid", RX_RATE), ("pilote.mid", RX_PILOTE)):
        with open(os.path.join(RX_DIR, fname), "wb") as f:
            f.write(data)

    rxrel = lambda fname: os.path.join("scripts", "dumps-z3", "rx", fname)

    scripts = {}
    scripts["uart_t8_tx"] = script(
        "uart_t8_tx",
        "T8 — TX MIDI : trame de démarrage 90 3C 40 émise en pollant "
        "TXBUSY (preuve : fichier TX + txlog, émission 320 µs)",
        prog, listing, 50,
        [("txfile", "uart_t8_tx.mid")],
        extra=("Attendu : TX = 90 3C 40 ; txlog : 3 émissions de 320 µs "
               "exactes, départs espacés d'au moins 320 µs (poll TXBUSY)."))

    scripts["uart_t9_echo"] = script(
        "uart_t9_echo",
        "T9 — RX→TX echo : 6 octets CC à gap 1 ms, drain par polling "
        "RXRDY, écho de chaque octet (full-duplex)",
        prog, listing, 40,
        [("rxfile", rxrel("echo.mid")), ("txfile", "uart_t9_echo.mid"),
         ("rxdelay_ms", "5"), ("rxgap_us", "1000")],
        extra=("Attendu : TX = 90 3C 40 (démarrage) + les 6 octets RX "
               "écholés dans l'ordre ; reglog : lectures $19 renvoyant "
               "$01 puis lectures $18 (RXRDY effacé) ; rx_lost = 0."))

    scripts["uart_t9_burst"] = script(
        "uart_t9_burst",
        "T9 — overrun burst : 3 octets RX au même instant (rxgap_us 0) "
        "→ 1 lu, 2 perdus silencieusement, aucun flag d'overrun",
        prog, listing, 20,
        [("rxfile", rxrel("burst.mid")), ("txfile", "uart_t9_burst.mid"),
         ("rxdelay_ms", "5"), ("rxgap_us", "0")],
        extra=("Attendu : seul 0x11 est lu/écholé ; sidecar rx_lost = 2 ; "
               "MSTATUS ne montre jamais de bit au-delà de RXRDY/TXBUSY "
               "(perte silencieuse, spec §3bis buffer 1 octet)."))

    scripts["uart_t9_rate"] = script(
        "uart_t9_rate",
        "T9 — cadence réelle 320 µs : 20 octets RX, le driver "
        "polling-echo ne tient pas le full-duplex → pertes silencieuses "
        "mesurées (documenté)",
        prog, listing, 40,
        [("rxfile", rxrel("rate.mid")), ("txfile", "uart_t9_rate.mid"),
         ("rxdelay_ms", "5"), ("rxgap_us", "320")],
        extra=("Attendu (mesuré, déterministe) : une partie des octets "
               "est écholée, le reste perdu silencieusement (rx_lost) ; "
               "illustre spec §3bis « drainer en interruption ou par "
               "polling serré »."))

    scripts["uart_pilote"] = script(
        "uart_pilote",
        "Pilote prototype — Note On reçues : note→CUTOFF ($11), "
        "vélocité→VOLUME ($13) ; écho TX de tous les octets",
        prog, listing, 40,
        [("rxfile", rxrel("pilote.mid")), ("txfile", "uart_pilote.mid"),
         ("rxdelay_ms", "5"), ("rxgap_us", "1000")],
        extra=("Attendu (reglog) : après l'init (W $10=00, W $11=40, "
               "W $12=04, W $13=40), la séquence W $11=3C, W $13=40 "
               "(note 60/vel 64) puis W $11=40, W $13=60 (note 64/vel 96) ; "
               "le Note Off 0x80 est seulement écholé ; TX = démarrage + "
               "écho des 9 octets."))

    for name, content in sorted(scripts.items()):
        path = os.path.join(OUT_DIR, name + ".txt")
        with open(path, "w") as f:
            f.write(content)
        print(f"écrit {path}")


if __name__ == "__main__":
    main()
