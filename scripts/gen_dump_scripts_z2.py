#!/usr/bin/env python3
"""Génère les scripts de dump Z2 (scripts/dumps-z2/*.txt) pour aydump.

Vecteurs SPA-8913 (spec §5/§6ter, tests T4/T5/T7 + point de contrôle §5) :
  - spa_detect          : T4 — lectures ID/REV/STATUS/réservé/hors-carte/
                          registres W + écritures réservé/hors-carte/bornes.
                          Preuve par le .reglog (valeurs lues).
  - spa_default_tone    : point de contrôle §5 — ton TP=253 sans aucune
                          écriture SPA (défauts CUTOFF=127/RES=0/VOL=64/LP).
  - spa_default_env     : point de contrôle §5 — forme 4 (maintien à 31)
                          avec défauts SPA.
  - spa_cutoff_sweep_lp/bp/hp : T5 — balayage CUTOFF 0..127 (16 pas,
                          ~62 ms/pas) sur un ton à ~440 Hz (TP=249),
                          modes LP/BP/HP.
  - spa_res_sweep_bp    : T5 — balayage RESONANCE 0..15, CUTOFF=96
                          (fc≈2986 Hz), ton TP=37 (fT≈2956 Hz ≈ fc), mode BP.
  - spa_clip            : T7 — 3 canaux même ton (TP=37), RES=15, VOL=127,
                          LP, CUTOFF=96 + lectures STATUS périodiques
                          (CLIP sticky + auto-effacement, preuve par reglog).

Protocole Z80 (décodage du core MiST, autorité analogique) :
  écriture : LD BC,$FFFD / LD A,reg / OUT (C),A  puis
             LD BC,$BFFD / LD A,val / OUT (C),A   (58 T-states)
  lecture  : LD BC,$FFFD / LD A,reg / OUT (C),A  puis
             LD BC,$FFFD / IN A,(C)               (51 T-states)
  → la lecture des données AY se fait par $FFFD ; $BFFD en lecture
    renvoie 0xFF (cpu_din = addr[14] ? sound_data : 8'hFF).

Programmes assemblés à la main, chargés en 0x8000, DI puis JR $.
Temporisation : LD BC,n / DEC BC / LD A,B / OR C / JR NZ,-5
(26 T/itération + 10 T d'init, dernière itération −5 T).
"""

import os

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dumps-z2")

FA = 1750000  # ADR-HORLOGE MNS acté 27/12/2026
FS = 48000

# Pas de balayage CUTOFF : 16 valeurs couvrant 0..127 inclus
CUTOFFS = [round(i * 127 / 15) for i in range(16)]


def w(reg, val):
    """Écriture registre (58 T-states)."""
    return [0x01, 0xFD, 0xFF, 0x3E, reg, 0xED, 0x79,
            0x01, 0xFD, 0xBF, 0x3E, val, 0xED, 0x79]


def w16(reg_lo, reg_hi, val):
    return w(reg_lo, val & 0xFF) + w(reg_hi, (val >> 8) & 0xFF)


def r(reg):
    """Lecture registre : select via $FFFD puis IN A,(C) sur $FFFD (51 T)."""
    return [0x01, 0xFD, 0xFF, 0x3E, reg, 0xED, 0x79,
            0x01, 0xFD, 0xFF, 0xED, 0x78]


def delay_ms(ms):
    """Boucle de temporisation ~ms millisecondes à 3,5 MHz (26 T/it)."""
    n = round(ms * 3500 / 26)
    assert 0 < n <= 65535
    return delay_iters(n)


def delay_iters(n, nops=0):
    """Boucle DEC BC de n itérations (26n+5 T) + nops NOP (4 T chacun)."""
    assert 0 < n <= 65535
    return ([0x01, n & 0xFF, (n >> 8) & 0xFF, 0x0B, 0x78, 0xB1, 0x20, 0xFB]
            + [0x00] * nops)


def hexstr(bytes_):
    return " ".join(f"{b:02X}" for b in bytes_)


