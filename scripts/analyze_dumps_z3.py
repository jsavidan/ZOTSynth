#!/usr/bin/env python3
"""analyze_dumps_z3.py — vérifie les vecteurs UART MIDI Z3 (preuve mesurée).

Contrôles (grille X de la NOTE-Z3 §7) :
  A. Conformité sidecar (5 vecteurs) : uart=true, baud 31250, SHA256
     recalculés identiques (pcm, filt, reglog, tx, txlog, rx, script).
  B. T8 (uart_t8_tx) : TX = 90 3C 40 ; txlog = 3 émissions de 320 µs
     exactes (trame 10 bits / 31250 bauds), départs espacés d'au moins
     320 µs (poll TXBUSY).
  C. T9 echo (uart_t9_echo) : TX = démarrage + 6 octets RX écholés dans
     l'ordre ; rx_lost = 0 ; reglog : chaque octet lu ($18) suit une
     lecture $19 renvoyant RXRDY=1.
  D. T9 burst (uart_t9_burst) : seul 0x11 écholé ; rx_lost = 2 ; aucun
     flag d'overrun (toutes les lectures $19 ⊆ {00,01,02,03}).
  E. T9 rate (uart_t9_rate) : 20 octets à 320 µs, pertes silencieuses
     mesurées (rx_lost ≥ 1), écho partiel cohérent (écholés + perdus
     + pending = 20).
  F. Pilote (uart_pilote) : reglog = init filtre puis séquence
     W $11=3C, W $13=40, W $11=40, W $13=60 (note→CUTOFF, vélocité→
     VOLUME) ; TX = démarrage + écho des 9 octets ; rx_lost = 0.

Usage : python3 scripts/analyze_dumps_z3.py [dumps_dir]
Code de sortie 0 si tous les contrôles passent, 1 sinon.
"""

import json
import hashlib
import os
import struct
import sys

DUMPS = sys.argv[1] if len(sys.argv) > 1 else "resultats/z3/dumps"
STARTUP = bytes([0x90, 0x3C, 0x40])

failures = []
checks = 0


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"FAIL: {msg}")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load(name):
    with open(os.path.join(DUMPS, name + ".json")) as f:
        meta = json.load(f)
    tx = b""
    txp = os.path.join(DUMPS, name + ".mid")
    if os.path.exists(txp):
        tx = open(txp, "rb").read()
    txlog = []
    tlp = os.path.join(DUMPS, name + ".txlog")
    if os.path.exists(tlp):
        for line in open(tlp):
            line = line.strip()
            if line:
                s, b, t0, t1 = line.split(",")
                txlog.append((int(s), int(b, 16), float(t0), float(t1)))
    reglog = []
    rp = os.path.join(DUMPS, name + ".reglog")
    if os.path.exists(rp):
        for line in open(rp):
            line = line.strip()
            if line:
                s, op, r, v = line.split(",")
                reglog.append((int(s), op, int(r, 16), int(v, 16)))
    return meta, tx, txlog, reglog


