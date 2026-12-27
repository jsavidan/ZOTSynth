#!/usr/bin/env python3
"""extract_events.py — Z13 E1 : trace YM STonSynth -> flux d'événements Z80.

Format du flux (phantasie3.mus) — 3 flux indépendants (un par canal),
le mixer voyage dans le flux 0 (type 3) :

  $00 : word offset flux 0 (relatif ; make_tap.py le patche en absolu)
  $02 : word offset flux 1
  $04 : word offset flux 2
  $06 : bloc d'init : 14 paires (reg,val) — état initial, rejoué à
        chaque boucle de tune
  $22 : flux 0, puis flux 1, puis flux 2. Chaque flux :
        [delta:1] [tag:1] [payload...]
          delta = frames à attendre avant application (0 = même frame
                  que l'événement précédent du flux)
          tag   = type (canal implicite par flux) :
            0 : période absolue  — payload 2 octets (lo, hi&0x0F)
            1 : delta période signé — payload 1 octet
            2 : volume           — payload 1 octet (0..31)
            3 : mixer            — payload 1 octet (flux 0 seulement)
          fin de flux : [delta][0xFF] avec delta calé pour tomber au
          premier ISR de la boucle suivante (frame n+1)

Mise à l'échelle des périodes : ST YM = 2 MHz, cible fA = 1,75 MHz ->
facteur 7/8 arrondi au plus proche, appliqué sur les valeurs ABSOLUES
puis deltas dérivés (pas d'accumulation d'erreurs).

Vérifications :
  E1 lossless : décodage du flux -> états par frame identiques à la
                trace (périodes scalées), 2899 frames.
  boucle      : décodage au-delà de la fin -> reset à la frame n+1 puis
                reprise alignée sur le début.

Usage : python3 extract_events.py <trace> <sortie.mus> [--stats F]
"""
import sys

SCALE_NUM, SCALE_DEN = 7, 8  # 1.75 / 2.0