def script(name, desc, prog, duration_ms, extra_comment=""):
    lines = []
    lines.append(f"# {name} — {desc}")
    lines.append(f"# Généré par scripts/gen_dump_scripts_z2.py (ZOTSynth Z2).")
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
    lines.append(f"spa 1")
    lines.append(f"hex {hexstr(prog)}")
    lines.append("")
    return "\n".join(lines)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    scripts = {}

    # --- T4 : détection / carte des registres étendus ---
    prog = [0xF3]  # DI
    # lectures : ID, REV, STATUS, réservé $14, hors carte $1A/$FF,
    # registres W stricts $10-$13, UART idle $18/$19
    for reg in (0x16, 0x17, 0x15, 0x14, 0x1A, 0xFF,
                0x10, 0x11, 0x12, 0x13, 0x18, 0x19):
        prog += r(reg)
    # écritures : réservé/hors carte ignorés, bornes, masques
    prog += w(0x14, 0xFF)   # réservé : ignoré
    prog += w(0x1A, 0xFF)   # hors carte : ignoré
    prog += w(0xFF, 0xFF)   # hors carte : ignoré
    prog += w(0x11, 200)    # CUTOFF >127 : ignoré
    prog += w(0x12, 0xFF)   # RESONANCE : bits 7:4 masqués → 0x0F
    prog += w(0x13, 200)    # VOLUME >127 : ignoré
    prog += w(0x10, 0x02)   # CONFIG : MODE=1 (BP) accepté
    prog += w(0x18, 0x90)   # MDATA : accepté, droppé (UART idle Z2)
    # relectures de contrôle
    prog += r(0x16)
    prog += r(0x15)
    prog += [0x18, 0xFE]
    scripts["spa_detect"] = script(
        "spa_detect",
        "T4 — détection SPA-8913 : lectures ID/REV/STATUS/réservé/hors-carte/"
        "W + écritures ignorées/maskées (preuve par reglog)",
        prog, 50,
        extra_comment=(
            "Attendu (reglog) : lectures $16=$89, $17=$01, $15=$00, $14/$1A/$FF=0,\n"
            "$10-$13=0 (W strict), $18=0, $19=$00 ; écritures $14/$1A/$FF tracées\n"
            "mais sans effet ; relecture $16=$89, $15=$00."))

    # --- Point de contrôle §5 : défauts SPA (CUTOFF=127/RES=0/VOL=64/LP) ---
    prog = [0xF3]
    prog += w(7, 0x3E)      # ton A actif, bruits off, B/C off
    prog += w(8, 0x0F)      # vol 15
    prog += w16(0, 1, 253)  # TP=253 → fT = 1750000/(16·253) ≈ 432,1 Hz
    prog += [0x18, 0xFE]
    scripts["spa_default_tone"] = script(
        "spa_default_tone",
        "Point de contrôle §5 — ton TP=253 (~432 Hz) SANS écriture SPA "
        "(défauts CUTOFF=127/RES=0/VOL=64/LP)",
        prog, 100,
        extra_comment=(
            "Attendu : fc(127)=12000 Hz, Q=0,5, gain VOLUME=64/64=1 → filtre\n"
            "quasi transparent à 432 Hz : moyenne du filtré ≈ moyenne du brut,\n"
            "fronts adoucis (moins de sauts > mi-échelle), pas d'écrêtage."))

    prog = [0xF3]
    prog += w(7, 0x3F)      # tons+bruits tous désactivés (mode continu)
    prog += w(8, 0x10)      # canal A mode enveloppe
    prog += w(11, 0x00)
    prog += w(12, 0x01)     # EP=256
    prog += w(13, 4)        # forme 4 : montée unique puis maintien à 31
    prog += [0x18, 0xFE]
    scripts["spa_default_env"] = script(
        "spa_default_env",
        "Point de contrôle §5 — forme d'enveloppe 4 (maintien à 31) avec "
        "défauts SPA (CUTOFF=127/RES=0/VOL=64/LP)",
        prog, 100,
        extra_comment=(
            "Attendu : brut tenu à 255 (DAC[31]) en fin de course ; filtré\n"
            "converge vers 255 (gain DC = 1 × VOLUME 64/64), lissage des\n"
            "transitions de la course."))

    # --- T5 : balayages CUTOFF (ton ~440 Hz, TP=249) ---
    f_t = FA / (16 * 249)
    for mode, mname in ((0x00, "lp"), (0x02, "bp"), (0x04, "hp")):
        prog = [0xF3]
        prog += w(7, 0x3E)
        prog += w(8, 0x0F)
        prog += w16(0, 1, 249)       # TP=249 → fT ≈ 439,6 Hz
        prog += w(0x10, mode)        # CONFIG MODE (RES=0, VOL=64 : défauts)
        for c in CUTOFFS:
            prog += w(0x11, c)       # CUTOFF
            prog += delay_ms(62)
        prog += [0x18, 0xFE]
        scripts[f"spa_cutoff_sweep_{mname}"] = script(
            f"spa_cutoff_sweep_{mname}",
            f"T5 — balayage CUTOFF {CUTOFFS[0]}..{CUTOFFS[-1]} (16 pas, "
            f"~62 ms/pas), ton TP=249 (~{f_t:.0f} Hz), mode {mname.upper()}, "
            f"RES=0 VOL=64",
            prog, 1050,
            extra_comment=(
                "Attendu (RMS par fenêtre délimitée par le reglog) :\n"
                "  LP : RMS croissant avec CUTOFF (fc 40 Hz → 12 kHz) ;\n"
                "  HP : RMS décroissant ;\n"
                "  BP : RMS maximal quand fc ≈ fT (CUTOFF ≈ 53).\n"
                "fc(c) = 40·300^(c/127) Hz."))

    # --- T5 : balayage RESONANCE (CUTOFF=96, ton ≈ fc, mode BP) ---
    fc96 = 40 * (300 ** (96 / 127))
    f_t37 = FA / (16 * 37)
    prog = [0xF3]
    prog += w(7, 0x3E)
    prog += w(8, 0x0F)
    prog += w16(0, 1, 37)           # TP=37 → fT ≈ 2956 Hz
    prog += w(0x10, 0x02)           # BP
    prog += w(0x11, 96)             # CUTOFF=96 → fc ≈ 2986 Hz
    for res in range(16):
        prog += w(0x12, res)        # RESONANCE 0..15
        prog += delay_ms(62)
    prog += [0x18, 0xFE]
    scripts["spa_res_sweep_bp"] = script(
        "spa_res_sweep_bp",
        f"T5 — balayage RESONANCE 0..15 (~62 ms/pas), CUTOFF=96 "
        f"(fc≈{fc96:.0f} Hz), ton TP=37 (fT≈{f_t37:.0f} Hz ≈ fc), mode BP, VOL=64",
        prog, 1050,
        extra_comment=(
            "Attendu : RMS par fenêtre croissant avec RESONANCE\n"
            "(Q = 0,5 + 3,5·r/15 → 0,5 à 4 ; gain BP à fc = Q)."))

    # --- T7 : CLIP sticky + auto-effacement ---
    # Excitation COHÉRENTE par construction : les 3 canaux en mode enveloppe
    # (R8=R9=R10=0x10) sortent tous le même niveau d'enveloppe simultanément
    # (générateur d'enveloppe unique partagé) → mix = 3×dac_amp[env_vol],
    # max 765. L'enveloppe est retriggée par écritures R13 alternées
    # (forme 4 = montée puis maintien à 31 ; forme 0 = descente puis
    # maintien à 0, sémantique spec §6) → excitation quasi carrée à
    # f ≈ 125 Hz. CUTOFF=25 → fc ≈ 123 Hz ≈ f, RES=15 → Q=4, VOL=127.
    # Note (finding Z2) : 3 canaux TON ne sont pas utilisables tels quels
    # pour T7 — les compteurs de ton tournent librement pendant les
    # écritures séquentielles des TP et la parité de tone_op au moment de
    # l'écriture n'est pas contrôlée (TP=0 = toggle à chaque fire) →
    # déphasage non maîtrisé (mesuré : max brut 510 au lieu de 765,
    # fondamentale annulée). L'enveloppe partagée lève cette ambiguïté.
    fc25 = 40 * (300 ** (25 / 127))
    prog = [0xF3]
    prog += w(7, 0x3F)              # tons+bruits off → sortie continue
    prog += w(8, 0x10)              # canal A mode enveloppe
    prog += w(9, 0x10)              # canal B mode enveloppe
    prog += w(10, 0x10)             # canal C mode enveloppe
    prog += w(11, 0x01)             # EP=1 : course 31 pas × 8 ticks ≈ 142 µs
    prog += w(12, 0x00)
    prog += w(0x10, 0x00)           # CONFIG : LP
    prog += w(0x11, 25)             # CUTOFF=25 → fc ≈ 123 Hz
    prog += w(0x12, 15)             # RES=15 → Q=4
    prog += w(0x13, 127)            # VOL=127 → gain 127/64 ≈ 1,984
    # boucle : w(13,4) + d + r(15) + d + w(13,0) + d + r(15) + d
    # période = 218 + 4×(26×267+5) = 28006 T → f ≈ 124,97 Hz ≈ fc
    for _ in range(37):
        prog += w(13, 4)            # montée puis maintien à 31
        prog += delay_iters(267)
        prog += r(0x15)             # lecture STATUS (auto-efface CLIP)
        prog += delay_iters(267)
        prog += w(13, 0)            # descente puis maintien à 0
        prog += delay_iters(267)
        prog += r(0x15)             # lecture STATUS
        prog += delay_iters(267)
    prog += [0x18, 0xFE]
    scripts["spa_clip"] = script(
        "spa_clip",
        "T7 — CLIP : 3 canaux en mode enveloppe (cohérents), enveloppe "
        "retriggerée à ~125 Hz ≈ fc(25)≈123 Hz, RES=15 (Q=4), VOL=127, LP, "
        "~300 ms + 74 lectures STATUS périodiques",
        prog, 350,
        extra_comment=(
            "Attendu : gain résonant Q=4 à f≈fc → crête de chaîne "
            "(DC 0,373 + fondamentale ~0,47×4) × 1,984 ≈ 4,4 > rail +4 ; "
            "CLIP=1 ; le reglog montre des lectures $15 renvoyer $02 (sticky) "
            "puis $00 après auto-effacement, re-déclenché tant que le signal "
            "sature. L'oracle ne clamp pas (il voit tout) : le filtré "
            "dépasse largement la pleine échelle DAC 765."))

    for name, content in sorted(scripts.items()):
        path = os.path.join(OUT_DIR, name + ".txt")
        with open(path, "w") as f:
            f.write(content)
        print(f"écrit {path}")


if __name__ == "__main__":
    main()
