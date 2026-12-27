#!/usr/bin/env python3
"""Génère les scripts de dump Z1 (scripts/dumps/*.txt) pour aydump.

Les programmes Z80 sont assemblés À LA MAIN ici (pas d'assembleur requis
en Z1 — décision assembleur reportée à Z3, arbitrage Q3). Chaque script
contient le désassemblage commenté, la séquence d'octets, et les
paramètres (durée, fA, fs).

Séquence canonique d'écriture registre AY (protocole 128K) :
    LD BC,$FFFD   ; 01 FD FF   select registre
    LD A,reg      ; 3E rr
    OUT (C),A     ; ED 79
    LD BC,$BFFD   ; 01 FD BF   donnée
    LD A,val      ; 3E vv
    OUT (C),A     ; ED 79
(58 T-states par écriture)

Dumps produits (livrable T1-T3, spec §6ter) :
  - env_shape_00..15 : les 16 formes d'enveloppe (canal A en mode
    enveloppe, tons+bruits désactivés → le PCM suit env_vol via la table
    DAC). EP=256 → pas à fA/(8·256) ≈ 866,5 Hz, course de 32 pas ≈ 37 ms,
    durée 100 ms (course + maintien bien visibles).
  - noise_np16 : bruit canal A (NP=16), vol 15.
  - tone_tpXXXX : tons fixes (TP = 8, 64, 253, 1000, 4095).
  - tone_sweep  : balayage de ton TP 2000→528 par pas de 64, 5 ms/par pas
    (programme déroulé, temporisation par boucle DEC BC).
  - silence     : baseline tout à zéro (50 ms).
"""

import os

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dumps")

FA = 1750000  # ADR-HORLOGE MNS acté 27/12/2026 (ce_psg = 112MHz/64)
FS = 48000


def w(reg, val):
    """Séquence d'écriture d'un registre AY (58 T-states)."""
    return [0x01, 0xFD, 0xFF, 0x3E, reg, 0xED, 0x79,
            0x01, 0xFD, 0xBF, 0x3E, val, 0xED, 0x79]


def w16(reg_lo, reg_hi, val):
    """Écrit une valeur 16 bits dans une paire de registres (lo puis hi)."""
    return w(reg_lo, val & 0xFF) + w(reg_hi, (val >> 8) & 0xFF)


def delay_5ms():
    """Boucle de temporisation ~5 ms (17503 T-states à 3,5 MHz) :
    LD BC,673 / DEC BC / LD A,B / OR C / JR NZ,-5  → 26·673+5 T."""
    n = 673
    return [0x01, n & 0xFF, (n >> 8) & 0xFF, 0x0B, 0x78, 0xB1, 0x20, 0xFB]


def hexstr(bytes_):
    return " ".join(f"{b:02X}" for b in bytes_)


def script(name, desc, prog, duration_ms, extra_comment=""):
    lines = []
    lines.append(f"# {name} — {desc}")
    lines.append(f"# Généré par scripts/gen_dump_scripts.py (ZOTSynth Z1).")
    lines.append(f"# Programme Z80 assemblé à la main, chargé en 0x8000, DI puis boucle.")
    if extra_comment:
        for cl in extra_comment.splitlines():
            lines.append(f"# {cl}")
    lines.append(f"name {name}")
    lines.append(f"desc {desc}")
    lines.append(f"load 0x8000")
    lines.append(f"duration_ms {duration_ms}")
    lines.append(f"fa {FA}")
    lines.append(f"fs {FS}")
    lines.append(f"hex {hexstr(prog)}")
    lines.append("")
    return "\n".join(lines)


