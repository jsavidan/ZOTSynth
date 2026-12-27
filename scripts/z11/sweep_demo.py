#!/usr/bin/env python3
"""Recherche paramétrique : quelle combinaison (seq, params, start, declen)
reproduit les 9 samples du demo MNS sched600_lp (0,0,1,8,16,26,41,57,74) ?"""
import subprocess

THEIRS = [0, 0, 1, 8, 16, 26, 41, 57, 74]


def oracle_decim(seq, mode, cutoff, res, vol, n_ticks, start=0, declen=300):
    args = ["/tmp/oracle_ref_sched", "--ticks", "/tmp/sweep_ticks.txt",
            "--mode", str(mode), "--cutoff", str(cutoff), "--res", str(res),
            "--vol", str(vol), "--ticks-n", str(n_ticks)]
    if seq == "steps":
        args += ["--seq", "steps"]
    subprocess.run(args, capture_output=True)
    ticks = {}
    for line in open("/tmp/sweep_ticks.txt"):
        p = line.split()
        ticks[int(p[0])] = int(p[2])
    out = []
    k = 0
    while True:
        j = (k * 875) // 24
        if j >= declen:
            break
        t = start + j
        out.append(ticks.get(t, None))
        k += 1
    return out


def main():
    best = []
    for seq, n in (("sched600", 600), ("steps", 300)):
        for cutoff in (32, 48, 64, 96, 127):
            for res in (0, 4, 15):
                for vol in (32, 64, 127):
                    for start in (0, 50, 100, 150, 200):
                        for declen in (300, 600):
                            if start + declen > n:
                                continue
                            got = oracle_decim(seq, 0, cutoff, res, vol, n, start, declen)
                            got9 = got[:9]
                            if None in got9:
                                continue
                            if got9 == THEIRS:
                                print("EXACT:", seq, "cutoff", cutoff, "res", res,
                                      "vol", vol, "start", start, "declen", declen)
                            err = sum(abs(a - b) for a, b in zip(got9, THEIRS))
                            best.append((err, seq, cutoff, res, vol, start, declen, got9))
    best.sort(key=lambda x: x[0])
    print("meilleurs candidats (erreur L1 sur les 9 samples) :")
    for b in best[:8]:
        print("  err=%d seq=%s c=%d r=%d v=%d start=%d declen=%d -> %s" % b)


main()
