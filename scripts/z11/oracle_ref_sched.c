/* oracle_ref_sched.c — Z11 : générateur de référence oracle filtrée pour
 * les séquences MNS/S2 (demo sched600 et suivantes).
 *
 * Utilise l'oracle C NON MODIFIÉ (ay.c) avec le pattern d'injection DC
 * de ay_test.c (poke_mix) : R7=0x3F (tons+bruits off → sortie continue),
 * volumes canaux réglés par phase. Valable pour les séquences composées
 * de niveaux DC atteignables par sommes de dac_amp[0..15] (sched600 =
 * 0/765/255, steps ; pas ramp/alt qui demandent des valeurs arbitraires).
 *
 * Sorties :
 *   --ticks FILE   : par tick, "t filt_y y_int" (filt_y double oracle,
 *                    y_int = ay_filt_output = floor(filt_y*1024) clampé s16)
 *   --export FILE  : export décimé s16le selon la règle MNS/S2 exacte
 *                    (Fraction 875/24 : sample k = tick j=(k*875)//24,
 *                    tant que j < n_ticks) — "valeur tenue au dernier
 *                    tick AY <= t_k", convention Z1/Z2.
 *
 * Paramètres filtre passés en argv : mode cutoff res vol.
 * Validation croisée possible contre resultats/z2/expected_filt.h
 * (modèle Python indépendant, scénario 0 = LP/64/4/64 = sched600_lp).
 *
 * Compile : cc -O2 -I. -o /tmp/oracle_ref_sched scripts/z11/oracle_ref_sched.c ay.c sha256.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "ay.h"

/* pattern poke_mix de ay_test.c (injection DC par volumes canaux) */
static void poke_mix(AY *ay, int phase)
{
    ay->regs[7] = 0x3F;
    if (phase == 0) {
        ay->regs[8] = ay->regs[9] = ay->regs[10] = 0x00;      /* mix 0 */
    } else if (phase == 1) {
        ay->regs[8] = ay->regs[9] = ay->regs[10] = 0x0F;      /* mix 765 */
    } else {
        ay->regs[8] = 0x0F; ay->regs[9] = ay->regs[10] = 0x00; /* mix 255 */
    }
}

/* sched600 : 200 ticks mix=0, 200 mix=765, 200 mix=255 */
static int sched600_phase(int t)
{
    return t < 200 ? 0 : (t < 400 ? 1 : 2);
}

/* steps (MNS/S2 gen_mix_sequences) : 50×0, 50×765, 50×0, 50×765, 100×255 */
static int steps_phase(int t)
{
    if (t < 50) return 0;
    if (t < 100) return 1;
    if (t < 150) return 0;
    if (t < 200) return 1;
    return 2;
}

static int g_seq_kind = 0;   /* 0 = sched600, 1 = steps */

static int seq_phase(int t)
{
    return g_seq_kind == 1 ? steps_phase(t) : sched600_phase(t);
}

int main(int argc, char **argv)
{
    const char *ticks_path = NULL, *export_path = NULL;
    int mode = 0, cutoff = 64, res = 4, vol = 64;
    int n_ticks = 600;
    int i;

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--ticks") && i + 1 < argc) ticks_path = argv[++i];
        else if (!strcmp(argv[i], "--export") && i + 1 < argc) export_path = argv[++i];
        else if (!strcmp(argv[i], "--mode") && i + 1 < argc) mode = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--cutoff") && i + 1 < argc) cutoff = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--res") && i + 1 < argc) res = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--vol") && i + 1 < argc) vol = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--ticks-n") && i + 1 < argc) n_ticks = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--seq") && i + 1 < argc) {
            if (!strcmp(argv[++i], "steps")) g_seq_kind = 1;
        }
        else { fprintf(stderr, "arg inconnu: %s\n", argv[i]); return 2; }
    }

    AY *ay = ay_create(0);
    ay_set_spa_mode(ay, 1);
    ay_reset(ay);
    /* écritures registres étendus via l'API publique (helper de ay_test.c) */
    ay_latch(ay, 0x11); ay_write(ay, (uint8_t)cutoff);
    ay_latch(ay, 0x12); ay_write(ay, (uint8_t)res);
    ay_latch(ay, 0x13); ay_write(ay, (uint8_t)vol);
    ay_latch(ay, 0x10); ay_write(ay, (uint8_t)(mode << 1)); /* CONFIG MODE */

    int *y_int = malloc(sizeof(int) * n_ticks);
    double *y_d = malloc(sizeof(double) * n_ticks);
    FILE *ft = ticks_path ? fopen(ticks_path, "w") : NULL;
    for (int t = 0; t < n_ticks; t++) {
        poke_mix(ay, seq_phase(t));
        ay_step_tick(ay);
        y_d[t] = ay->filt_y;
        y_int[t] = ay_filt_output(ay);
        if (ft) fprintf(ft, "%d %.17g %d\n", t, ay->filt_y, y_int[t]);
    }
    if (ft) fclose(ft);

    if (export_path) {
        /* règle de décimation MNS/S2 exacte (export_filt.py) :
         * ratio = Fraction(1750000, 48000) = 875/24 ;
         * sample k = tick j = (k*875)//24, tant que j < n_ticks */
        FILE *fe = fopen(export_path, "wb");
        int count = 0;
        for (int k = 0;; k++) {
            long j = ((long)k * 875) / 24;
            if (j >= n_ticks) break;
            int16_t v = (int16_t)y_int[j];
            fwrite(&v, 2, 1, fe);
            count++;
        }
        fclose(fe);
        printf("export décimé : %d samples écrits dans %s\n", count, export_path);
        /* imprime aussi la série pour comparaison visuelle */
        printf("série décimée oracle :");
        for (int k = 0;; k++) {
            long j = ((long)k * 875) / 24;
            if (j >= n_ticks) break;
            printf(" %d", y_int[j]);
        }
        printf("\n");
    }

    free(y_int); free(y_d);
    ay_destroy(ay);
    return 0;
}
