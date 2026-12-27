#!/usr/bin/env python3
"""Construit un wrapper PRG pour STonSynth loadprg qui exécute le player
SNDH Phantasie III : init une fois, puis l'entrée 'play' (offset 8) 2898
fois (FRMS), avec un marqueur de frame écrit dans $FF8900 (fenêtre MMIO
AT2150, tracée 'M' par STONSYNTH_YM_TRACE) avant chaque appel.

Format attendu par boss_cmd_loadprg (machine/boss.c) :
  bytes 0-1   : 60 1A (magic)
  bytes 2-5   : text_len (BE long)
  bytes 6-9   : data_len (BE long) = 0
  bytes 10-27 : padding
  byte 28+    : segment TEXT chargé à 0x10000, PC = 0x10000

Usage : python3 tools/phantasie/build_wrap.py [sndh] [sortie]
Défauts : ~/Downloads/Unknown Composer - Phantasie III ....sndh
          resultats/z13/work/phantasie3_wrap.tos
"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SNDH = os.path.join(os.path.expanduser("~/Downloads"),
                    "Unknown Composer - Phantasie III The Wrath of Nikademus.sndh")
OUT = os.path.join(ROOT, "resultats", "z13", "work", "phantasie3_wrap.tos")
FRMS = 2898  # tag FRMS du fichier = 0x0B52

sndh_path = sys.argv[1] if len(sys.argv) > 1 else SNDH
out_path = sys.argv[2] if len(sys.argv) > 2 else OUT

sndh = open(sndh_path, "rb").read()

# --- stub 68000 assemblé à la main, chargé à 0x10000 ---
# 0x10000: 4EB9 <addr>      jsr sndh+0      (init)
# 0x10006: 7E00             moveq #0,d7
# 0x10008: 13C7 FFFF8900   move.b d7,$FFFF8900   (marqueur M, frame_loop)
# 0x1000E: 4EB9 <addr+8>   jsr sndh+8      (play)
# 0x10014: 5247             addq.w #1,d7
# 0x10016: 0CC7 0B52        cmp.w #FRMS,d7
# 0x1001A: 66EC             bne.s frame_loop (0x10008)
# 0x1001C: 60FE             bra.s . (fin)
# 0x1001E: <sndh>
STUB_LEN = 0x1E
sndh_addr = 0x10000 + STUB_LEN

stub = b""
stub += b"\x4E\xB9" + struct.pack(">I", sndh_addr)        # jsr init
stub += b"\x7E\x00"                                        # moveq #0,d7
stub += b"\x13\xC7\xFF\xFF\x89\x00"                        # move.b d7,$FFFF8900
stub += b"\x4E\xB9" + struct.pack(">I", sndh_addr + 8)     # jsr play
stub += b"\x52\x47"                                        # addq.w #1,d7
stub += b"\x0C\x47" + struct.pack(">H", FRMS)              # cmp.w #FRMS,d7
stub += b"\x66\xEC"                                        # bne.s frame_loop
stub += b"\x60\xFE"                                        # bra.s .
assert len(stub) == STUB_LEN, hex(len(stub))

text = stub + sndh
header = b"\x60\x1A" + struct.pack(">I", len(text)) + struct.pack(">I", 0) + b"\x00" * 18
assert len(header) == 28

os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "wb") as f:
    f.write(header + text)
print(f"écrit {out_path} : header 28 + text {len(text)} (stub {STUB_LEN} + sndh {len(sndh)})")
print(f"sndh chargé à 0x{sndh_addr:06x}, init=0x{sndh_addr:06x}, play=0x{sndh_addr+8:06x}")
