#!/usr/bin/env python3
"""analyze_turbo_z4.py — analyse de la passe turbo Z4 (grille T, NOTE-Z4 §4).

Contrôles :
  T2/T3 : replay stim @ 3,5 MHz — PCM identique à la référence sur le
          préfixe commun (min des comptes), delta de compte ≤ 1 (frontière
          fp documentée z3b), 0 mismatch de lecture R.
  T4    : replay @ 56 MHz == replay @ 3,5 MHz (SHA256 fichiers complets).
  T5    : re-exécution @ 56 MHz — carte de dérive par vecteur :
          identique ou écart max abs (brut u16le / filtré s16le) + delta
          de compte ; tableau imprimé.
  T6    : UART @ 56 MHz — rx_lost par vecteur vs 3,5 MHz, durées TX
          toujours 320 µs (txlog).

Usage : python3 scripts/analyze_turbo_z4.py
Code de sortie 0 si T2/T3/T4/T6 passent (T5 est une mesure documentée,
pas un verdict binaire — la dérive du chemin registres est attendue).
"""

import json
import hashlib
import os
import struct
import sys

REPLAY = "resultats/z4/replay"
REPLAY_TURBO = "resultats/z4/replay-turbo"
TURBO = "resultats/z4/turbo"

REFS = {
    "z1": "resultats/z2/dumps-z1-regen",
    "z3b": "resultats/z3b/dumps",
    "z3": "resultats/z3/dumps",
    "z2": "resultats/z2/dumps",
}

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


