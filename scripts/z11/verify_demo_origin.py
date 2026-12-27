#!/usr/bin/env python3
"""Vérification : le demo sched600_lp.pcm est-il la décimation du dump steps
(sim/s2/y_q30_dump.txt) avec la règle MNS j=(k*875)//24, y>>20 ?"""
import json
import struct

MNS = "/Volumes/Fichiers 2/MNS"
dump = []
for line in open(MNS + "/sim/s2/y_q30_dump.txt"):
    line = line.strip()
    if line:
        dump.append(int(line))
print("dump lines:", len(dump))

dec = []
k = 0
while True:
    j = (k * 875) // 24
    if j >= len(dump):
        break
    dec.append(dump[j] >> 20)
    k += 1
print("decimation du dump (%d samples):" % len(dec), dec)

demo = open(MNS + "/resultats/s2/export/sched600_lp.pcm", "rb").read()
vals = list(struct.unpack("<%dh" % (len(demo) // 2), demo))
print("demo sched600_lp.pcm (%d samples):" % len(vals), vals)
print("IDENTIQUES" if dec == vals else "DIFFERENTS")

side = json.load(open(MNS + "/resultats/s2/export/sched600_lp.json"))
print("sidecar seq:", side.get("seq"), "| samples:", side.get("samples"))
