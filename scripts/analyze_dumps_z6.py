#!/usr/bin/env python3
"""analyze_dumps_z6.py — analyse de la grille Z6 (NOTE-Z6 §3 amendée)
sur resultats/z6/dumps/. Code de sortie 0 si tous les critères passent.

  T2  budget : comptage v3 (charge 777 ≤ 800 ; idle garde 4 : 959
      ≤ 1120) — vérifié par count_loop_cycles_z6.py dans le runner.
  T3  z6_t9b_sature : non-régression fonctionnelle (rx_lost=0,
      tx_bytes=43, push=pop=40, isr_cnt≥1, ovf nuls, occupation
      cohérente, RXFIFO==flux, 38 mappings valeurs exactes, txlog
      43 × 320 µs).
  T4  latences rafale (G2) sur z6_t9b_sature : étalement drain
      ≤ 3 ms ; 1re arrivée (5 ms)→1er mapping ≤ 24 ms (20 + passe
      ISR ~4 ms) ; dernière arrivée (17,48 ms)→dernier mapping
      ≤ 12 ms. Références v2 : 4,90 ms / 21,25 ms / 13,67 ms.
  T5  z6_t9e_multichan (G3) : 6 écritures reglog aux valeurs
      attendues (3C/40, 40/41, 43/42), tx_bytes=12, rx_lost=0.
  T6  z6_stress_soutenu : rx_lost mesuré (référence v2 : 22),
      tx_bytes == 3 + push_cnt, ovf RAM nuls, compteurs cohérents.
  +   z6_t9c_mapping / z6_t9d_running : séquences reglog attendues
      (non-régression des vecteurs de référence).
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "resultats", "z6", "dumps")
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
    print("=== T2 : budget (count_loop_cycles_z6.py, voir runner) ===")
    print("  charge 777 cycles ≤ 800 (cible G1) ; idle garde 4 : 959 ≤ 1120")

    # ---------- T3 : z6_t9b_sature ----------
    print("\n=== T3 : z6_t9b_sature (non-régression fonctionnelle) ===")
    name = "z6_t9b_sature"
    d = sidecar(name)
    c = counters(name)
    check(d["rx_lost"] == 0, f"T3: rx_lost=0 (mesuré {d['rx_lost']})")
    check(d["rx_bytes"] == 40, "T3: rx_bytes=40")
    check(d["tx_bytes"] == 43, f"T3: tx_bytes=43 (mesuré {d['tx_bytes']})")
    check(c["push_cnt"] == 40, f"T3: push_cnt=40 (mesuré {c['push_cnt']})")
    check(c["pop_cnt"] == 40, f"T3: pop_cnt=40 (mesuré {c['pop_cnt']})")
    check(c["isr_cnt"] >= 1, f"T3: isr_cnt≥1 (mesuré {c['isr_cnt']})")
    check(c["rx_ovf"] == 0 and c["tx_ovf"] == 0 and c["cmd_ovf"] == 0,
          f"T3: ovf nuls (rx={c['rx_ovf']} tx={c['tx_ovf']} cmd={c['cmd_ovf']})")
    occ = (c["rx_head"] - c["rx_tail"]) % 64
    check(c["push_cnt"] - c["pop_cnt"] == occ,
          f"T3: push-pop == occupation ({c['push_cnt']}-{c['pop_cnt']} == {occ})")
    check(c["cmd_head"] == c["cmd_tail"] == 38,
          f"T3: CMDFIFO 38/38 (mesuré {c['cmd_head']}/{c['cmd_tail']})")
    rxfifo = memdump(name, "_rxfifo")
    rx = open(os.path.join(ROOT, "scripts", "dumps-z6", "rx",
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
    tl = txlog(name)
    check(len(tl) == 43, f"T3: txlog 43 entrées (mesuré {len(tl)})")
    durs = [e - s for _, _, s, e in tl]
    check(all(abs(x - 320.0) < 0.01 for x in durs),
          f"T3: émissions 320,000 µs (min {min(durs):.3f} max {max(durs):.3f})")
    starts = [s for _, _, s, _ in tl]
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    check(all(g >= 320.0 - 0.01 for g in gaps),
          f"T3: départs TX ≥ 320 µs (min {min(gaps):.3f})")

    # ---------- T4 : latences rafale (G2) ----------
    print("\n=== T4 : latences rafale (G2) — références v2 : drain 4,90 ms, "
          "1re arr.→1er map. 21,25 ms, dern. arr.→dern. map. 13,67 ms ===")
    if len(w) >= 2:
        first_ms = w[0][0] / FS * 1000.0
        last_ms = w[-1][0] / FS * 1000.0
        spread = last_ms - first_ms
        d_first = first_ms - 5.0        # 1re arrivée RX à 5 ms
        d_last = last_ms - 17.48        # dernière arrivée à 17,48 ms
        print(f"  1er mapping à {first_ms:.2f} ms, dernier à {last_ms:.2f} ms")
        print(f"  étalement drain = {spread:.2f} ms (cible ≤ 3, v2 : 4,90)")
        print(f"  1re arrivée→1er mapping = {d_first:.2f} ms "
              f"(cible ≤ 24 = 20 + passe ISR, v2 : 21,25)")
        print(f"  dernière arrivée→dernier mapping = {d_last:.2f} ms "
              f"(cible ≤ 12, v2 : 13,67)")
        check(spread <= 3.0, f"T4: étalement drain ≤ 3 ms (mesuré {spread:.2f})")
        check(d_first <= 24.0, f"T4: 1re arr.→1er mapping ≤ 24 ms "
              f"(mesuré {d_first:.2f})")
        check(0 <= d_last <= 12.0, f"T4: dern. arr.→dern. mapping ≤ 12 ms "
              f"(mesuré {d_last:.2f})")

    # ---------- vecteurs de référence ----------
    print("\n=== Références : z6_t9c_mapping / z6_t9d_running ===")
    d = sidecar("z6_t9c_mapping")
    w = reglog_writes("z6_t9c_mapping")
    seq = [(r, v) for _, r, v in w]
    check(d["rx_lost"] == 0 and d["tx_bytes"] == 9,
          f"Ref mapping: rx_lost=0, tx_bytes=9 (mesuré {d['rx_lost']}/"
          f"{d['tx_bytes']})")
    check(seq == [("11", 0x3C), ("13", 0x40), ("13", 0x00)],
          f"Ref mapping: séquence (mesuré {seq})")
    d = sidecar("z6_t9d_running")
    w = reglog_writes("z6_t9d_running")
    seq = [(r, v) for _, r, v in w]
    check(d["rx_lost"] == 0 and d["tx_bytes"] == 8,
          f"Ref running: rx_lost=0, tx_bytes=8 (mesuré {d['rx_lost']}/"
          f"{d['tx_bytes']})")
    check(seq == [("11", 0x3C), ("13", 0x40), ("11", 0x3E), ("13", 0x41)],
          f"Ref running: séquence (mesuré {seq})")

    # ---------- T5 : multi-canaux (G3) ----------
    print("\n=== T5 : z6_t9e_multichan (G3) ===")
    name = "z6_t9e_multichan"
    d = sidecar(name)
    c = counters(name)
    w = reglog_writes(name)
    seq = [(r, v) for _, r, v in w]
    expected = [("11", 0x3C), ("13", 0x40), ("11", 0x40), ("13", 0x41),
                ("11", 0x43), ("13", 0x42)]
    check(d["rx_lost"] == 0, f"T5: rx_lost=0 (mesuré {d['rx_lost']})")
    check(d["tx_bytes"] == 12, f"T5: tx_bytes=12 (3+9) "
          f"(mesuré {d['tx_bytes']})")
    check(seq == expected, f"T5: 6 écritures multi-canaux attendues "
          f"(mesuré {seq})")
    check(c["cmd_head"] == c["cmd_tail"] == 6,
          f"T5: CMDFIFO 6/6 (mesuré {c['cmd_head']}/{c['cmd_tail']})")
    check(c["isr_cnt"] >= 1, f"T5: isr_cnt≥1 (mesuré {c['isr_cnt']})")

    # ---------- T6 : stress ----------
    print("\n=== T6 : z6_stress_soutenu (référence v2 : rx_lost=22) ===")
    name = "z6_stress_soutenu"
    d = sidecar(name)
    c = counters(name)
    print(f"  rx_bytes={d['rx_bytes']} rx_lost={d['rx_lost']} "
          f"tx_bytes={d['tx_bytes']} push={c['push_cnt']} "
          f"pop={c['pop_cnt']} isr_cnt={c['isr_cnt']} "
          f"cmd={c['cmd_head']}/{c['cmd_tail']}")
    check(d["tx_bytes"] == 3 + c["push_cnt"],
          f"T6: tx_bytes == 3 + push_cnt ({d['tx_bytes']} == 3 + "
          f"{c['push_cnt']})")
    check(c["rx_ovf"] == 0 and c["cmd_ovf"] == 0 and c["tx_ovf"] == 0,
          f"T6: ovf RAM nuls (rx={c['rx_ovf']} cmd={c['cmd_ovf']} "
          f"tx={c['tx_ovf']})")
    check(c["push_cnt"] - c["pop_cnt"] == (c["rx_head"] - c["rx_tail"]) % 64,
          "T6: compteurs cohérents")
    print(f"  rx_lost v3 = {d['rx_lost']} (v2 = 22) — cause racine "
          f"(passes ISR) non adressée en Z6, documenté NOTE-Z6 §5")

    print(f"\n---\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