def load_u16(path):
    raw = open(path, "rb").read()
    return struct.unpack("<%dH" % (len(raw) // 2), raw)


def load_s16(path):
    raw = open(path, "rb").read()
    return struct.unpack("<%dh" % (len(raw) // 2), raw)


def max_abs_diff(a, b):
    n = min(len(a), len(b))
    return max((abs(a[i] - b[i]) for i in range(n)), default=0)


def main():
    # --- T2/T3 : replay @ 3,5 MHz vs références ---
    replay_names = sorted(fn[:-5] for fn in os.listdir(REPLAY)
                          if fn.endswith(".json"))
    check(len(replay_names) == 27,
          f"T2 : 27 vecteurs replay ({len(replay_names)})")
    count_deltas = []
    for name in replay_names:
        meta = json.load(open(os.path.join(REPLAY, name + ".json")))
        # localisation de la référence via replay_file / stim
        ref_dir = ("resultats/z3b/dumps" if "retrigger" in name or
                   "cont1" in name else "resultats/z2/dumps-z1-regen")
        ref_pcm = os.path.join(ref_dir, name + ".pcm")
        if not os.path.exists(ref_pcm):
            check(False, f"T2 {name} : référence introuvable {ref_pcm}")
            continue
        a = load_u16(os.path.join(REPLAY, name + ".pcm"))
        b = load_u16(ref_pcm)
        n = min(len(a), len(b))
        check(a[:n] == b[:n],
              f"T2 {name} : préfixe commun ({n}) bit-identique")
        delta = abs(len(a) - len(b))
        count_deltas.append(delta)
        check(delta <= 1,
              f"T2 {name} : delta de compte ≤ 1 (mesuré {delta}, "
              f"replay={len(a)} ref={len(b)})")
        check(meta.get("replay_read_mismatches", 0) == 0,
              f"T3 {name} : 0 mismatch de lecture "
              f"(mesuré {meta.get('replay_read_mismatches')})")
    print(f"INFO T2 : deltas de compte replay vs référence : "
          f"{sorted(set(count_deltas))} (frontière fp documentée z3b)")

    # --- T4 : replay @ 56 MHz == replay @ 3,5 MHz ---
    turbo_names = sorted(fn[:-5] for fn in os.listdir(REPLAY_TURBO)
                         if fn.endswith(".json")) if os.path.isdir(REPLAY_TURBO) else []
    check(len(turbo_names) == len(replay_names),
          f"T4 : {len(turbo_names)} replays turbo")
    for name in turbo_names:
        h1 = sha256_file(os.path.join(REPLAY, name + ".pcm"))
        h2 = sha256_file(os.path.join(REPLAY_TURBO, name + ".pcm"))
        check(h1 == h2, f"T4 {name} : replay 56 MHz == replay 3,5 MHz")

    # --- T5 : carte de dérive re-exécution @ 56 MHz ---
    print("\n--- T5 : carte de dérive re-exécution @ 56 MHz vs 3,5 MHz ---")
    print(f"{'vecteur':24s} {'brut':>22s} {'filtré':>22s}")
    drift = []
    if os.path.isdir(TURBO):
        for fn in sorted(os.listdir(TURBO)):
            if not fn.endswith(".json"):
                continue
            name = fn[:-5]
            meta = json.load(open(os.path.join(TURBO, fn)))
            # référence : même nom dans le bon dir
            ref_dir = None
            for key, d in REFS.items():
                if os.path.exists(os.path.join(d, name + ".pcm")):
                    ref_dir = d
                    break
            if ref_dir is None:
                continue
            ref = load_u16(os.path.join(ref_dir, name + ".pcm"))
            tur = load_u16(os.path.join(TURBO, name + ".pcm"))
            n = min(len(ref), len(tur))
            d_brut = max_abs_diff(ref[:n], tur[:n])
            same_brut = (d_brut == 0 and len(ref) == len(tur))
            d_filt = ""
            same_filt = None
            fp_ref = os.path.join(ref_dir, name + "_filt.pcm")
            fp_tur = os.path.join(TURBO, name + "_filt.pcm")
            if os.path.exists(fp_ref) and os.path.exists(fp_tur):
                rf = load_s16(fp_ref)
                tf = load_s16(fp_tur)
                m = min(len(rf), len(tf))
                d_filt_v = max_abs_diff(rf[:m], tf[:m])
                same_filt = (d_filt_v == 0 and len(rf) == len(tf))
                d_filt = f"{'identique' if same_filt else 'max|Δ|=%d' % d_filt_v}"
            brut_s = "identique" if same_brut else f"max|Δ|={d_brut}"
            print(f"{name:24s} {brut_s:>22s} {d_filt:>22s}")
            drift.append((name, same_brut, same_filt, d_brut))
    n_identical = sum(1 for d in drift if d[1])
    print(f"\nINFO T5 : {n_identical}/{len(drift)} vecteurs brut "
          f"bit-identiques à 56 MHz ; les autres dérivent (chemin "
          f"registres, attendu spec §6ter)")

    # --- T6 : UART @ 56 MHz ---
    print("\n--- T6 : UART @ 56 MHz vs 3,5 MHz ---")
    for name in ("uart_t8_tx", "uart_t9_echo", "uart_t9_burst",
                 "uart_t9_rate", "uart_pilote"):
        p35 = os.path.join(REFS["z3"], name + ".json")
        p56 = os.path.join(TURBO, name + ".json")
        if not (os.path.exists(p35) and os.path.exists(p56)):
            continue
        m35 = json.load(open(p35))
        m56 = json.load(open(p56))
        print(f"{name:16s} rx_lost 3,5 MHz={m35.get('rx_lost')} "
              f"56 MHz={m56.get('rx_lost')}  "
              f"tx_bytes 3,5={m35.get('tx_bytes')} 56={m56.get('tx_bytes')}")
        # durées TX toujours 320 µs (horloge propre) ?
        txlog = os.path.join(TURBO, name + ".txlog")
        if os.path.exists(txlog):
            durs = []
            for line in open(txlog):
                parts = line.strip().split(",")
                if len(parts) == 4:
                    durs.append(float(parts[3]) - float(parts[2]))
            if durs:
                ok = all(abs(d - 320.0) <= 1.0 for d in durs)
                check(ok, f"T6 {name} : émissions TX = 320 µs à 56 MHz "
                          f"(min={min(durs):.1f}, max={max(durs):.1f})")
        if name == "uart_t9_rate":
            check(m56.get("rx_lost", 99) <= m35.get("rx_lost", 99),
                  f"T6 {name} : rx_lost ne augmente pas en turbo "
                  f"(3,5 MHz={m35.get('rx_lost')}, 56 MHz={m56.get('rx_lost')})")

    print(f"\n---\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
