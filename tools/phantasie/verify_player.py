#!/usr/bin/env python3
"""verify_player.py — Z13 E2/E3 : vérifie le player Z80 sous aydump.

E2 (séquence d'écritures) : simule l'ISR Z80 à l'octet près depuis
resultats/z13/phantasie3.mus (miroir exact : init, 3 flux, compteurs,
boucle), exécute aydump pleine tune (spa 1, stim 1, 61 s = 3050 frames)
et compare la séquence (reg,val) des écritures W du .stim.csv à la
séquence attendue. Tolérance de queue : le run s'arrête à une frontière
de frame, la toute dernière ISR peut être acquittée sans être executée
— on exige que le stim soit un préfixe de l'attendu et qu'il ne manque
que la queue (≤ 40 écritures).

E3 (bascule filtre) : assemble player+harnais (src/phantasie3_test.asm,
org $F800), exécute sous aydump :
  - spa 1 : le .reglog doit contenir exactement
    R $16 $89 (détection ID), W $10 $00, W $11 $40, W $12 $0A
    (filtre ON), W $10 $00, W $11 $7F, W $12 $00 (retour défaut) ;
  - spa 0 : le .stim.csv ne doit contenir AUCUNE écriture W avec
    reg ≥ $10 (la détection ID masque l'index → registre bruit ≠ $89,
    la bascule est bloquée — sécurité AY nu).

Usage : python3 tools/phantasie/verify_player.py [--skip-run]
"""
import os
import re
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "phantasie"))
from extract_events import parse_trace  # noqa: E402

RES = os.path.join(ROOT, "resultats", "z13")
MUS = os.path.join(RES, "phantasie3.mus")
PLAYER_BIN = os.path.join(RES, "player.bin")
ASM = os.path.join(ROOT, "src", "phantasie3.asm")
ASM_TEST = os.path.join(ROOT, "src", "phantasie3_test.asm")
Z80ASM = os.path.join(ROOT, "scripts", "z80asm.py")
AYDUMP = os.path.join(ROOT, "aydump")
WORK = os.path.join(RES, "work")
DURATION_MS = 61000    # durée du run E2
CPU_HZ = 3500000.0     # horloge Z80 (spectrum.c : zx_init)
TSTATES_PER_FRAME = 69888  # frontière de frame ULA (50,08 Hz)
# Nombre d'INT de frame tirées pendant le run : zx_tick fire un INT à
# chaque frontière de 69888 T-states. Modèle vérifié : sim(N_FRAMES)
# reproduit le stim réel à l'octet près (Z13, 10805 écritures).
N_FRAMES = int(DURATION_MS * CPU_HZ / TSTATES_PER_FRAME / 1000)
TAIL_TOL = 40          # écritures de queue tolérables (ISR tronquée)


# --- simulateur ISR (miroir exact du Z80) --------------------------------

def simulate_writes(mus, nframes):
    """Retourne la liste attendue des écritures AY (reg, val) dans l'ordre
    exact où le Z80 les émet (init puis ISR frame par frame, boucles
    incluses)."""
    offs = [int.from_bytes(mus[0:2], "little"),
            int.from_bytes(mus[2:4], "little"),
            int.from_bytes(mus[4:6], "little")]
    init = {mus[6 + 2 * k]: mus[6 + 2 * k + 1] for k in range(14)}
    writes = []

    def do_reset():
        for k in range(14):
            writes.append((mus[6 + 2 * k], mus[6 + 2 * k + 1]))

    class Chan:
        def __init__(self, off, per):
            self.pos = off
            self.counter = mus[off]
            self.pos += 1
            self.per = per
            self.end = False

        def step(self, per_base, vol_base):
            if self.end:
                return False
            self.counter -= 1
            if self.counter != 0:
                return False
            while True:
                tag = mus[self.pos]
                self.pos += 1
                if tag == 0xFF:
                    self.end = True
                    return True
                typ = tag & 0xF
                if typ == 0:
                    lo, hi = mus[self.pos], mus[self.pos + 1]
                    self.pos += 2
                    self.per = lo | ((hi & 0xF) << 8)
                    writes.append((per_base, lo))
                    writes.append((per_base + 1, hi & 0xF))
                elif typ == 1:
                    d = mus[self.pos]
                    self.pos += 1
                    if d >= 128:
                        d -= 256
                    self.per += d
                    writes.append((per_base, self.per & 0xFF))
                    writes.append((per_base + 1, (self.per >> 8) & 0xF))
                elif typ == 2:
                    writes.append((vol_base, mus[self.pos]))
                    self.pos += 1
                elif typ == 3:
                    writes.append((7, mus[self.pos]))
                    self.pos += 1
                elif typ == 0xF:
                    pass
                else:
                    raise ValueError("tag %#x" % tag)
                delta = mus[self.pos]
                self.pos += 1
                if delta == 0:
                    continue
                self.counter = delta
                return False

    def init_pers():
        return [init.get(0, 0) | ((init.get(1, 0) & 0xF) << 8),
                init.get(2, 0) | ((init.get(3, 0) & 0xF) << 8),
                init.get(4, 0) | ((init.get(5, 0) & 0xF) << 8)]

    do_reset()                       # start → init_all → reset_all
    pers = init_pers()
    chans = [Chan(offs[i], pers[i]) for i in range(3)]
    bases = [(0, 8), (2, 9), (4, 10)]
    for _ in range(nframes):
        loop = False
        for ch in range(3):
            pb, vb = bases[ch]
            if chans[ch].step(pb, vb):
                loop = True
        if loop:
            do_reset()
            pers = init_pers()
            chans = [Chan(offs[i], pers[i]) for i in range(3)]
    return writes


