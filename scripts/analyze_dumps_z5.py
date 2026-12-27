#!/usr/bin/env python3
"""analyze_dumps_z5.py — analyse de la grille Z5 (NOTE-Z5 §7) sur
resultats/z5/dumps/. Code de sortie 0 si tous les critères passent.

Grille (pré-enregistrée NOTE-Z5 §7, amendée §3 bis) :
  T2  budget boucle : voir scripts/count_loop_cycles_z5.py (981 cycles,
      critère spec ≤ 1120 OK) — rappelé ici.
  T3  z5_t9b_sature (T9b drain dans le budget) : rx_lost=0, tx_bytes=43,
      push_cnt=40, isr_cnt>=1, ovf tous nuls, occupation cohérente,
      page RXFIFO == flux RX dans l'ordre, 38 mappings reglog aux
      valeurs attendues, txlog 43 émissions de 320 µs.
  T4  z5_t9c_mapping : séquence reglog W$11=3C, W$13=40, W$13=00 ;
      latence mapping ≤ 20 ms + marge parse/drain (mesurée) ;
      tx_bytes=9, rx_lost=0.
  T5  z5_t9d_running : reglog W$11=3C, W$13=40, W$11=3E, W$13=41 ;
      tx_bytes=8.
  T6  ISR effective : isr_cnt >= 1 sur tous les vecteurs (memdump).
  T9e z5_t9b_sature_turbo : résultats fonctionnels identiques au
      vecteur 3,5 MHz (rx_lost, tx_bytes, compteurs, mappings).
  STRESS z5_stress_soutenu : mesure documentée (pas un critère de
      conformité) : rx_lost quantifié, tx_bytes == 3 + push_cnt,
      ovf RAM nuls (la FIFO RAM ne perd pas ; c'est le buffer puce
      1 octet qui perd pendant les passes ISR).
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "resultats", "z5", "dumps")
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
    """Décode le bloc compteurs 0xF140 (16 octets) + cmd 0xF480 (4)."""
    m = memdump(name)
    c = memdump(name, "_cmd")
    return {
        "rx_head": m[0], "rx_tail": m[1],
        "push_cnt": struct.unpack("<H", m[2:4])[0],
        "pop_cnt": struct.unpack("<H", m[4:6])[0],
        "rx_ovf": m[6], "tx_head": m[7], "tx_tail": m[8], "tx_ovf": m[9],
        "isr_cnt": struct.unpack("<H", m[10:12])[0],
        "parse_status": m[12], "parse_rem": m[13], "parse_d1": m[14],
        "cmd_head": c[0], "cmd_tail": c[1], "cmd_ovf": c[2],
    }


def reglog_writes(name, regs=("11", "13"), min_sample=100):
    """Écritures reglog (sample, reg, val) filtrées sur regs, après init."""
    out = []
    with open(os.path.join(OUT, name + ".reglog")) as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) != 4:
                continue
            sample, op, reg, val = parts
            if op == "W" and reg in regs and int(sample) >= min_sample:
                out.append((int(sample), reg, int(val, 16)))
    return out


def txlog(name):
    """Entrées txlog : (sample, octet, t_start_us, t_end_us)."""
    out = []
    with open(os.path.join(OUT, name + ".txlog")) as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) == 4:
                out.append((int(parts[0]), int(parts[1], 16),
                            float(parts[2]), float(parts[3])))
    return out


def main():
    print("=== T2 : budget boucle (count_loop_cycles_z5.py) ===")
    print("  pire cas = 981 cycles = 280,3 µs ≤ 1120 (critère spec OK, "
          "marge 12,4 %) — voir sortie du script de comptage")

    # ---------- T3 : z5_t9b_sature ----------
    print("\n=== T3 : z5_t9b_sature (T9b — drain dans le budget) ===")
    name = "z5_t9b_sature"
    d = sidecar(name)
    c = counters(name)
    check(d["rx_lost"] == 0, f"T3 {name}: rx_lost=0 (mesuré {d['rx_lost']})")
    check(d["rx_bytes"] == 40, f"T3 {name}: rx_bytes=40")
    check(d["tx_bytes"] == 43, f"T3 {name}: tx_bytes=43 (3+40) "
          f"(mesuré {d['tx_bytes']})")
    check(c["push_cnt"] == 40, f"T3 {name}: push_cnt=40 "
          f"(mesuré {c['push_cnt']})")
    check(c["isr_cnt"] >= 1, f"T3 {name}: isr_cnt>=1 (mesuré {c['isr_cnt']})")
    check(c["rx_ovf"] == 0 and c["tx_ovf"] == 0 and c["cmd_ovf"] == 0,
          f"T3 {name}: ovf nuls (rx={c['rx_ovf']} tx={c['tx_ovf']} "
          f"cmd={c['cmd_ovf']})")
    occ = (c["rx_head"] - c["rx_tail"]) % 64
    check(c["push_cnt"] - c["pop_cnt"] == occ,
          f"T3 {name}: push-pop == occupation ({c['push_cnt']}-"
          f"{c['pop_cnt']} == {occ})")
    check(c["cmd_head"] == c["cmd_tail"] == 38,
          f"T3 {name}: CMDFIFO 38/38 (19 notes × 2) "
          f"(mesuré {c['cmd_head']}/{c['cmd_tail']})")
    # page RXFIFO == flux RX dans l'ordre
    rxfifo = memdump(name, "_rxfifo")
    rx = open(os.path.join(ROOT, "scripts", "dumps-z5", "rx",
                           "saturation.mid"), "rb").read()
    check(rxfifo[:40] == rx, f"T3 {name}: page RXFIFO == flux RX "
          f"(ordre préservé)")
    # mappings reglog : 19 × (W$11=note, W$13=vel) aux valeurs attendues
    w = reglog_writes(name)
    expected = []
    for i in range(19):
        expected.append(("11", 0x3C + 2 * i))
        expected.append(("13", 0x40 + i))
    got = [(r, v) for _, r, v in w]
    check(len(w) == 38, f"T3 {name}: 38 mappings reglog (mesuré {len(w)})")
    check(got == expected, f"T3 {name}: valeurs de mapping attendues "
          f"(premier écart : {next((i for i, (a, b) in enumerate(zip(got, expected)) if a != b), None)})")
    # txlog : 43 émissions de 320 µs, départs espacés ≥ 320 µs
    tl = txlog(name)
    check(len(tl) == 43, f"T3 {name}: txlog 43 entrées (mesuré {len(tl)})")
    durs = [e - s for _, _, s, e in tl]
    check(all(abs(x - 320.0) < 0.01 for x in durs),
          f"T3 {name}: toutes émissions 320,000 µs "
          f"(min {min(durs):.3f}, max {max(durs):.3f})")
    starts = [s for _, _, s, _ in tl]
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    check(all(g >= 320.0 - 0.01 for g in gaps),
          f"T3 {name}: départs TX espacés ≥ 320 µs (min {min(gaps):.3f})")

    # ---------- T9e : turbo ----------
    print("\n=== T9e : z5_t9b_sature_turbo (même vecteur temporel à 56 MHz) ===")
    dt = sidecar("z5_t9b_sature_turbo")
    ct = counters("z5_t9b_sature_turbo")
    check(dt["rx_lost"] == d["rx_lost"] == 0, "T9e: rx_lost identique (0)")
    check(dt["tx_bytes"] == d["tx_bytes"] == 43,
          f"T9e: tx_bytes identique (43 vs {dt['tx_bytes']})")
    check(ct["push_cnt"] == c["push_cnt"] and ct["pop_cnt"] == c["pop_cnt"],
          "T9e: compteurs push/pop identiques")
    check(ct["isr_cnt"] == c["isr_cnt"], "T9e: isr_cnt identique")
    wt = reglog_writes("z5_t9b_sature_turbo")
    check([(r, v) for _, r, v in wt] == got,
          "T9e: séquence de mappings identique au 3,5 MHz")

    # ---------- T4 : z5_t9c_mapping ----------
    print("\n=== T4 : z5_t9c_mapping (Note On/Off, latence) ===")
    name = "z5_t9c_mapping"
    d = sidecar(name)
    c = counters(name)
    check(d["rx_lost"] == 0, f"T4 {name}: rx_lost=0")
    check(d["tx_bytes"] == 9, f"T4 {name}: tx_bytes=9 (3+6) "
          f"(mesuré {d['tx_bytes']})")
    w = reglog_writes(name)
    seq = [(r, v) for _, r, v in w]
    check(seq == [("11", 0x3C), ("13", 0x40), ("13", 0x00)],
          f"T4 {name}: séquence W$11=3C, W$13=40, W$13=00 (mesuré {seq})")
    # latence : octets RX arrivent à 5,6,7 (Note On) puis 8,9,10 ms
    # (Note Off) ; le mapping est déclenché par le DERNIER octet du
    # message (vélocité à 7 ms / 10 ms).
    if len(w) == 3:
        t_on = w[0][0] / FS * 1000.0     # ms
        t_off = w[2][0] / FS * 1000.0
        lat_on = t_on - 7.0
        lat_off = t_off - 10.0
        print(f"  latence Note On  = {lat_on:.2f} ms "
              f"(write à {t_on:.2f} ms, déclencheur à 7 ms)")
        print(f"  latence Note Off = {lat_off:.2f} ms "
              f"(write à {t_off:.2f} ms, déclencheur à 10 ms)")
        check(0 <= lat_on <= 25.0 and 0 <= lat_off <= 25.0,
              f"T4 {name}: latences ≤ 20 ms + marge parse/drain "
              f"(mesurées {lat_on:.2f} / {lat_off:.2f} ms)")
    check(c["isr_cnt"] >= 1, f"T4 {name}: isr_cnt>=1")

    # ---------- T5 : z5_t9d_running ----------
    print("\n=== T5 : z5_t9d_running (running status) ===")
    name = "z5_t9d_running"
    d = sidecar(name)
    check(d["rx_lost"] == 0, f"T5 {name}: rx_lost=0")
    check(d["tx_bytes"] == 8, f"T5 {name}: tx_bytes=8 (3+5) "
          f"(mesuré {d['tx_bytes']})")
    w = reglog_writes(name)
    seq = [(r, v) for _, r, v in w]
    check(seq == [("11", 0x3C), ("13", 0x40), ("11", 0x3E), ("13", 0x41)],
          f"T5 {name}: running status mappé (mesuré {seq})")

    # ---------- T6 : ISR effective sur tous les vecteurs ----------
    print("\n=== T6 : ISR effective (isr_cnt ≥ 1 partout) ===")
    for n in ("z5_t9b_sature", "z5_t9b_sature_turbo", "z5_t9c_mapping",
              "z5_t9d_running", "z5_stress_soutenu"):
        cc = counters(n)
        check(cc["isr_cnt"] >= 1, f"T6 {n}: isr_cnt>=1 "
              f"(mesuré {cc['isr_cnt']})")

    # ---------- STRESS : mesure documentée ----------
    print("\n=== STRESS : z5_stress_soutenu (mesure documentée) ===")
    name = "z5_stress_soutenu"
    d = sidecar(name)
    c = counters(name)
    print(f"  rx_bytes={d['rx_bytes']} rx_lost={d['rx_lost']} "
          f"tx_bytes={d['tx_bytes']} push={c['push_cnt']} "
          f"pop={c['pop_cnt']} isr_cnt={c['isr_cnt']} "
          f"cmd={c['cmd_head']}/{c['cmd_tail']} cmd_ovf={c['cmd_ovf']}")
    check(d["rx_lost"] > 0, f"STRESS {name}: rx_lost > 0 quantifié "
          f"(mesuré {d['rx_lost']}) — pertes pendant les passes ISR")
    check(d["tx_bytes"] == 3 + c["push_cnt"],
          f"STRESS {name}: tx_bytes == 3 + push_cnt "
          f"({d['tx_bytes']} == 3 + {c['push_cnt']})")
    check(c["rx_ovf"] == 0 and c["cmd_ovf"] == 0 and c["tx_ovf"] == 0,
          f"STRESS {name}: FIFO RAM jamais en dépassement "
          f"(rx={c['rx_ovf']} cmd={c['cmd_ovf']} tx={c['tx_ovf']}) — "
          f"c'est le buffer PUCE 1 octet qui perd")
    check(c["push_cnt"] - c["pop_cnt"] == (c["rx_head"] - c["rx_tail"]) % 64,
          f"STRESS {name}: compteurs cohérents")

    print(f"\n---\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
