#!/usr/bin/env python3
"""analyze_stim_t1t3.py — vérifie les livrables stimulus T1-T3 (demande
MNS/S1b INBOX 2026-12-27-demande-stimulus-t1-t3).

Contrôles :
  A. Traces des 24 dumps (resultats/z2/dumps-z1-regen/stim/) : fichier
     présent par dump, en-tête CSV, temps monotones non décroissants,
     ops ∈ {L,W,R}, chaque W/R suit un L (latch préalable), manifeste
     SHA256 conforme.
  B. 3 dumps de transitions (resultats/z3b/dumps/) : sidecars complets
     (stim_*), SHA256 recalculés identiques, comportements enveloppe
     attendus mesurés sur le PCM u16le :
       - env_retrigger_course : chute brutale mi-course puis nouvelle
         montée et maintien final à 255 ;
       - env_retrigger_hold  : plateau 255 avant retrigger, chute, nouvelle
         montée, plateau final 255 ;
       - env_cont1_vs_cont0  : phase 1 ≥ 2 wraps (dents de scie), phase 2
         une seule montée puis plateau 255 sans wrap.
  C. Traces des 3 dumps : mêmes contrôles structurels qu'en A.

Usage : python3 scripts/analyze_stim_t1t3.py
Code de sortie 0 si tout passe, 1 sinon.
"""

import json
import hashlib
import os
import struct
import sys

REF = "resultats/z2/dumps-z1-regen"
STIM = os.path.join(REF, "stim")
NEW = "resultats/z3b/dumps"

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


