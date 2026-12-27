#!/usr/bin/env python3
"""test_z80asm.py — auto-test de l'assembleur custom contre des encodages
Z80 de référence (verrouille les bugs d'encodage, ex. le PUSH=0xC5 vs 0xC0
trouvé en Z3). Chaque cas : source → octets attendus."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z80asm

CASES = [
    # (source, hex attendu)
    ("nop", "00"),
    ("di", "F3"),
    ("ei", "FB"),
    ("halt", "76"),
    # Z5 — ISR frame IM 2 (core z80.c : ED 46/56/5E, ED 47/4F/57/5F, ED 4D/45)
    ("im 0", "ED 46"),
    ("im 1", "ED 56"),
    ("im 2", "ED 5E"),
    ("ld i,a", "ED 47"),
    ("ld r,a", "ED 4F"),
    ("ld a,i", "ED 57"),
    ("ld a,r", "ED 5F"),
    ("reti", "ED 4D"),
    ("retn", "ED 45"),
    ("ld (0xF0FF),hl", "22 FF F0"),
    ("ld hl,(0xF0FF)", "2A FF F0"),
    # Z5 — références avant (JR forward) : contrôle de portée en passe 2
    # org 0x8000 implicite : jr en 0x8000, cible en 0x8003 → offset +1
    ("jr z,cible\nnop\ncible: nop", "28 01 00 00"),
    ("jr cible\nnop\ncible: nop", "18 01 00 00"),
    ("ld bc,0x1234", "01 34 12"),
    ("ld de,$ABCD", "11 CD AB"),
    ("ld hl,0x8000", "21 00 80"),
    ("ld sp,0xF000", "31 00 F0"),
    ("ld a,0x42", "3E 42"),
    ("ld b,0x00", "06 00"),
    ("ld e,0x7F", "1E 7F"),
    ("ld (hl),0x55", "36 55"),
    ("ld a,b", "78"),
    ("ld e,a", "5F"),
    ("ld a,e", "7B"),
    ("ld (hl),a", "77"),
    ("ld a,(hl)", "7E"),
    ("ld a,(bc)", "0A"),
    ("ld a,(de)", "1A"),
    ("ld (bc),a", "02"),
    ("ld (de),a", "12"),
    ("ld a,(0x1234)", "3A 34 12"),
    ("ld (0x1234),a", "32 34 12"),
    ("inc bc", "03"),
    ("inc de", "13"),
    ("inc hl", "23"),
    ("inc sp", "33"),
    ("dec bc", "0B"),
    ("dec hl", "2B"),
    ("inc a", "3C"),
    ("inc (hl)", "34"),
    ("dec a", "3D"),
    ("dec (hl)", "35"),
    ("add a,b", "80"),
    ("add a,0x10", "C6 10"),
    ("sub c", "91"),
    ("sub 0x01", "D6 01"),
    ("and 0x02", "E6 02"),
    ("and b", "A0"),
    ("or 0x80", "F6 80"),
    ("or c", "B1"),
    ("xor a", "AF"),
    ("xor 0xFF", "EE FF"),
    ("cp 0x89", "FE 89"),
    ("cp h", "BC"),
    ("jr 0x8010", "18 0E"),          # org 0x8000 : 0x8010-(0x8000+2)=0x0E
    ("jr nz,0x8010", "20 0E"),
    ("jr z,0x8010", "28 0E"),
    ("jr nc,0x8010", "30 0E"),
    ("jr c,0x8010", "38 0E"),
    ("jr $", "18 FE"),
    ("djnz 0x8010", "10 0E"),
    ("jp 0x1234", "C3 34 12"),
    ("jp nz,0x1234", "C2 34 12"),
    ("jp z,0x1234", "CA 34 12"),
    ("jp nc,0x1234", "D2 34 12"),
    ("jp c,0x1234", "DA 34 12"),
    ("jp po,0x1234", "E2 34 12"),
    ("jp pe,0x1234", "EA 34 12"),
    ("jp p,0x1234", "F2 34 12"),
    ("jp m,0x1234", "FA 34 12"),
    ("call 0x1234", "CD 34 12"),
    ("call z,0x1234", "CC 34 12"),
    ("call m,0x1234", "FC 34 12"),
    ("ret", "C9"),
    ("ret nz", "C0"),
    ("ret z", "C8"),
    ("ret nc", "D0"),
    ("ret c", "D8"),
    ("ret po", "E0"),
    ("ret pe", "E8"),
    ("ret p", "F0"),
    ("ret m", "F8"),
    ("push bc", "C5"),
    ("push de", "D5"),
    ("push hl", "E5"),
    ("push af", "F5"),
    ("pop bc", "C1"),
    ("pop de", "D1"),
    ("pop hl", "E1"),
    ("pop af", "F1"),
    ("out (c),a", "ED 79"),
    ("in a,(c)", "ED 78"),
    ("out (0xFE),a", "D3 FE"),
    ("in a,(0xFE)", "DB FE"),
    ("bit 0,a", "CB 47"),
    ("bit 7,h", "CB 7C"),
    ("bit 1,(hl)", "CB 4E"),
    ("res 3,b", "CB 98"),
    ("set 7,a", "CB FF"),
    ("srl a", "CB 3F"),
    ("srl (hl)", "CB 3E"),
    # labels et expressions
    ("org 0x8000\nstart: ld a,1\njr start", "3E 01 18 FC"),
    ("org 0x8000\nld hl,end\njr end\nend: nop", "21 05 80 18 00 00"),
    ("ld a,$FF", "3E FF"),
    ("ld a,%1010", "3E 0A"),
    ("ld a,'A'", "3E 41"),
    ("ld a,1+2*3", "3E 07"),
    ("db 1,2,$FF,\"AB\"", "01 02 FF 41 42"),
    ("value equ 0x42\nld a,value", "3E 42"),
]


def main():
    failures = 0
    for src, expected in CASES:
        full = src if src.startswith("org") else "org 0x8000\n" + src
        try:
            code, _, _ = z80asm.assemble(full)
        except z80asm.AsmError as ex:
            print(f"FAIL: {src!r} → erreur {ex}")
            failures += 1
            continue
        got = code.hex(" ").upper()
        if got != expected.upper():
            print(f"FAIL: {src!r} → {got} (attendu {expected})")
            failures += 1
    total = len(CASES)
    print(f"Total: {total} cas, {total - failures} passed, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