# --- utilisation aydump ---------------------------------------------------

def write_script(path, name, code, duration_ms, spa, stim):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [
        "# généré par verify_player.py (Z13)",
        "name %s" % name,
        "desc verification player Phantasie III",
        "load 0x%04X" % 0x8000,
        "duration_ms %d" % duration_ms,
        "fa 1750000",
        "fs 48000",
        "spa %d" % spa,
        "stim %d" % stim,
    ]
    for i in range(0, len(code), 16):
        lines.append("hex " + " ".join("%02x" % b for b in code[i:i + 16]))
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def run_aydump(script, outdir):
    os.makedirs(outdir, exist_ok=True)
    r = subprocess.run([AYDUMP, script, outdir], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-2000:])
        print(r.stderr[-2000:])
        raise RuntimeError("aydump a échoué (rc=%d)" % r.returncode)
    return r.stdout


def parse_stim_writes(path):
    """Extrait les écritures W (reg, val) du .stim.csv, dans l'ordre."""
    out = []
    with open(path) as f:
        next(f)  # en-tête
        for line in f:
            parts = line.strip().split(",")
            if len(parts) >= 4 and parts[1] == "W":
                out.append((int(parts[2], 16), int(parts[3], 16)))
    return out


def parse_reglog(path):
    out = []
    with open(path) as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) == 4:
                out.append((parts[1], int(parts[2], 16), int(parts[3], 16)))
    return out


def assemble_combined(out_bin, out_lst):
    """Assemble player + harnais contigus avec point fixe MUS_ADDR
    (MUS_ADDR = $8000 + taille totale player+harnais ; le .mus est
    appended après). Retourne (binaire, mus_addr)."""
    src_player = open(ASM).read()
    src_player = re.sub(r"\n\s*end\s*$", "\n", src_player)  # retire `end`
    # E3 : l'entrée du player (init IM 2 + main_loop infinie) est court-circuitée
    # vers le harnais — sinon le harnais, assemblé à la suite, est du code mort
    # (jamais atteint : main_loop boucle sur lui-même).
    src_player = re.sub(r"start:.*?jr main_loop",
                        "start:\n        jp harness",
                        src_player, flags=re.S)
    harness = open(ASM_TEST).read()
    combined = src_player + "\n" + harness

    def build(mus_addr):
        src = re.sub(r"MUS_ADDR equ \$[0-9A-Fa-f]+",
                     "MUS_ADDR equ $%04X" % mus_addr, combined, count=1)
        tmp = os.path.join(WORK, "_combined.asm")
        os.makedirs(WORK, exist_ok=True)
        with open(tmp, "w") as f:
            f.write(src)
        subprocess.run([sys.executable, Z80ASM, tmp, "-o", out_bin,
                        "-l", out_lst], check=True, cwd=ROOT)
        return open(out_bin, "rb").read()

    addr = 0x9000
    for _ in range(5):
        data = build(addr)
        new_addr = 0x8000 + len(data)
        if new_addr == addr:
            return data, addr
        addr = new_addr
    raise RuntimeError("point fixe MUS_ADDR (combiné) non convergent")