def load_pcm(path):
    raw = open(path, "rb").read()
    return struct.unpack("<%dH" % (len(raw) // 2), raw)


def check_stim_file(path, name):
    """Contrôles structurels d'une trace de stimulus."""
    check(os.path.exists(path), f"{name} : trace stim présente")
    if not os.path.exists(path):
        return
    lines = open(path).read().splitlines()
    check(lines[0] == "t_s,op,reg,val", f"{name} : en-tête CSV")
    times = []
    ops = []
    last_latch = False
    pairing_ok = True
    for ln in lines[1:]:
        parts = ln.split(",")
        if len(parts) < 3:
            pairing_ok = False
            continue
        t = float(parts[0])
        op = parts[1]
        times.append(t)
        ops.append(op)
        if op == "L":
            last_latch = True
        elif op in ("W", "R"):
            if not last_latch:
                pairing_ok = False
        else:
            pairing_ok = False
    check(all(t2 >= t1 for t1, t2 in zip(times, times[1:])),
          f"{name} : temps monotones non décroissants")
    check(set(ops) <= {"L", "W", "R"}, f"{name} : ops ∈ {{L,W,R}}")
    check(pairing_ok, f"{name} : chaque W/R suit un latch")
    check(len(times) > 0, f"{name} : trace non vide")


def wraps(seg):
    """Nombre de transitions haut→bas (wrap dents de scie) dans seg."""
    n = 0
    for i in range(1, len(seg)):
        if seg[i - 1] > 200 and seg[i] < 55:
            n += 1
    return n


def main():
    # --- A. traces des 24 dumps ---
    names = sorted(fn[:-5] for fn in os.listdir(REF) if fn.endswith(".json"))
    check(len(names) == 24, f"24 dumps de référence ({len(names)})")
    for name in names:
        check_stim_file(os.path.join(STIM, name + ".stim.csv"), name)
    # manifeste
    manifest = os.path.join(STIM, "SHA256SUMS.txt")
    check(os.path.exists(manifest), "manifeste stim présent")
    if os.path.exists(manifest):
        for line in open(manifest):
            line = line.strip()
            if not line:
                continue
            h, fn = line.split(None, 1)
            fn = fn.strip()
            check(sha256_file(os.path.join(STIM, fn)) == h,
                  f"manifeste stim : {fn}")

    # --- B. 3 dumps de transitions ---
    for name in ("env_retrigger_course", "env_retrigger_hold",
                 "env_cont1_vs_cont0"):
        mp = os.path.join(NEW, name + ".json")
        check(os.path.exists(mp), f"{name} : sidecar présent")
        if not os.path.exists(mp):
            continue
        meta = json.load(open(mp))
        check(meta.get("stim_file") == name + ".stim.csv",
              f"{name} : sidecar stim_file")
        check(meta.get("stim_sha256") == sha256_file(
            os.path.join(NEW, name + ".stim.csv")), f"{name} : stim_sha256")
        check(meta.get("pcm_sha256") == sha256_file(
            os.path.join(NEW, name + ".pcm")), f"{name} : pcm_sha256")
        check(abs(meta.get("fa_hz", 0) - 1750000.0) < 1e-6,
              f"{name} : fA = 1750000")
        check(abs(meta.get("fs_hz", 0) - 48000.0) < 1e-6,
              f"{name} : fs = 48000")
        check_stim_file(os.path.join(NEW, name + ".stim.csv"), name)

    # comportements mesurés
    fs = 48000

    SKIP = int(0.002 * fs)   # transitoire d'init (descente enveloppe de reset)
    pcm = load_pcm(os.path.join(NEW, "env_retrigger_course.pcm"))
    check(max(pcm) == 255, "retrigger_course : max = 255 (DAC[31])")
    # chute de retrigger : la table DAC est logarithmique (dac_amp[20]=44) ;
    # à ~24 ms la course a atteint ~niveau 20 → chute ~44→0.
    drops = [i for i in range(SKIP + 1, len(pcm))
             if pcm[i - 1] >= 30 and pcm[i] <= 5]
    check(len(drops) >= 1, "retrigger_course : chute de retrigger détectée")
    if drops:
        d = drops[0]
        check(0.018 * fs < d < 0.032 * fs,
              f"retrigger_course : retrigger à ~24 ms (mesuré {d / fs * 1000:.1f} ms)")
        check(pcm[d - 1] >= 30, "retrigger_course : course en cours avant retrigger")
        check(pcm[d] <= 5, "retrigger_course : retour à ~0 au retrigger")
    check(all(v == 255 for v in pcm[-500:]),
          "retrigger_course : maintien final à 255")

    pcm = load_pcm(os.path.join(NEW, "env_retrigger_hold.pcm"))
    drops = [i for i in range(SKIP + 1, len(pcm))
             if pcm[i - 1] >= 30 and pcm[i] <= 5]
    check(len(drops) >= 1, "retrigger_hold : chute de retrigger détectée")
    if drops:
        d = drops[0]
        check(0.040 * fs < d < 0.070 * fs,
              f"retrigger_hold : retrigger à ~50 ms (mesuré {d / fs * 1000:.1f} ms)")
        check(pcm[d - 1] == 255, "retrigger_hold : maintien à 255 avant retrigger")
        check(pcm[d] < 60, "retrigger_hold : retour à ~0 au retrigger")
    check(all(v == 255 for v in pcm[-500:]),
          "retrigger_hold : maintien final à 255")
    # plateau à 255 AVANT le retrigger (au moins 200 échantillons)
    if drops:
        d = drops[0]
        check(all(v == 255 for v in pcm[d - 200:d]),
              "retrigger_hold : plateau 255 avant retrigger (≥ 200 éch)")

    pcm = load_pcm(os.path.join(NEW, "env_cont1_vs_cont0.pcm"))
    n = len(pcm)
    # phase 1 : ~premiers 80 ms ; phase 2 : ~derniers 80 ms
    ph1 = pcm[:int(0.080 * fs)]
    ph2 = pcm[n - int(0.080 * fs):]
    w1 = wraps(ph1)
    check(w1 >= 2, f"cont1_vs_cont0 : phase 1 (forme 12) ≥ 2 wraps (mesuré {w1})")
    w2 = wraps(ph2)
    check(w2 == 0, f"cont1_vs_cont0 : phase 2 (forme 4) sans wrap (mesuré {w2})")
    check(all(v == 255 for v in pcm[-500:]),
          "cont1_vs_cont0 : maintien final à 255 (forme 4)")
    check(max(ph2) == 255, "cont1_vs_cont0 : phase 2 atteint 255")

    print(f"---\nTotal: {checks} contrôles, {len(failures)} échecs")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