def env_shape_prog(shape):
    """Canal A en mode enveloppe, tons+bruits tous désactivés (R7=0x3F) :
    le canal A sort en continu le niveau d'enveloppe (amp = env_vol)."""
    prog = [0xF3]                      # DI
    prog += w(7, 0x3F)                 # R7 : tous tons+bruits désactivés
    prog += w(8, 0x10)                 # R8 : canal A mode enveloppe
    prog += w(11, 0x00)                # R11 : EP low = 0
    prog += w(12, 0x01)                # R12 : EP high = 1  → EP = 256
    prog += w(13, shape)               # R13 : forme (redémarre l'enveloppe)
    prog += [0x18, 0xFE]               # JR $ (boucle infinie)
    return prog


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    scripts = {}

    # --- 16 formes d'enveloppe ---
    shape_desc = {
        0: r"CONT=0 ATT=0 : course descendante unique puis maintien à 0 (niveau final)",
        4: r"CONT=0 ATT=1 : course montante unique puis maintien à 31 (niveau final, spec §6 / Q1 prime)",
        8: r"CONT=1 HOLD=0 ALT=0 : course descendante libre (wrap)",
        9: r"CONT=1 HOLD=1 ALT=0 ATT=0 : descente puis maintien à 0",
        10: r"CONT=1 HOLD=0 ALT=1 ATT=0 : triangle descendant-montant",
        11: r"CONT=1 HOLD=1 ALT=1 ATT=0 : descente, saut à 31, maintien à 31",
        12: r"CONT=1 HOLD=0 ALT=0 ATT=1 : course montante libre (wrap)",
        13: r"CONT=1 HOLD=1 ALT=0 ATT=1 : montée puis maintien à 31",
        14: r"CONT=1 HOLD=0 ALT=1 ATT=1 : triangle montant-descendant",
        15: r"CONT=1 HOLD=1 ALT=1 ATT=1 : montée, saut à 0, maintien à 0",
    }
    for s in range(16):
        desc = shape_desc.get(s, shape_desc[0] if s < 4 else shape_desc[4])
        if s in (1, 2, 3):
            desc = "CONT=0 ATT=0 (ALT/HOLD ignorés) : identique forme 0"
        if s in (5, 6, 7):
            desc = "CONT=0 ATT=1 (ALT/HOLD ignorés) : identique forme 4"
        scripts[f"env_shape_{s:02d}"] = script(
            f"env_shape_{s:02d}",
            f"Forme d'enveloppe {s} (R13={s}) — {desc}",
            env_shape_prog(s), 100,
            extra_comment=(
                "Attendu : PCM = table DAC[env_vol] ; pas d'enveloppe à "
                "fA/(8·256) ≈ 866,5 Hz (1 pas ≈ 1,15 ms ≈ 55 échantillons à 48 kHz) ; "
                "course de 32 pas ≈ 37 ms puis maintien."))

    # --- bruit ---
    prog = [0xF3]
    prog += w(7, 0x01)      # ton A off, bruit A ACTIF
    prog += w(6, 16)        # NP = 16 → décalages à fA/(16·16) ≈ 6927 Hz
    prog += w(8, 0x0F)      # vol 15 → amp 31 → 0xFF quand bit LFSR = 1
    prog += [0x18, 0xFE]
    scripts["noise_np16"] = script(
        "noise_np16",
        "Bruit canal A, NP=16, vol 15 — LFSR 17 bits, sortie = bit 0",
        prog, 100,
        extra_comment=(
            "Attendu : PCM alterne 0 / 255 (table DAC[0] / DAC[31]) au rythme "
            "aléatoire du LFSR ; décalages à fA/(16·NP) ≈ 6927 Hz."))

    # --- tons fixes ---
    for tp, dur in [(8, 20), (64, 50), (253, 100), (1000, 200), (4095, 400)]:
        prog = [0xF3]
        prog += w(7, 0x3E)  # ton A actif, bruit A off, B/C off
        prog += w(8, 0x0F)  # vol 15
        prog += w16(0, 1, tp)
        prog += [0x18, 0xFE]
        f_t = FA / (16 * tp)
        scripts[f"tone_tp{tp:04d}"] = script(
            f"tone_tp{tp:04d}",
            f"Ton canal A fixe, TP={tp} → fT = fA/(16·TP) = {f_t:.1f} Hz, vol 15",
            prog, dur,
            extra_comment=(
                f"Attendu : signal carré entre 0 et 255 à {f_t:.1f} Hz "
                f"(période {1000/f_t:.2f} ms)."))

    # --- balayage de ton (programme déroulé) ---
    prog = [0xF3]
    prog += w(7, 0x3E)
    prog += w(8, 0x0F)
    tp = 2000
    steps = []
    for i in range(24):
        steps.append(tp)
        prog += w16(0, 1, tp)
        prog += delay_5ms()
        tp -= 64
    prog += [0x18, 0xFE]
    scripts["tone_sweep"] = script(
        "tone_sweep",
        "Balayage de ton canal A : TP 2000→528 par pas de −64, 5 ms par pas "
        "(fT ≈ 55 Hz → 210 Hz), vol 15",
        prog, 150,
        extra_comment=(
            "Attendu : fréquence instantee croissante par paliers de 5 ms ; "
            "programme déroulé (24 blocs écriture TP + temporisation 17503 T)."))

    # --- silence (baseline zéro) ---
    prog = [0xF3]
    prog += w(7, 0x3F)
    prog += [0x18, 0xFE]
    scripts["silence"] = script(
        "silence",
        "Baseline silence : tous volumes à 0 (état après reset), 50 ms",
        prog, 50,
        extra_comment="Attendu : PCM intégralement nul (vecteur zéro T1-T3).")

    for name, content in sorted(scripts.items()):
        path = os.path.join(OUT_DIR, name + ".txt")
        with open(path, "w") as f:
            f.write(content)
        print(f"écrit {path}")


if __name__ == "__main__":
    main()
