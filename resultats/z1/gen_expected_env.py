#!/usr/bin/env python3
"""Génère les séquences d'enveloppe ATTENDUES (40 pas) pour les 16 formes,
à partir des règles canoniques écrites depuis la spec SPA-8913 §6 et la
table des formes AY/YM2149 — INDÉPENDAMMENT de ay.c (preuve croisée).

Règles canoniques (autorité fonctionnelle = spec §6, arbitrage Q1 prime) :
- CONT=0 (formes 0-7) : course unique depuis le départ (31 si ATTACK=0,
  0 si ATTACK=1) dans le sens (descendant si ATTACK=0, montant si
  ATTACK=1), puis MAINTIEN AU NIVEAU FINAL (0 si descendant, 31 si
  montant). ALT/HOLD ignorés quand CONT=0.
- CONT=1, HOLD=0, ALT=0 (formes 8, 12) : course libre avec wrap mod 32.
- CONT=1, HOLD=0, ALT=1 (formes 10, 14) : triangle avec pause d'1 pas
  à chaque extrême.
- CONT=1, HOLD=1, ALT=0 (formes 9, 13) : course unique puis maintien
  À l'extrême final atteint (0 pour 9, 31 pour 13), sans wrap.
- CONT=1, HOLD=1, ALT=1 (formes 11, 15) : course jusqu'à l'extrême, puis
  UN pas supplémentaire (wrap à l'extrême opposé) et maintien là
  (31 pour 11, 0 pour 15).

Sortie : tableaux C à coller dans ay_test.c + affichage lisible.
Archivé dans resultats/z1/ comme preuve de la grille V3/V4.
"""

N = 40  # nombre de pas générés


def expected_sequence(form, n=N):
    cont = (form >> 3) & 1
    attack = (form >> 2) & 1
    alt = (form >> 1) & 1
    hold = form & 1

    vol = 31 if attack == 0 else 0
    inc = -1 if attack == 0 else 1
    held = False
    seq = [vol]

    for _ in range(n):
        old_vol, old_inc, old_held = vol, inc, held
        # pas (si non tenu)
        if not old_held:
            vol = (vol + old_inc) % 32
        # contrôle de forme (drapeaux calculés sur l'ANCIEN vol)
        is_bot = old_vol == 0
        is_bot_p1 = old_vol == 1
        is_top_m1 = old_vol == 30
        is_top = old_vol == 31

        if cont == 0:
            # course unique puis maintien au niveau final (spec §6)
            if old_inc == -1:
                if is_bot_p1:
                    held = True          # atteint 0, tient à 0
            else:
                if is_top_m1:
                    held = True          # atteint 31, tient à 31 (Q1 prime)
        elif hold == 0 and alt == 0:
            pass                          # course libre (wrap)
        elif hold == 0 and alt == 1:
            # triangle avec pause d'1 pas aux extrêmes
            if old_inc == -1:
                if is_bot_p1:
                    held = True
                if is_bot:
                    held = False
                    inc = 1
            else:
                if is_top_m1:
                    held = True
                if is_top:
                    held = False
                    inc = -1
        elif hold == 1 and alt == 0:
            if old_inc == -1:
                if is_bot_p1:
                    held = True          # tient à 0
            else:
                if is_top_m1:
                    held = True          # tient à 31
        else:  # hold == 1 and alt == 1
            if old_inc == -1:
                if is_bot:
                    held = True          # wrap à 31 puis tient à 31
            else:
                if is_top:
                    held = True          # wrap à 0 puis tient à 0
        seq.append(vol)
    return seq


def main():
    print("/* Généré par resultats/z1/gen_expected_env.py — règles canoniques")
    print(" * spec §6 / table des formes AY, indépendantes de ay.c. */")
    print("static const uint8_t expected_env[16][N_ENV_STEPS] = {")
    for form in range(16):
        seq = expected_sequence(form)
        body = ",".join(str(v) for v in seq)
        print(f"    /* forme {form:2d} (C={(form>>3)&1} A={(form>>2)&1} Al={(form>>1)&1} H={form&1}) */")
        print(f"    {{{body}}},")
    print("};")
    print()
    for form in range(16):
        seq = expected_sequence(form, 40)
        print(f"forme {form:2d}: {seq}")


if __name__ == "__main__":
    main()