def scale_period(p):
    return (p * SCALE_NUM + SCALE_DEN // 2) // SCALE_DEN


def parse_trace(path):
    """frames[i] = état registres après le i-ème appel play
    (frames[0] = état post-init)."""
    frames = []
    cur = {}
    for line in open(path):
        line = line.strip()
        if line.startswith("M "):
            frames.append(dict(cur))
        elif line.startswith("W "):
            _, sel, val = line.split()
            sel, val = int(sel), int(val)
            if sel < 16:
                cur[sel] = val
    frames.append(dict(cur))
    return frames


def per(f, ch):
    return f.get(2 * ch, 0) | ((f.get(2 * ch + 1, 0) & 0xF) << 8)


def vol(f, ch):
    return f.get(8 + ch, 0) & 0x1F


def emit_event(out, delta, tag, payload=b""):
    """Émet [delta][tag][payload] en fractionnant les longs deltas en
    pseudo-événements wait (tag 0x0F, sans payload) de 254 frames — le
    compteur du player reste 8 bits."""
    while delta > 254:
        out += bytes([254, 0x0F])
        delta -= 254
    out += bytes([delta, tag]) + payload


def build_stream(frames, ch, n, with_mixer):
    """Construit un flux d'événements pour le canal ch (mixer si
    with_mixer). Retourne (octets, counts)."""
    out = bytearray()
    counts = {"abs": 0, "delta": 0, "vol": 0, "mixer": 0, "wait": 0}
    last_frame = 0
    prev_per = None
    prev_vol = None
    prev_mixer = None
    for i in range(1, len(frames)):
        f = frames[i]
        p = scale_period(per(f, ch))
        v = vol(f, ch)
        if prev_per is None or p != prev_per:
            delta = i - last_frame
            if prev_per is not None and abs(p - prev_per) <= 127:
                emit_event(out, delta, 1, bytes([(p - prev_per) & 0xFF]))
                counts["delta"] += 1
            else:
                emit_event(out, delta, 0, bytes([p & 0xFF, (p >> 8) & 0x0F]))
                counts["abs"] += 1
            prev_per = p
            last_frame = i
        if prev_vol is None or v != prev_vol:
            delta = i - last_frame
            emit_event(out, delta, 2, bytes([v]))
            counts["vol"] += 1
            prev_vol = v
            last_frame = i
        if with_mixer:
            m = f.get(7, 0)
            if prev_mixer is None or m != prev_mixer:
                delta = i - last_frame
                emit_event(out, delta, 3, bytes([m]))
                counts["mixer"] += 1
                prev_mixer = m
                last_frame = i
    # fin de flux : delta calé sur le premier ISR de la boucle (frame n+1)
    emit_event(out, n - last_frame + 1, 0xFF)
    counts["wait"] = sum(1 for k in range(0, len(out) - 1)
                         if out[k] == 254 and out[k + 1] == 0x0F)
    return bytes(out), counts


def build_mus(frames):
    n = len(frames) - 1
    init = frames[0]
    header = bytearray(6)          # offsets, patchés plus bas
    initblock = bytearray()
    for reg in range(14):
        initblock += bytes([reg, init.get(reg, 0) & 0xFF])
    streams = []
    counts = {}
    for ch in range(3):
        s, c = build_stream(frames, ch, n, with_mixer=(ch == 0))
        streams.append(s)
        counts[ch] = c
    # offsets relatifs depuis le début du fichier
    off0 = 6 + len(initblock)
    off1 = off0 + len(streams[0])
    off2 = off1 + len(streams[1])
    header[0:2] = off0.to_bytes(2, "little")
    header[2:4] = off1.to_bytes(2, "little")
    header[4:6] = off2.to_bytes(2, "little")
    mus = bytes(header) + bytes(initblock) + b"".join(streams)
    return mus, counts, (off0, off1, off2)


# --- décodeur (miroir du player Z80) ------------------------------------

class ChanDec:
    def __init__(self, mus, off):
        self.mus = mus
        self.pos = off
        self.counter = mus[off]
        self.pos += 1
        self.per = 0
        self.done = False

    def step(self, state, per_base, vol_base):
        """Un ISR pour ce canal. Met à jour state (dict reg->val).
        Retourne True si fin de flux rencontrée."""
        if self.done:
            return False
        self.counter -= 1
        if self.counter != 0:
            return False
        while True:
            tag = self.mus[self.pos]
            self.pos += 1
            if tag == 0xFF:
                self.done = True
                return True
            typ = tag & 0xF
            if typ == 0:
                lo, hi = self.mus[self.pos], self.mus[self.pos + 1]
                self.pos += 2
                self.per = lo | ((hi & 0xF) << 8)
                state[per_base] = lo
                state[per_base + 1] = hi & 0xF
            elif typ == 1:
                d = self.mus[self.pos]
                self.pos += 1
                if d >= 128:
                    d -= 256
                self.per += d
                state[per_base] = self.per & 0xFF
                state[per_base + 1] = (self.per >> 8) & 0xF
            elif typ == 2:
                state[vol_base] = self.mus[self.pos]
                self.pos += 1
            elif typ == 3:
                state[7] = self.mus[self.pos]
                self.pos += 1
            elif typ == 0xF:
                pass  # pseudo-événement wait : aucun payload
            else:
                raise ValueError(f"tag inconnu {tag:#x}")
            delta = self.mus[self.pos]
            self.pos += 1
            if delta == 0:
                continue
            self.counter = delta
            return False


def decode_mus(mus, nframes):
    """Décode comme le player Z80 (3 flux + reset global sur 0xFF).
    Retourne (frames, nb_loops). frames[0] = post-init."""
    offs = [int.from_bytes(mus[0:2], "little"),
            int.from_bytes(mus[2:4], "little"),
            int.from_bytes(mus[4:6], "little")]

    def load_init():
        st = {}
        for k in range(14):
            st[mus[6 + 2 * k]] = mus[6 + 2 * k + 1]
        return st

    def make_chans():
        return [ChanDec(mus, o) for o in offs]

    state = load_init()
    for ch in range(3):
        state[2 * ch] = state.get(2 * ch, 0)
        state[2 * ch + 1] = state.get(2 * ch + 1, 0) & 0xF
    chans = make_chans()
    for ch, c in enumerate(chans):
        c.per = state.get(2 * ch, 0) | ((state.get(2 * ch + 1, 0) & 0xF) << 8)
    frames = [dict(state)]
    loops = 0
    bases = [(0, 8), (2, 9), (4, 10)]
    for _ in range(nframes):
        end = False
        for ch in range(3):
            pb, vb = bases[ch]
            if chans[ch].step(state, pb, vb):
                end = True
        if end:
            # reset global : réinit + reprise des 3 flux
            state = load_init()
            chans = make_chans()
            for ch, c in enumerate(chans):
                c.per = state.get(2 * ch, 0) | ((state.get(2 * ch + 1, 0) & 0xF) << 8)
            loops += 1
        frames.append(dict(state))
    return frames, loops


def main():
    trace_path, out_path = sys.argv[1], sys.argv[2]
    stats_path = None
    if "--stats" in sys.argv:
        stats_path = sys.argv[sys.argv.index("--stats") + 1]

    frames = parse_trace(trace_path)
    n = len(frames) - 1
    mus, counts, offs = build_mus(frames)
    with open(out_path, "wb") as f:
        f.write(mus)

    # --- E1 : vérif lossless ---
    decoded, loops = decode_mus(mus, n)
    assert len(decoded) == n + 1, (len(decoded), n + 1)
    mism = 0
    for i in range(n + 1):
        ref, got = frames[i], decoded[i]
        for ch in range(3):
            rp = scale_period(per(ref, ch))
            gp = got.get(2 * ch, 0) | ((got.get(2 * ch + 1, 0) & 0xF) << 8)
            if rp != gp:
                mism += 1
                if mism <= 5:
                    print(f"  MISMATCH frame {i} ch{ch}: ref={rp} got={gp}")
            if vol(ref, ch) != (got.get(8 + ch, 0) & 0x1F):
                mism += 1
                if mism <= 5:
                    print(f"  MISMATCH frame {i} ch{ch} vol: ref={vol(ref, ch)} "
                          f"got={got.get(8 + ch, 0)}")
        if (ref.get(7, 0) & 0xFF) != (got.get(7, 0) & 0xFF):
            mism += 1
            if mism <= 5:
                print(f"  MISMATCH frame {i} mixer: ref={ref.get(7, 0)} "
                      f"got={got.get(7, 0)}")

    # --- vérif boucle ---
    dec2, loops2 = decode_mus(mus, n + 6)
    loop_ok = loops2 >= 1
    if loop_ok:
        if dec2[n + 1] != decoded[0]:
            loop_ok = False
            print("  BOUCLE: frame n+1 != état init")
        for k in range(1, 6):
            if dec2[n + 1 + k] != decoded[k]:
                loop_ok = False
                print(f"  BOUCLE: frame n+1+{k} != frame {k}")
                break

    lines = []
    lines.append(f"trace : {trace_path}")
    lines.append(f"frames play : {n}")
    lines.append(f"flux .mus : {len(mus)} octets (offsets flux {offs})")
    lines.append(f"événements : {counts}")
    lines.append(f"décodage : {len(decoded)} frames, {loops} boucle(s)")
    lines.append(f"E1 lossless : {'PASS' if mism == 0 else f'ECHEC ({mism} écarts)'}")
    lines.append(f"boucle : {'PASS' if loop_ok else 'ECHEC'}")
    text = "\n".join(lines) + "\n"
    print(text)
    if stats_path:
        with open(stats_path, "w") as f:
            f.write(text)
    return 0 if (mism == 0 and loop_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
