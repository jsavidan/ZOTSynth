#!/usr/bin/env python3
"""Preuve de concordance par tick : datapath MNS (dump y_q30, run steps
300 ticks, LP/CUTOFF=64/RES=4/VOL=64) vs oracle ZOTSynth (mêmes params).
Écrit resultats/z11/concordance_steps_datapath_vs_oracle.txt."""
import subprocess

MNS_DUMP = "/Volumes/Fichiers 2/MNS/sim/s2/y_q30_dump.txt"
OUT = "resultats/z11/concordance_steps_datapath_vs_oracle.txt"

subprocess.run(["/tmp/oracle_ref_sched", "--seq", "steps", "--ticks-n", "300",
                "--ticks", "/tmp/z11_steps_ticks.txt", "--mode", "0",
                "--cutoff", "64", "--res", "4", "--vol", "64"],
               capture_output=True, check=True)

oracle = {}
for line in open("/tmp/z11_steps_ticks.txt"):
    p = line.split()
    oracle[int(p[0])] = int(p[2])  # y_int = floor(filt_y * 1024)

mns = [int(l) for l in open(MNS_DUMP) if l.strip()]

lines = []
lines.append("# Concordance par tick : datapath MNS spa8913_dsp.v (iverilog) vs oracle ZOTSynth")
lines.append("# Séquence steps (300 ticks), mode LP, CUTOFF=64, RES=4, VOL=64")
lines.append("# MNS : y_q30_dump.txt >>> 20 ; oracle : y_int = floor(filt_y * 1024)")
lines.append("# colonnes : tick  mns_y_int  oracle_y_int  ecart")
maxerr = 0
nerr = 0
for t in range(len(mns)):
    m = mns[t] >> 20
    o = oracle.get(t)
    e = None if o is None else abs(m - o)
    if e is None or e > 0:
        nerr += 1
    if e is not None:
        maxerr = max(maxerr, e)
    lines.append("%d %d %s %s" % (t, m, o, e))
lines.append("# ticks comparés : %d" % len(mns))
lines.append("# max |ecart| = %d LSB ; ticks avec ecart != 0 : %d" % (maxerr, nerr))
lines.append("# VERDICT : %s" % ("CONCORDANCE EXACTE (0 LSB à chaque tick)"
                                 if maxerr == 0 and nerr == 0 else "ECART — investigation requise"))
open(OUT, "w").write("\n".join(lines) + "\n")
print("\n".join(lines[-3:]))
