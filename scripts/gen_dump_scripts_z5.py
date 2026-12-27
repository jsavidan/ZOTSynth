#!/usr/bin/env python3
"""Génère les scripts de dump Z5 (scripts/dumps-z5/*.txt) pour aydump.

Pilote instrument v2 (spec §3bis amendée 27/12, arbitrage A : polling
serré obligatoire en 0.1 ; ADR-T9 addendum : protocole T9 redéfini
T9a-T9e) — architecture hybride arbitrée par Jérôme (Option B) :
  - boucle serrée = transport (drain RX → RXFIFO RAM 64 o, écho TX
    depuis TXFIFO RAM dès TXBUSY=0), itération pire cas < 1 120 cycles ;
  - ISR frame 50 Hz (IM 2) = fonctionnel lent (parse running status,
    mapping Note On/Off → CUTOFF/VOLUME).

Vecteurs :
  - z5_t9b_sature       : T9b — 40 octets RX à l'intervalle série
                          nominal 320 µs (rafale de 19 Note On en
                          running status + 1 data orphelin) → drain dans
                          le budget : rx_lost=0, ordre préservé
                          (memdump RXFIFO), échos complets.
  - z5_t9b_sature_turbo : T9e — même vecteur temporel à 56 MHz :
                          exigence fonctionnelle identique (UART sur
                          horloge propre), seul le budget cycles change.
  - z5_t9c_mapping      : Note On puis Note Off à gap 1 ms → mapping
                          ISR : CUTOFF=note, VOLUME=vélocité puis
                          VOLUME=0 ; latence ≤ 20 ms (frame) mesurée.
  - z5_t9d_running     : running status (90 3C 40 3E 41) → deux
                          Note On mappés sans status répété.
  - z5_stress_soutenu  : MESURE DOCUMENTÉE (pas un critère de
                          conformité) — saturation soutenue 100 octets
                          @320 µs sur 60 ms : les passes ISR (consomme-
                          tion de toute la FIFO à chaque frame) bloquent
                          la boucle de drain → pertes pendant les passes,
                          quantifiées (rx_lost). Motive la FIFO 64
                          octets de la rév. B (arbitrage B).

Preuves FIFO par clés « memdump <addr> <len> <fichier> » (Z5) :
  0xF140 len 16  : indices/compteurs (rx_head, rx_tail, push_cnt,
                   pop_cnt, rx_ovf, tx_head, tx_tail, tx_ovf, isr_cnt,
                   parse_status, parse_rem, parse_d1)
  0xF200 len 64  : page de données RXFIFO (ordre préservé).

Le programme Z80 (scripts/z5/pilote_v2.asm) est assemblé par
scripts/z80asm.py ; le listing est embarqué en commentaires et le hex
commité fait foi (rejouabilité indépendante de l'outil).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import z80asm  # noqa: E402

OUT_DIR = os.path.join(HERE, "dumps-z5")
RX_DIR = os.path.join(OUT_DIR, "rx")
PILOTE_ASM = os.path.join(HERE, "z5", "pilote_v2.asm")

FA = 1750000
FS = 48000

# Flux RX (octets bruts MIDI)
# Saturation : 1 status + 19 paires (note, vélocité) en running status
# + 1 data byte orphelin (message incomplet en fin de flux — l'état du
# parseur persiste, documenté). Total 40 octets.
RX_SAT = bytes([0x90] + [b for i in range(19) for b in
                         (0x3C + 2 * i, 0x40 + i)] + [0x50])
assert len(RX_SAT) == 40
RX_MAPPING = bytes([0x90, 0x3C, 0x40,       # Note On  note 60 vel 64
                    0x80, 0x3C, 0x40])      # Note Off note 60 → VOLUME=0
RX_RUNNING = bytes([0x90, 0x3C, 0x40,       # Note On note 60 vel 64
                    0x3E, 0x41])            # running status : note 62 vel 65
# Stress soutenu : 100 octets @320 µs (49 Note On en running status +
# 1 data orphelin) — sature au-delà d'une frame.
RX_STRESS = bytes([0x90] + [b for i in range(49) for b in
                            (0x30 + i, 0x40 + i)] + [0x60])
assert len(RX_STRESS) == 100


def hexstr(b):
    return " ".join(f"{x:02X}" for x in b)


def script(name, desc, prog, listing, duration_ms, keys, extra=""):
    lines = []
    lines.append(f"# {name} — {desc}")
    lines.append("# Généré par scripts/gen_dump_scripts_z5.py (ZOTSynth Z5).")
    lines.append("# Programme : scripts/z5/pilote_v2.asm assemblé par")
    lines.append("# scripts/z80asm.py (assembleur custom Python étendu Z5).")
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
    print(f"pilote_v2.asm assemblé : {len(prog)} octets, "
          f"{len(labels)} labels")

    for fname, data in (("saturation.mid", RX_SAT),
                        ("mapping.mid", RX_MAPPING),
                        ("running.mid", RX_RUNNING),
                        ("stress.mid", RX_STRESS)):
        with open(os.path.join(RX_DIR, fname), "wb") as f:
            f.write(data)

    rxrel = lambda fname: os.path.join("scripts", "dumps-z5", "rx", fname)
    MEM_CTR = ("memdump", "0xF140 16 {name}.mem")
    MEM_DATA = ("memdump", "0xF200 64 {name}_rxfifo.mem")

    def keys_for(name, rxfile, gap_us, turbo=False, data_dump=False):
        ks = [("rxfile", rxrel(rxfile)), ("txfile", f"{name}.mid"),
              ("rxdelay_ms", "5"), ("rxgap_us", str(gap_us)),
              ("memdump", f"0xF140 16 {name}.mem"),
              ("memdump", f"0xF480 4 {name}_cmd.mem")]
        if data_dump:
            ks.append(("memdump", f"0xF200 64 {name}_rxfifo.mem"))
        if turbo:
            ks.append(("cpu_hz", "56000000"))
        return ks

    scripts = {}
    scripts["z5_t9b_sature"] = script(
        "z5_t9b_sature",
        "T9b — drain dans le budget : 40 octets RX à 320 µs (19 Note On "
        "running status + 1 orphelin), pilote v2 hybride → rx_lost=0, "
        "ordre préservé (memdump RXFIFO), échos complets",
        prog, listing, 40,
        keys_for("z5_t9b_sature", "saturation.mid", 320, data_dump=True),
        extra=("Attendu : rx_lost=0 ; tx_bytes=43 (3 démarrage + 40 "
               "échos) ; memdump : rx_ovf=0, tx_ovf=0, push_cnt=40, "
               "isr_cnt>=1, push_cnt-pop_cnt == (head-tail) mod 64 ; "
               "page RXFIFO = flux RX dans l'ordre ; reglog : 19 "
               "mappings (W $11=note, W $13=vélocité) à la frame 20 ms."))

    scripts["z5_t9b_sature_turbo"] = script(
        "z5_t9b_sature_turbo",
        "T9e — passe turbo : même vecteur temporel que z5_t9b_sature "
        "à 56 MHz → exigence fonctionnelle identique (UART horloge "
        "propre), seul le budget cycles logiciel change (×16)",
        prog, listing, 40,
        keys_for("z5_t9b_sature_turbo", "saturation.mid", 320,
                 turbo=True, data_dump=True),
        extra=("Attendu : mêmes résultats fonctionnels qu'à 3,5 MHz "
               "(rx_lost=0, tx_bytes=43, mêmes valeurs de mapping) ; "
               "PCM silence dans les deux cas (vecteur UART sans son)."))

    scripts["z5_t9c_mapping"] = script(
        "z5_t9c_mapping",
        "Mapping ISR — Note On puis Note Off à gap 1 ms → CUTOFF=note, "
        "VOLUME=vélocité puis VOLUME=0 ; latence mapping ≤ 20 ms "
        "(frame 50 Hz) mesurée sur reglog",
        prog, listing, 40,
        keys_for("z5_t9c_mapping", "mapping.mid", 1000),
        extra=("Attendu : reglog après init (W $10=00, W $11=40, "
               "W $12=04, W $13=40) : W $11=3C, W $13=40 (Note On) "
               "puis W $13=00 (Note Off), à la frontière de frame "
               "~20 ms ; latence = t_write - t_arrivée ≤ 20 ms + parse ; "
               "tx_bytes=9 (3+6) ; rx_lost=0."))

    scripts["z5_t9d_running"] = script(
        "z5_t9d_running",
        "Running status — 90 3C 40 3E 41 à gap 1 ms → deux Note On "
        "mappés sans status répété (CUTOFF 3C puis 3E, VOLUME 40 puis 41)",
        prog, listing, 40,
        keys_for("z5_t9d_running", "running.mid", 1000),
        extra=("Attendu : reglog : W $11=3C, W $13=40, W $11=3E, "
               "W $13=41 (dans l'ordre, à la frame ~20 ms) ; "
               "tx_bytes=8 (3+5) ; rx_lost=0."))

    scripts["z5_stress_soutenu"] = script(
        "z5_stress_soutenu",
        "MESURE DOCUMENTÉE — saturation soutenue 100 octets @320 µs "
        "sur 60 ms : les passes ISR (consommation de toute la RXFIFO "
        "à chaque frame) préemptent la boucle de drain → pertes "
        "pendant les passes (buffer puce 1 octet), quantifiées par "
        "rx_lost ; motive la FIFO 64 octets de la rév. B (arbitrage B)",
        prog, listing, 60,
        keys_for("z5_stress_soutenu", "stress.mid", 320, data_dump=True),
        extra=("Attendu (mesure, pas un critère de conformité) : "
               "rx_lost > 0 quantifié (pertes pendant les passes ISR "
               "> 320 µs) ; tx_bytes == 3 + push_cnt ; ovf_cnt RAM = 0 "
               "(la FIFO RAM ne perd pas, c'est le buffer PUCE 1 octet "
               "qui perd pendant les passes ISR)."))

    for name, content in scripts.items():
        with open(os.path.join(OUT_DIR, name + ".txt"), "w") as f:
            f.write(content)
        print(f"  {name}.txt")


if __name__ == "__main__":
    main()
