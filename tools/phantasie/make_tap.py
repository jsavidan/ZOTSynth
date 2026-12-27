#!/usr/bin/env python3
"""make_tap.py — Z13 : assemble le player, patche le .mus, construit le .tap.

Étapes :
  1. Point fixe pour MUS_ADDR : assemble src/phantasie3.asm avec une
     valeur placeholder, mesure la taille L, ré-assemble avec
     MUS_ADDR = $8000 + L jusqu'à stabilité (les instructions ont une
     taille indépendante de la valeur, convergence en 2 passes).
  2. Patche les 3 words d'offset du .mus en adresses ABSOLUES
     (MUS_ADDR + offset) — le player les lit directement.
  3. Construit resultats/z13/phantasie3.tap :
       bloc PROGRAM (header + data BASIC autostart ligne 10)
       bloc CODE     (header + data player+mus à $8000)
     Loader BASIC (ligne 10) : LOAD "" CODE:RANDOMIZE USR 32768
     Tokens : EF 22 22 AF 3A F9 C0 + "32768" + 0E 00 00 00 80 00 + 0D.
     L'encodage du nombre 32768 ($8000) est la FORME ENTIÈRE Spectrum
     (00 00 LL HH 00, octet faible d'abord) : 0E 00 00 00 80 00.
     Preuve : encodage produit par la ROM elle-même (éditeur BASIC,
     ligne `10 PRINT 32768` stockée puis relue en RAM, Z13 E4) —
     la forme initiale 00 00 80 00 00 se décodait en entier 128,
     d'où un USR sautant à $0080 dans la ROM (rapport « 0 OK, 10:2 »).

Usage : python3 tools/phantasie/make_tap.py
"""
import os
import re
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASM = os.path.join(ROOT, "src", "phantasie3.asm")
MUS = os.path.join(ROOT, "resultats", "z13", "phantasie3.mus")
Z80ASM = os.path.join(ROOT, "scripts", "z80asm.py")
OUT_DIR = os.path.join(ROOT, "resultats", "z13")
OUT_TAP = os.path.join(OUT_DIR, "phantasie3.tap")
OUT_BIN = os.path.join(OUT_DIR, "player.bin")
OUT_LST = os.path.join(OUT_DIR, "player_listing.txt")
LOAD_ADDR = 0x8000


def assemble(mus_addr, out_bin, out_lst):
    src = open(ASM).read()
    src2 = re.sub(r"MUS_ADDR equ \$[0-9A-Fa-f]+",
                  "MUS_ADDR equ $%04X" % mus_addr, src, count=1)
    assert src2 != src or ("$%04X" % mus_addr) in src
    tmp = os.path.join(OUT_DIR, "_phantasie3_tmp.asm")
    with open(tmp, "w") as f:
        f.write(src2)
    subprocess.run([sys.executable, Z80ASM, tmp, "-o", out_bin, "-l", out_lst],
                   check=True, cwd=ROOT)
    os.remove(tmp)
    return os.path.getsize(out_bin)


def checksum(data):
    x = 0
    for b in data:
        x ^= b
    return x


def tap_block(flag, data):
    body = bytes([flag]) + data
    return struct.pack("<H", len(body) + 1) + body + bytes([checksum(body)])


def header_block(type_, name, data_len, p1, p2):
    hdr = (bytes([type_]) + name.ljust(10, b" ")[:10]
           + struct.pack("<HHH", data_len, p1, p2))
    assert len(hdr) == 17
    return tap_block(0x00, hdr)


def basic_line(num, content):
    return struct.pack(">H", num) + struct.pack("<H", len(content) + 1) \
        + content + b"\x0D"


def main():
    # 1. point fixe MUS_ADDR
    addr = 0x9000
    for _ in range(5):
        size = assemble(addr, OUT_BIN, OUT_LST)
        new_addr = LOAD_ADDR + size
        if new_addr == addr:
            break
        addr = new_addr
    else:
        raise RuntimeError("point fixe MUS_ADDR non convergent")
    size = assemble(addr, OUT_BIN, OUT_LST)
    assert LOAD_ADDR + size == addr, (size, addr)
    player = open(OUT_BIN, "rb").read()
    print(f"player : {size} octets, MUS_ADDR = ${addr:04X}")

    # 2. patch du .mus : offsets -> adresses absolues
    mus = bytearray(open(MUS, "rb").read())
    offs = []
    for k in range(3):
        off = int.from_bytes(mus[2 * k:2 * k + 2], "little")
        offs.append(off)
        mus[2 * k:2 * k + 2] = (addr + off).to_bytes(2, "little")
    code = player + bytes(mus)
    print(f"code block : {len(code)} octets (player {size} + mus {len(mus)}), "
          f"flux absolus : {[hex(addr + o) for o in offs]}")
    assert LOAD_ADDR + len(code) < 0xE000, "déborde sur la pile $E000-$F000"

    # 3. loader BASIC : 10 LOAD "" CODE:RANDOMIZE USR 32768
    content = (bytes([0xEF, 0x22, 0x22, 0xAF, 0x3A, 0xF9, 0xC0])
               + b"32768" + bytes([0x0E, 0x00, 0x00, 0x00, 0x80, 0x00]))
    basic = basic_line(10, content)

    name = b"phantasie3"
    tap = (header_block(0x00, name, len(basic), 10, len(basic))
           + tap_block(0xFF, basic)
           + header_block(0x03, name, len(code), LOAD_ADDR, 0x8000)
           + tap_block(0xFF, code))
    with open(OUT_TAP, "wb") as f:
        f.write(tap)
    print(f"tap : {OUT_TAP} ({len(tap)} octets)")
    print(f"basic : {basic.hex(' ')}")


if __name__ == "__main__":
    main()