def main():
    names = ["uart_t8_tx", "uart_t9_echo", "uart_t9_burst",
             "uart_t9_rate", "uart_pilote"]

    # --- A. conformité sidecar ---
    for name in names:
        meta, tx, txlog, reglog = load(name)
        check(meta.get("uart") is True, f"{name} : sidecar uart=true")
        check(meta.get("uart_baud") == 31250, f"{name} : uart_baud=31250")
        check(meta.get("pcm_sha256") == sha256_file(
            os.path.join(DUMPS, name + ".pcm")), f"{name} : pcm_sha256")
        check(meta.get("filt_sha256") == sha256_file(
            os.path.join(DUMPS, name + "_filt.pcm")), f"{name} : filt_sha256")
        check(meta.get("reglog_sha256") == sha256_file(
            os.path.join(DUMPS, name + ".reglog")), f"{name} : reglog_sha256")
        check(meta.get("tx_sha256") == sha256_file(
            os.path.join(DUMPS, name + ".mid")), f"{name} : tx_sha256")
        check(meta.get("txlog_sha256") == sha256_file(
            os.path.join(DUMPS, name + ".txlog")), f"{name} : txlog_sha256")
        check(meta.get("tx_bytes") == len(tx), f"{name} : tx_bytes cohérent")
        check(meta.get("tx_bytes") == len(txlog), f"{name} : txlog complet")
        if meta.get("rx_file"):
            check(meta.get("rx_sha256") == sha256_file(meta["rx_file"]),
                  f"{name} : rx_sha256")
        check(meta.get("script_sha256") == sha256_file(
            os.path.join("scripts/dumps-z3", name + ".txt")),
            f"{name} : script_sha256")

    # --- B. T8 ---
    meta, tx, txlog, reglog = load("uart_t8_tx")
    check(tx == STARTUP, f"T8 : TX = 90 3C 40 (mesuré {tx.hex()})")
    check(len(txlog) == 3, f"T8 : 3 émissions dans le txlog ({len(txlog)})")
    for i, (s, b, t0, t1) in enumerate(txlog):
        check(abs((t1 - t0) - 320.0) <= 1.0,
              f"T8 : émission {i} = 320 µs (mesuré {t1 - t0:.3f})")
        check(b == STARTUP[i], f"T8 : octet {i} = {STARTUP[i]:02X}")
    for i in range(1, len(txlog)):
        gap = txlog[i][2] - txlog[i - 1][2]
        check(gap >= 319.0,
              f"T8 : départs espacés de ≥ 320 µs (mesuré {gap:.3f})")
    check(meta.get("rx_lost") == 0, "T8 : rx_lost = 0")

    # --- C. T9 echo ---
    meta, tx, txlog, reglog = load("uart_t9_echo")
    rx = open(meta["rx_file"], "rb").read()
    check(tx == STARTUP + rx,
          f"T9 echo : TX = démarrage + écho des {len(rx)} octets "
          f"(mesuré {tx.hex()})")
    check(meta.get("rx_lost") == 0, "T9 echo : rx_lost = 0")
    reads18 = [v for s, op, r, v in reglog if op == "R" and r == 0x18]
    check(reads18 == list(rx),
          f"T9 echo : lectures $18 = octets RX dans l'ordre")
    # chaque lecture $18 suit une lecture $19 avec RXRDY=1
    ok_pattern = True
    for i, (s, op, r, v) in enumerate(reglog):
        if op == "R" and r == 0x18:
            prev = [x for x in reglog[:i] if x[1] == "R" and x[2] == 0x19]
            if not prev or not (prev[-1][3] & 0x01):
                ok_pattern = False
    check(ok_pattern, "T9 echo : chaque lecture $18 précède une $19 avec RXRDY=1")

    # --- D. T9 burst ---
    meta, tx, txlog, reglog = load("uart_t9_burst")
    check(tx == STARTUP + bytes([0x11]),
          f"T9 burst : seul 0x11 écholé (mesuré {tx.hex()})")
    check(meta.get("rx_lost") == 2,
          f"T9 burst : rx_lost = 2 (mesuré {meta.get('rx_lost')})")
    mstatus_vals = {v for s, op, r, v in reglog if op == "R" and r == 0x19}
    check(mstatus_vals <= {0x00, 0x01, 0x02, 0x03},
          f"T9 burst : aucun flag d'overrun (MSTATUS lus : "
          f"{sorted(hex(v) for v in mstatus_vals)})")

    # --- E. T9 rate ---
    meta, tx, txlog, reglog = load("uart_t9_rate")
    rx = open(meta["rx_file"], "rb").read()
    echoed = len(tx) - len(STARTUP)
    lost = meta.get("rx_lost", 0)
    check(tx.startswith(STARTUP), "T9 rate : TX commence par le démarrage")
    check(lost >= 1,
          f"T9 rate : pertes silencieuses mesurées (rx_lost = {lost})")
    check(echoed + lost <= len(rx),
          f"T9 rate : écholés ({echoed}) + perdus ({lost}) ≤ {len(rx)}")
    check(echoed + lost >= len(rx) - 1,
          f"T9 rate : écholés + perdus + pending = {len(rx)} "
          f"(écholés={echoed}, perdus={lost})")
    print(f"INFO T9 rate : {len(rx)} octets RX à 320 µs → {echoed} écholés, "
          f"{lost} perdus silencieusement (driver polling-echo)")

    # --- F. pilote ---
    meta, tx, txlog, reglog = load("uart_pilote")
    rx = open(meta["rx_file"], "rb").read()
    check(tx == STARTUP + rx,
          f"Pilote : TX = démarrage + écho des {len(rx)} octets")
    check(meta.get("rx_lost") == 0, "Pilote : rx_lost = 0")
    writes = [(r, v) for s, op, r, v in reglog if op == "W"]
    # init puis séquence de mapping note→CUTOFF / vélocité→VOLUME
    seq = [(0x11, 0x3C), (0x13, 0x40), (0x11, 0x40), (0x13, 0x60)]
    idx = 0
    for w in writes:
        if idx < len(seq) and w == seq[idx]:
            idx += 1
    check(idx == len(seq),
          f"Pilote : séquence mapping note→CUTOFF/vélocité→VOLUME "
          f"(trouvée {idx}/{len(seq)} : {seq})")
    init = [(0x10, 0x00), (0x11, 0x40), (0x12, 0x04), (0x13, 0x40)]
    check(writes[:4] == init,
          f"Pilote : init filtre (CONFIG=LP, CUTOFF=64, RES=4, VOL=64) "
          f"(mesuré {writes[:4]})")

    print(f"---\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
