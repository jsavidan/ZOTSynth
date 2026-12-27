#!/usr/bin/env python3
"""analyze_dumps_z8.py — analyse de la grille Z8 (NOTE-Z8 §3) sur
resultats/z8/dumps/. Code de sortie 0 si tous les critères passent.

Pilote v4 : priorité cmd > TX en backlog CMDFIFO (orientation Jérôme
27/12 actée). Différences de critères vs Z6 (pré-enregistrées NOTE-Z8) :
  - T3 : fenêtre t9b étendue à 60 ms ; cible tx_bytes=43 ; critère de
    CONSERVATION TX (tx_bytes compte les émissions DÉMARRÉES — callback
    on_tx au début d'émission, ay.c §MDATA) :
    tx_bytes + occupation TXFIFO + tx_ovf == total produit ;
  - T4 : cible étalement ≤ 3 ms CONSERVÉE (actée Jérôme) ;
  - T6 : rx_lost attendu 22 (ISR hors scope) ; tx_ovf MESURÉ et
    documenté (risque H3 du différé TX), pas un critère bloquant ;
    conservation incluant tx_ovf.

  T2  budget : comptage v4 (P1 823 ≤ 850 ; P1-P5 ≤ 1120, pire cas
      P5 1091) — vérifié par count_loop_cycles_z8.py dans le runner.
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "resultats", "z8", "dumps")
FS = 48000.0

checks = 0
failures = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"FAIL {msg}")


def sidecar(name):
    with open(os.path.join(OUT, name + ".json")) as f:
        return json.load(f)


def memdump(name, suffix=""):
    with open(os.path.join(OUT, name + suffix + ".mem"), "rb") as f:
        return f.read()


def counters(name):
    m = memdump(name)
    c = memdump(name, "_cmd")
    return {
        "rx_head": m[0], "rx_tail": m[1],
        "push_cnt": struct.unpack("<H", m[2:4])[0],
        "pop_cnt": struct.unpack("<H", m[4:6])[0],
        "rx_ovf": m[6], "tx_head": m[7], "tx_tail": m[8], "tx_ovf": m[9],
        "isr_cnt": struct.unpack("<H", m[10:12])[0],
        "cmd_head": c[0], "cmd_tail": c[1], "cmd_ovf": c[2],
        "last_status": c[3],
    }


def occ_tx(c):
    return (c["tx_head"] - c["tx_tail"]) % 64


def reglog_writes(name, regs=("11", "13"), min_sample=100):
    out = []
    with open(os.path.join(OUT, name + ".reglog")) as f:
        for line in f:
            p = line.strip().split(",")
            if len(p) == 4 and p[1] == "W" and p[2] in regs \
                    and int(p[0]) >= min_sample:
                out.append((int(p[0]), p[2], int(p[3], 16)))
    return out


def txlog(name):
    out = []
    with open(os.path.join(OUT, name + ".txlog")) as f:
        for line in f:
            p = line.strip().split(",")
            if len(p) == 4:
                out.append((int(p[0]), int(p[1], 16),
                            float(p[2]), float(p[3])))
    return out


def main():
    print("=== T2 : budget (count_loop_cycles_z8.py, voir runner) ===")
    print("  P1 823 ≤ 850 (cible interne Z8) ; P1-P5 = 823/642/606/959/"
          "975/1091 ≤ 1120 ; pire cas P5 marge 29 cycles ; garde 4 "
          "justifiée (garde 5 = 1292)")

    # ---------- T3 : z8_t9b_sature ----------
    print("\n=== T3 : z8_t9b_sature (non-régression fonctionnelle, "
          "fenêtre 60 ms) ===")
    name = "z8_t9b_sature"
    d = sidecar(name)
    c = counters(name)
    check(d["rx_lost"] == 0, f"T3: rx_lost=0 (mesuré {d['rx_lost']})")
    check(d["rx_bytes"] == 40, "T3: rx_bytes=40")
    check(c["push_cnt"] == 40, f"T3: push_cnt=40 (mesuré {c['push_cnt']})")
    check(c["pop_cnt"] == 40, f"T3: pop_cnt=40 (mesuré {c['pop_cnt']})")
    check(c["isr_cnt"] >= 1, f"T3: isr_cnt≥1 (mesuré {c['isr_cnt']})")
    check(c["rx_ovf"] == 0 and c["cmd_ovf"] == 0,
          f"T3: ovf rx/cmd nuls (rx={c['rx_ovf']} cmd={c['cmd_ovf']})")
    check(c["tx_ovf"] == 0, f"T3: tx_ovf=0 (mesuré {c['tx_ovf']})")
    occ = (c["rx_head"] - c["rx_tail"]) % 64
    check(c["push_cnt"] - c["pop_cnt"] == occ,
          f"T3: push-pop == occupation ({c['push_cnt']}-{c['pop_cnt']} == {occ})")
    check(c["cmd_head"] == c["cmd_tail"] == 38,
          f"T3: CMDFIFO 38/38 (mesuré {c['cmd_head']}/{c['cmd_tail']})")
    rxfifo = memdump(name, "_rxfifo")
    rx = open(os.path.join(ROOT, "scripts", "dumps-z8", "rx",
                           "saturation.mid"), "rb").read()
    check(rxfifo[:40] == rx, "T3: page RXFIFO == flux RX (ordre préservé)")
    w = reglog_writes(name)
    expected = []
    for i in range(19):
        expected.append(("11", 0x3C + 2 * i))
        expected.append(("13", 0x40 + i))
    got = [(r, v) for _, r, v in w]
    check(len(w) == 38, f"T3: 38 mappings (mesuré {len(w)})")
    check(got == expected, "T3: valeurs de mapping exactes")
    # conservation TX (tx_bytes = émissions DÉMARRÉES, ay.c on_tx) :
    conserve = d["tx_bytes"] + occ_tx(c) + c["tx_ovf"]
    check(conserve == 43,
          f"T3: conservation TX tx_bytes+occ+tx_ovf == 43 "
          f"(mesuré {d['tx_bytes']}+{occ_tx(c)}+{c['tx_ovf']} = {conserve})")
    check(d["tx_bytes"] == 43,
          f"T3: tx_bytes=43 à 60 ms (mesuré {d['tx_bytes']}, "
          f"occ TXFIFO={occ_tx(c)}) — écho différé pendant le backlog "
          f"si < 43, trade-off acté")
    tl = txlog(name)
    check(len(tl) == d["tx_bytes"],
          f"T3: txlog {d['tx_bytes']} entrées (mesuré {len(tl)})")
    if tl:
        durs = [e - s for _, _, s, e in tl]
        check(all(abs(x - 320.0) < 0.01 for x in durs),
              f"T3: émissions 320,000 µs (min {min(durs):.3f} "
              f"max {max(durs):.3f})")
        starts = [s for _, _, s, _ in tl]
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        check(all(g >= 320.0 - 0.01 for g in gaps),
              f"T3: départs TX ≥ 320 µs (min {min(gaps):.3f})")

    # ---------- T4 : latences rafale ----------
    print("\n=== T4 : latences rafale — cible étalement ≤ 3 ms "
          "CONSERVÉE (actée Jérôme) ; références v3 : 3,04 / 21,17 / "
          "11,73 ms ===")
    if len(w) >= 2:
        first_ms = w[0][0] / FS * 1000.0
        last_ms = w[-1][0] / FS * 1000.0
        spread = last_ms - first_ms
        d_first = first_ms - 5.0        # 1re arrivée RX à 5 ms
        d_last = last_ms - 17.48        # dernière arrivée à 17,48 ms
        print(f"  1er mapping à {first_ms:.2f} ms, dernier à {last_ms:.2f} ms")
        print(f"  étalement drain = {spread:.2f} ms (cible ≤ 3, v3 : 3,04)")
        print(f"  1re arrivée→1er mapping = {d_first:.2f} ms "
              f"(cible ≤ 24, v3 : 21,17)")
        print(f"  dernière arrivée→dernier mapping = {d_last:.2f} ms "
              f"(cible ≤ 12, v3 : 11,73)")
        check(spread <= 3.0, f"T4: étalement drain ≤ 3 ms (mesuré {spread:.2f})")
        check(d_first <= 24.0, f"T4: 1re arr.→1er mapping ≤ 24 ms "
              f"(mesuré {d_first:.2f})")
        check(0 <= d_last <= 12.0, f"T4: dern. arr.→dern. mapping ≤ 12 ms "
              f"(mesuré {d_last:.2f})")

    # ---------- vecteurs de référence ----------
    print("\n=== Références : z8_t9c_mapping / z8_t9d_running ===")
    for name, seq_att, tx_att in (
            ("z8_t9c_mapping",
             [("11", 0x3C), ("13", 0x40), ("13", 0x00)], 9),
            ("z8_t9d_running",
             [("11", 0x3C), ("13", 0x40), ("11", 0x3E), ("13", 0x41)], 8)):
        d = sidecar(name)
        c = counters(name)
        w = reglog_writes(name)
        seq = [(r, v) for _, r, v in w]
        check(d["rx_lost"] == 0, f"Ref {name}: rx_lost=0 "
              f"(mesuré {d['rx_lost']})")
        check(seq == seq_att, f"Ref {name}: séquence (mesuré {seq})")
        conserve = d["tx_bytes"] + occ_tx(c) + c["tx_ovf"]
        check(conserve == tx_att,
              f"Ref {name}: conservation TX == {tx_att} "
              f"(mesuré {d['tx_bytes']}+{occ_tx(c)}+{c['tx_ovf']})")
        check(d["tx_bytes"] == tx_att,
              f"Ref {name}: tx_bytes={tx_att} (mesuré {d['tx_bytes']})")

    # ---------- T5 : multi-canaux ----------
    print("\n=== T5 : z8_t9e_multichan ===")
    name = "z8_t9e_multichan"
    d = sidecar(name)
    c = counters(name)
    w = reglog_writes(name)
    seq = [(r, v) for _, r, v in w]
    expected = [("11", 0x3C), ("13", 0x40), ("11", 0x40), ("13", 0x41),
                ("11", 0x43), ("13", 0x42)]
    check(d["rx_lost"] == 0, f"T5: rx_lost=0 (mesuré {d['rx_lost']})")
    check(seq == expected, f"T5: 6 écritures multi-canaux attendues "
          f"(mesuré {seq})")
    check(c["cmd_head"] == c["cmd_tail"] == 6,
          f"T5: CMDFIFO 6/6 (mesuré {c['cmd_head']}/{c['cmd_tail']})")
    check(c["isr_cnt"] >= 1, f"T5: isr_cnt≥1 (mesuré {c['isr_cnt']})")
    conserve = d["tx_bytes"] + occ_tx(c) + c["tx_ovf"]
    check(conserve == 12,
          f"T5: conservation TX == 12 (mesuré {d['tx_bytes']}+"
          f"{occ_tx(c)}+{c['tx_ovf']})")
    check(d["tx_bytes"] == 12, f"T5: tx_bytes=12 (mesuré {d['tx_bytes']})")

    # ---------- T6 : stress ----------
    print("\n=== T6 : z8_stress_soutenu (rx_lost attendu 22, ISR hors "
          "scope ; tx_ovf mesuré — risque H3) ===")
    name = "z8_stress_soutenu"
    d = sidecar(name)
    c = counters(name)
    print(f"  rx_bytes={d['rx_bytes']} rx_lost={d['rx_lost']} "
          f"tx_bytes={d['tx_bytes']} push={c['push_cnt']} "
          f"pop={c['pop_cnt']} isr_cnt={c['isr_cnt']} "
          f"cmd={c['cmd_head']}/{c['cmd_tail']} tx_ovf={c['tx_ovf']} "
          f"occ_tx={occ_tx(c)}")
    check(d["rx_lost"] == 22,
          f"T6: rx_lost=22 attendu (ISR inchangé) — mesuré {d['rx_lost']}")
    conserve = d["tx_bytes"] + occ_tx(c) + c["tx_ovf"]
    attendu = 3 + c["push_cnt"] + c["rx_ovf"]
    check(conserve == attendu,
          f"T6: conservation TX tx_bytes+occ+tx_ovf == 3+push_cnt+rx_ovf "
          f"({conserve} == {attendu})")
    check(c["rx_ovf"] == 0 and c["cmd_ovf"] == 0,
          f"T6: ovf rx/cmd nuls (rx={c['rx_ovf']} cmd={c['cmd_ovf']})")
    check(c["push_cnt"] - c["pop_cnt"] == (c["rx_head"] - c["rx_tail"]) % 64,
          "T6: compteurs cohérents")
    if c["tx_ovf"] > 0:
        print(f"  FINDING H3 : tx_ovf={c['tx_ovf']} — le différé TX a "
              f"fait déborder la TXFIFO 64 octets pendant un backlog "
              f"(trade-off cmd>TX) ; à arbitrer (borne du différé, "
              f"ex. seuil d'occupation)")
    else:
        print(f"  tx_ovf=0 — le différé TX n'a pas fait déborder la "
              f"TXFIFO sur ce vecteur (H3 non confirmé)")

    print(f"\n---\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