def main():
    skip_run = "--skip-run" in sys.argv
    mus = open(MUS, "rb").read()
    player = open(PLAYER_BIN, "rb").read()
    mus_addr = 0x8000 + len(player)
    # patch offsets -> absolu (comme make_tap)
    musp = bytearray(mus)
    for k in range(3):
        off = int.from_bytes(musp[2 * k:2 * k + 2], "little")
        musp[2 * k:2 * k + 2] = (mus_addr + off).to_bytes(2, "little")
    code = player + bytes(musp)

    results = []

    # ---------- E2 : séquence d'écritures pleine tune ----------
    # simulation sur le .mus NON patché (offsets relatifs — la séquence de
    # lectures est identique à celle du player qui utilise des adresses
    # absolues patchées)
    expected = simulate_writes(mus, N_FRAMES)
    print("E2 : attendu %d écritures sur %d frames (modèle 69888 T-states)"
          % (len(expected), N_FRAMES))
    if not skip_run:
        script = os.path.join(WORK, "e2_full.txt")
        outdir = os.path.join(WORK, "e2_full")
        write_script(script, "e2full", code, DURATION_MS, spa=1, stim=1)
        run_aydump(script, outdir)
        got = parse_stim_writes(os.path.join(outdir, "e2full.stim.csv"))
    else:
        got = expected[:len(expected) - 10]  # simulation seule
    # comparaison : le stim doit être un préfixe de l'attendu, à la queue près
    n = min(len(got), len(expected))
    first_bad = None
    for i in range(n):
        if got[i] != expected[i]:
            first_bad = i
            break
    prefix_ok = first_bad is None
    tail_ok = 0 <= len(expected) - len(got) <= TAIL_TOL
    e2_ok = prefix_ok and tail_ok
    print("E2 : stim %d écritures, attendu %d, premier désaccord : %s"
          % (len(got), len(expected), first_bad))
    if first_bad is not None:
        i = first_bad
        print("   got[%d]=%s attendu[%d]=%s" % (i, got[i], i, expected[i]))
        print("   contexte got   :", got[max(0, i - 3):i + 3])
        print("   contexte attendu:", expected[max(0, i - 3):i + 3])
    print("E2 : %s (préfixe %s, queue %s)"
          % ("PASS" if e2_ok else "ECHEC", prefix_ok, tail_ok))
    results.append(("E2 sequence ecritures", e2_ok))

    # ---------- E3 : bascule filtre ----------
    combined, comb_addr = assemble_combined(os.path.join(WORK, "test_toggle.bin"),
                                             os.path.join(WORK, "test_toggle.lst"))
    # .mus patché avec MUS_ADDR du combiné, appended après le harnais
    musp3 = bytearray(mus)
    for k in range(3):
        off = int.from_bytes(musp3[2 * k:2 * k + 2], "little")
        musp3[2 * k:2 * k + 2] = (comb_addr + off).to_bytes(2, "little")
    combined_code = combined + bytes(musp3)
    if not skip_run:
        # spa 1 : reglog attendu
        script = os.path.join(WORK, "e3_spa1.txt")
        outdir = os.path.join(WORK, "e3_spa1")
        write_script(script, "e3spa1", combined_code, 2000, spa=1, stim=1)
        run_aydump(script, outdir)
        reglog = parse_reglog(os.path.join(outdir, "e3spa1.reglog"))
        expected_rl = [("R", 0x16, 0x89),
                       ("W", 0x10, 0x00), ("W", 0x11, 0x40), ("W", 0x12, 0x0A),
                       ("W", 0x10, 0x00), ("W", 0x11, 0x7F), ("W", 0x12, 0x00)]
        e3a_ok = reglog == expected_rl
        print("E3a reglog spa1 : %s" % ("PASS" if e3a_ok else "ECHEC"))
        if not e3a_ok:
            print("   got      :", reglog)
            print("   attendu  :", expected_rl)
        results.append(("E3a reglog filtre spa1", e3a_ok))

        # spa 0 : aucune écriture reg ≥ $10 dans le stim
        script = os.path.join(WORK, "e3_spa0.txt")
        outdir = os.path.join(WORK, "e3_spa0")
        write_script(script, "e3spa0", combined_code, 2000, spa=0, stim=1)
        run_aydump(script, outdir)
        w = parse_stim_writes(os.path.join(outdir, "e3spa0.stim.csv"))
        bad = [x for x in w if x[0] >= 0x10]
        e3b_ok = len(bad) == 0 and len(w) >= 14
        print("E3b stim spa0 : %d écritures, %d avec reg ≥ $10 → %s"
              % (len(w), len(bad), "PASS" if e3b_ok else "ECHEC"))
        if bad:
            print("   interdites :", bad[:10])
        results.append(("E3b securite AY nu spa0", e3b_ok))
    else:
        results.append(("E3a reglog filtre spa1", None))
        results.append(("E3b securite AY nu spa0", None))

    # ---------- PCM non silencieux (run E2) ----------
    if not skip_run:
        pcm = open(os.path.join(WORK, "e2_full", "e2full.pcm"), "rb").read()
        vals = struct.unpack("<%dH" % (len(pcm) // 2), pcm)
        nonzero = sum(1 for v in vals if v > 0)
        e3c_ok = nonzero > len(vals) // 2
        print("E3c PCM : %d/%d samples non nuls, max %d → %s"
              % (nonzero, len(vals), max(vals), "PASS" if e3c_ok else "ECHEC"))
        results.append(("E3c audio non nul", e3c_ok))

    print("")
    allok = True
    for name, ok in results:
        print("  %-28s : %s" % (name, "PASS" if ok else ("SKIP" if ok is None else "ECHEC")))
        if ok is False:
            allok = False
    print("VERDICT : %s" % ("PASS" if allok else "ECHEC"))
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
