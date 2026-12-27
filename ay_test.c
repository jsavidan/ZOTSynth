/* ay_test.c -- tests unitaires du modèle AY (ZOTSynth, jalon Z1).
 *
 * Grille de verdict de la NOTE-Z1 :
 *   V2  fT = fA/(16·TP) mesuré par comptage de bascules
 *   V3  16 formes d'enveloppe conformes aux séquences attendues
 *       (générées indépendamment : resultats/z1/gen_expected_env.py,
 *       règles canoniques spec §6 / table des formes)
 *   V4  CONT=0 : course unique puis maintien au niveau final
 *       (formes 0-3 → 0, formes 4-7 → 31 ; arbitrage Q1 prime)
 *   V5  fN = fA/(16·NP) et pas d'enveloppe = fA/(8·EP) mesurés
 *   + table DAC verbatim, logique de mixage, masquages de lecture,
 *     redémarrage d'enveloppe sur écriture R13, échantillonnage,
 *     SHA-256 (vecteur FIPS « abc »).
 *
 * Style calqué sur z80_test.c : compteurs passed/failed, sortie texte. */

#include "ay.h"
#include "sha256.h"
#include "expected_filt.h"   /* généré par resultats/z2/gen_expected_filt.py */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>

static int tests_run = 0, tests_failed = 0;

#define CHECK(cond, msg) do { \
    tests_run++; \
    if (!(cond)) { tests_failed++; \
        printf("FAIL: %s (ligne %d)\n", msg, __LINE__); } \
} while (0)

/* Séquences attendues générées par resultats/z1/gen_expected_env.py
 * (règles canoniques spec §6, indépendantes de ay.c). 41 valeurs :
 * état initial + 40 événements d'enveloppe. */
#define N_ENV_STEPS 41
static const uint8_t expected_env[16][N_ENV_STEPS] = {
    /* forme  0 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,0,0,0,0,0,0,0,0,0},
    /* forme  1 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,0,0,0,0,0,0,0,0,0},
    /* forme  2 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,0,0,0,0,0,0,0,0,0},
    /* forme  3 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,0,0,0,0,0,0,0,0,0},
    /* forme  4 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,31,31,31,31,31,31,31,31,31},
    /* forme  5 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,31,31,31,31,31,31,31,31,31},
    /* forme  6 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,31,31,31,31,31,31,31,31,31},
    /* forme  7 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,31,31,31,31,31,31,31,31,31},
    /* forme  8 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,31,30,29,28,27,26,25,24,23},
    /* forme  9 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,0,0,0,0,0,0,0,0,0},
    /* forme 10 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,0,1,2,3,4,5,6,7,8},
    /* forme 11 */ {31,30,29,28,27,26,25,24,23,22,21,20,19,18,17,16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0,31,31,31,31,31,31,31,31,31},
    /* forme 12 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,0,1,2,3,4,5,6,7,8},
    /* forme 13 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,31,31,31,31,31,31,31,31,31},
    /* forme 14 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,31,30,29,28,27,26,25,24,23},
    /* forme 15 */ {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,0,0,0,0,0,0,0,0,0},
};

/* Table DAC attendue, retranscrite du listing YM2149.vhd (p_op_mixer). */
static const uint8_t expected_dac[32] = {
    0x00,0x01,0x02,0x02,0x03,0x03,0x04,0x05,
    0x06,0x07,0x08,0x09,0x0B,0x0D,0x10,0x13,
    0x16,0x1A,0x1F,0x25,0x2C,0x34,0x3D,0x48,
    0x54,0x63,0x74,0x88,0x9F,0xBA,0xD9,0xFF
};

static void test_dac_table(void) {
    for (int i = 0; i < 32; i++)
        CHECK(ay_dac_table[i] == expected_dac[i], "table DAC verbatim");
    CHECK(ay_dac_table[0] == 0x00 && ay_dac_table[31] == 0xFF, "extrémités DAC");
    for (int i = 1; i < 32; i++)
        CHECK(ay_dac_table[i] >= ay_dac_table[i - 1], "DAC monotone croissante");
}

/* Collecte la séquence d'enveloppe : état initial puis une valeur par
 * événement env_ena (EP=1 → un événement tous les 8 ticks ENA). */
static int collect_env(AY *ay, int form, uint8_t *out, int max) {
    ay_reset(ay);
    ay_latch(ay, 11); ay_write(ay, 1);   /* EP = 1 (R11=1, R12=0) */
    ay_latch(ay, 12); ay_write(ay, 0);
    ay_latch(ay, 13); ay_write(ay, (uint8_t)form);  /* redémarre l'enveloppe */
    int n = 0;
    out[n++] = ay->env_vol;              /* état initial */
    for (int tick = 0; tick < 8 * (max + 4) && n < max; tick++) {
        uint8_t old_env_ena = ay->env_ena;
        ay_step_tick(ay);
        if (old_env_ena)
            out[n++] = ay->env_vol;
    }
    return n;
}

static void test_envelope_shapes(void) {
    AY *ay = ay_create(0);
    uint8_t seq[N_ENV_STEPS + 8];
    for (int form = 0; form < 16; form++) {
        int n = collect_env(ay, form, seq, N_ENV_STEPS);
        char msg[64];
        snprintf(msg, sizeof(msg), "forme %d : nb événements", form);
        CHECK(n >= N_ENV_STEPS, msg);
        int ok = 1;
        for (int i = 0; i < N_ENV_STEPS && i < n; i++)
            if (seq[i] != expected_env[form][i]) { ok = 0; break; }
        snprintf(msg, sizeof(msg), "forme %d : séquence conforme", form);
        CHECK(ok, msg);
        if (!ok)
            printf("  forme %d obtenu: %d %d %d ... attendu: %d %d %d ...\n",
                   form, seq[0], seq[1], seq[2],
                   expected_env[form][0], expected_env[form][1],
                   expected_env[form][2]);
    }
    ay_destroy(ay);
}

static void test_cont0_hold(void) {
    /* V4 / arbitrage Q1 prime : CONT=0 = course unique puis maintien au
     * NIVEAU FINAL. Formes 0-3 (descendantes) → 0 ; formes 4-7
     * (montantes) → 31. Le module VHDL tient à 0 pour 4-7 (finding Z1). */
    AY *ay = ay_create(0);
    uint8_t seq[N_ENV_STEPS + 8];
    for (int form = 0; form < 8; form++) {
        collect_env(ay, form, seq, N_ENV_STEPS);
        uint8_t final = seq[N_ENV_STEPS - 1];
        uint8_t want = (form < 4) ? 0 : 31;
        char msg[64];
        snprintf(msg, sizeof(msg), "CONT=0 forme %d maintient à %d", form, want);
        CHECK(final == want, msg);
    }
    ay_destroy(ay);
}

static void test_tone_frequency(void) {
    /* V2 : fT = fA/(16·TP) → bascule tous les TP ena_div, ena_div à
     * fA/8 → une bascule tous les 8·TP ticks ENA (période ton = 16·TP). */
    AY *ay = ay_create(0);
    ay_reset(ay);
    ay_latch(ay, 0); ay_write(ay, 100);  /* TP = 100 (R0=100, R1=0) */
    ay_latch(ay, 1); ay_write(ay, 0);
    const int TP = 100;
    const int ticks_per_toggle = 8 * TP;
    const int N = 1000 * ticks_per_toggle;   /* 1000 bascules attendues */
    int toggles = 0;
    uint8_t prev = ay->tone_op[0];
    for (int i = 0; i < N; i++) {
        ay_step_tick(ay);
        if (ay->tone_op[0] != prev) { toggles++; prev = ay->tone_op[0]; }
    }
    CHECK(toggles >= 999 && toggles <= 1001, "fT : 1 bascule / (8·TP) ticks");
    ay_destroy(ay);
}

static void test_noise_frequency(void) {
    /* V5 : fN = fA/(16·NP) → décalage LFSR tous les NP ena_div_noise,
     * ena_div_noise à fA/16 → un décalage tous les 16·NP ticks. */
    AY *ay = ay_create(0);
    ay_reset(ay);
    ay_latch(ay, 6); ay_write(ay, 16);   /* NP = 16 */
    const int NP = 16;
    const int ticks_per_shift = 16 * NP;
    const int N = 1000 * ticks_per_shift;    /* 1000 décalages attendus */
    int shifts = 0;
    uint32_t prev = ay->poly17;
    for (int i = 0; i < N; i++) {
        ay_step_tick(ay);
        if (ay->poly17 != prev) { shifts++; prev = ay->poly17; }
    }
    CHECK(shifts >= 999 && shifts <= 1001, "fN : 1 décalage / (16·NP) ticks");
    ay_destroy(ay);
}

static void test_envelope_frequency(void) {
    /* V5 : pas d'enveloppe = fA/(8·EP) → un pas tous les 8·EP ticks
     * (forme 8, course libre : env_vol change à chaque pas). */
    AY *ay = ay_create(0);
    ay_reset(ay);
    ay_latch(ay, 11); ay_write(ay, 0);   /* EP = 256 (R11=0, R12=1) */
    ay_latch(ay, 12); ay_write(ay, 1);
    ay_latch(ay, 13); ay_write(ay, 8);   /* forme 8 : course libre */
    const int EP = 256;
    const int ticks_per_step = 8 * EP;
    const int N = 1000 * ticks_per_step;    /* 1000 pas attendus */
    int steps = 0;
    uint8_t prev = ay->env_vol;
    for (int i = 0; i < N; i++) {
        ay_step_tick(ay);
        if (ay->env_vol != prev) { steps++; prev = ay->env_vol; }
    }
    CHECK(steps >= 999 && steps <= 1001, "fE : 1 pas / (8·EP) ticks");
    ay_destroy(ay);
}

static void test_mixer(void) {
    AY *ay = ay_create(0);
    ay_reset(ay);
    /* Après reset : reg7=0 (tons+bruits activés), tone_op=0, poly17=0
     * → aucun canal mixé → silence. */
    CHECK(ay_mix(ay) == 0, "mix silence après reset");

    /* Canal A en continu (ton et bruit désactivés), vol 15 → amp 31. */
    ay->regs[7] = 0x09;                   /* ton A off, bruit A off */
    ay->regs[8] = 0x0F;
    CHECK(ay_mix(ay) == 255, "mix canal A vol 15 = 255");

    /* Mapping volume : v=0 → 0 ; v≥1 → amp = 2v+1. */
    for (int v = 0; v <= 15; v++) {
        ay->regs[8] = (uint8_t)v;
        uint8_t amp = (v == 0) ? 0 : (uint8_t)(2 * v + 1);
        char msg[64];
        snprintf(msg, sizeof(msg), "mapping vol %d", v);
        CHECK(ay_mix(ay) == ay_dac_table[amp], msg);
    }

    /* Mode enveloppe (bit 4 de R8) : amp = env_vol. */
    ay->regs[8] = 0x10;
    ay->env_vol = 17;
    CHECK(ay_mix(ay) == ay_dac_table[17], "mode enveloppe amp = env_vol");

    /* Gating ton : ton activé, tone_op=0 → muet ; tone_op=1 → son. */
    ay->regs[7] = 0x08;                   /* bruit A off, ton A actif */
    ay->regs[8] = 0x0F;
    ay->tone_op[0] = 0;
    CHECK(ay_mix(ay) == 0, "gating ton op=0 muet");
    ay->tone_op[0] = 1;
    CHECK(ay_mix(ay) == 255, "gating ton op=1 son");

    /* Gating bruit : bruit activé, bit0 LFSR=0 → muet ; =1 → son. */
    ay->regs[7] = 0x01;                   /* ton A off, bruit A actif */
    ay->poly17 = 0;
    CHECK(ay_mix(ay) == 0, "gating bruit bit0=0 muet");
    ay->poly17 = 1;
    CHECK(ay_mix(ay) == 255, "gating bruit bit0=1 son");

    /* Somme des 3 canaux : 3 × 255 = 765 = AY_MIX_MAX. */
    ay->regs[7] = 0x3F;                   /* tous tons+bruits off (continu) */
    ay->regs[8] = ay->regs[9] = ay->regs[10] = 0x0F;
    CHECK(ay_mix(ay) == AY_MIX_MAX, "somme 3 canaux = 765");

    ay_destroy(ay);
}

static void test_register_read(void) {
    AY *ay = ay_create(0);
    ay_reset(ay);
    /* Masquages p_rdata */
    ay_latch(ay, 0); ay_write(ay, 0xAB);
    ay_latch(ay, 0); CHECK(ay_read(ay) == 0xAB, "lecture R0 complète");
    ay_latch(ay, 1); ay_write(ay, 0xFF);
    ay_latch(ay, 1); CHECK(ay_read(ay) == 0x0F, "lecture R1 masquée 4 bits");
    ay_latch(ay, 6); ay_write(ay, 0xFF);
    ay_latch(ay, 6); CHECK(ay_read(ay) == 0x1F, "lecture R6 masquée 5 bits");
    ay_latch(ay, 8); ay_write(ay, 0xFF);
    ay_latch(ay, 8); CHECK(ay_read(ay) == 0x1F, "lecture R8 masquée 5 bits");
    ay_latch(ay, 13); ay_write(ay, 0xFF);
    ay_latch(ay, 13); CHECK(ay_read(ay) == 0x0F, "lecture R13 masquée 4 bits");

    /* Wrap d'index (Z1 fidèle VHDL addr(3:0)) : latch 0x10 → R0. */
    ay_latch(ay, 0x10); ay_write(ay, 0x55);
    ay_latch(ay, 0); CHECK(ay_read(ay) == 0x55, "wrap index 0x10 → R0 (écriture)");
    ay_latch(ay, 0x10); CHECK(ay_read(ay) == 0x55, "wrap index 0x10 → R0 (lecture)");

    /* Ports E/S : io_out_read_in=1 (défaut module) → lecture = entrée. */
    ay->ioa_in = 0x42;
    ay_latch(ay, 14); CHECK(ay_read(ay) == 0x42, "R14 lecture = ioa_in (défaut)");
    ay->io_out_read_in = 0;
    ay->regs[7] |= 0x40;                  /* port A en sortie */
    ay->regs[14] = 0x99;
    ay_latch(ay, 14); CHECK(ay_read(ay) == 0x99, "R14 lecture = registre (sortie)");

    ay_destroy(ay);
}

static void test_env_restart_on_r13(void) {
    AY *ay = ay_create(0);
    ay_reset(ay);
    ay_latch(ay, 11); ay_write(ay, 1);
    ay_latch(ay, 12); ay_write(ay, 0);
    ay_latch(ay, 13); ay_write(ay, 8);   /* forme 8, départ 31 descendant */
    for (int i = 0; i < 80; i++) ay_step_tick(ay);
    CHECK(ay->env_vol != 31, "enveloppe a progressé");
    ay_latch(ay, 13); ay_write(ay, 8);   /* réécriture R13 → redémarrage */
    CHECK(ay->env_vol == 31 && ay->env_inc == 0 && ay->env_hold == 0,
          "réécriture R13 redémarre l'enveloppe");
    ay_destroy(ay);
}

static int sample_count = 0;
static void count_sample(void *ctx, uint16_t mix) {
    (void)ctx; (void)mix;
    sample_count++;
}

static void test_sampling(void) {
    AY *ay = ay_create(0);
    ay_reset(ay);
    sample_count = 0;
    ay_set_sample_rate(ay, 48000, count_sample, NULL);
    ay_advance(ay, 0.001);               /* 1 ms → 48 échantillons à 48 kHz */
    CHECK(sample_count >= 47 && sample_count <= 49, "échantillonnage 48 kHz");
    ay_destroy(ay);
}

static void test_sha256(void) {
    SHA256_CTX c; uint8_t dig[32]; char hex[65];
    sha256_init(&c);
    sha256_update(&c, (const uint8_t *)"abc", 3);
    sha256_final(&c, dig);
    sha256_hex(dig, hex);
    CHECK(strcmp(hex, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad") == 0,
          "SHA-256 vecteur FIPS \"abc\"");
    sha256_init(&c);
    sha256_final(&c, dig);
    sha256_hex(dig, hex);
    CHECK(strcmp(hex, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855") == 0,
          "SHA-256 vecteur vide");
}


/* ==================== Z2 : mode SPA-8913 ==================== */

static void spa_write_reg(AY *ay, uint8_t reg, uint8_t val) {
    ay_latch(ay, reg);
    ay_write(ay, val);
}

static uint8_t spa_read_reg(AY *ay, uint8_t reg) {
    ay_latch(ay, reg);
    return ay_read(ay);
}

static void test_spa_registers(void) {
    AY *ay = ay_create(0);
    ay_set_spa_mode(ay, 1);
    ay_reset(ay);

    /* Défauts de reset (spec §2) */
    CHECK(ay->spa_config == 0x00 && ay->spa_cutoff == 127 &&
          ay->spa_resonance == 0 && ay->spa_volume == 64 && ay->clip == 0,
          "SPA : défauts de reset");

    /* Détection (T4) */
    CHECK(spa_read_reg(ay, 0x16) == 0x89, "SPA : ID = $89");
    CHECK(spa_read_reg(ay, 0x17) == 0x01, "SPA : REV = $01");

    /* Lectures W strictes → 0 (Q4a) */
    CHECK(spa_read_reg(ay, 0x10) == 0, "SPA : lecture CONFIG = 0 (W strict)");
    spa_write_reg(ay, 0x11, 100);
    CHECK(ay->spa_cutoff == 100, "SPA : écriture CUTOFF acceptée");
    CHECK(spa_read_reg(ay, 0x11) == 0, "SPA : lecture CUTOFF = 0 (W strict)");
    CHECK(spa_read_reg(ay, 0x12) == 0 && spa_read_reg(ay, 0x13) == 0,
          "SPA : lectures RESONANCE/VOLUME = 0");

    /* Hors carte et réservé (T4) */
    CHECK(spa_read_reg(ay, 0x14) == 0, "SPA : $14 réservé lu = 0");
    CHECK(spa_read_reg(ay, 0x1A) == 0 && spa_read_reg(ay, 0xFF) == 0,
          "SPA : lectures hors carte = 0");
    spa_write_reg(ay, 0x14, 0xFF);
    spa_write_reg(ay, 0x1A, 0xFF);
    CHECK(ay->spa_cutoff == 100, "SPA : écritures réservé/hors carte ignorées");

    /* Écritures bornées / masquées */
    spa_write_reg(ay, 0x11, 200);
    CHECK(ay->spa_cutoff == 100, "SPA : CUTOFF >127 ignoré");
    spa_write_reg(ay, 0x12, 0xFF);
    CHECK(ay->spa_resonance == 0x0F, "SPA : RESONANCE bits 7:4 masqués");
    spa_write_reg(ay, 0x13, 200);
    CHECK(ay->spa_volume == 64, "SPA : VOLUME >127 ignoré");
    spa_write_reg(ay, 0x10, 0xFF);
    CHECK(ay->spa_config == 0x06, "SPA : CONFIG bits réservés ignorés (MODE=3)");

    /* UART idle (Q3) */
    CHECK(spa_read_reg(ay, 0x19) == 0x00, "SPA : MSTATUS = $00 (UART idle)");
    CHECK(spa_read_reg(ay, 0x18) == 0, "SPA : MDATA lu = 0 (UART idle)");
    spa_write_reg(ay, 0x18, 0x90);   /* accepté, droppé */
    CHECK(spa_read_reg(ay, 0x19) == 0x00, "SPA : TXBUSY reste 0 (UART idle)");

    /* Index 8 bits (ADR-NC2) : latch $10 → CONFIG, pas R0 */
    ay->regs[0] = 0x42;
    spa_write_reg(ay, 0x10, 0x02);   /* MODE=1 (BP) */
    CHECK(ay->regs[0] == 0x42 && ay->spa_config == 0x02,
          "SPA : index 8 bits, $10 n'éverse pas sur R0");
    ay_latch(ay, 0x00); ay_write(ay, 0x99);
    CHECK(ay->regs[0] == 0x99, "SPA : index $00 → R0 toujours AY");

    /* STATUS : CLIP sticky + auto-effacement (T7) */
    ay->clip = 1;
    CHECK(spa_read_reg(ay, 0x15) == 0x02, "SPA : STATUS lit CLIP=1");
    CHECK(ay->clip == 0, "SPA : CLIP auto-effacé à la lecture");
    CHECK(spa_read_reg(ay, 0x15) == 0x00, "SPA : STATUS relu = 0");

    ay_destroy(ay);

    /* Mode non-SPA : wrap 4 bits préservé (bit-identique Z1) */
    ay = ay_create(0);
    ay_reset(ay);
    CHECK(!ay->spa_enabled && ay->index_mask == 0x0F, "non-SPA : défaut Z1");
    ay_latch(ay, 0x10); ay_write(ay, 0x55);
    CHECK(ay->regs[0] == 0x55, "non-SPA : wrap $10 → R0 préservé");
    ay_destroy(ay);
}

static void test_filt_coeffs(void) {
    AY *ay = ay_create(0);
    ay_set_spa_mode(ay, 1);
    for (int i = 0; i < EXPECTED_N_COEFFS; i++) {
        int c = (int)expected_coeffs[i][0];
        int r = (int)expected_coeffs[i][1];
        ay_reset(ay);
        spa_write_reg(ay, 0x11, (uint8_t)c);
        spa_write_reg(ay, 0x12, (uint8_t)r);
        ay_step_tick(ay);   /* déclenche le recalcul des coefficients */
        char msg[80];
        snprintf(msg, sizeof(msg), "coeffs c=%d r=%d a1", c, r);
        CHECK(fabs(ay->filt_a1 - expected_coeffs[i][2]) < 1e-12, msg);
        snprintf(msg, sizeof(msg), "coeffs c=%d r=%d a2", c, r);
        CHECK(fabs(ay->filt_a2 - expected_coeffs[i][3]) < 1e-12, msg);
        snprintf(msg, sizeof(msg), "coeffs c=%d r=%d a3", c, r);
        CHECK(fabs(ay->filt_a3 - expected_coeffs[i][4]) < 1e-12, msg);
        snprintf(msg, sizeof(msg), "coeffs c=%d r=%d k", c, r);
        CHECK(fabs(ay->filt_k - expected_coeffs[i][5]) < 1e-12, msg);
    }
    ay_destroy(ay);
}

/* Rejoue le scénario partagé avec gen_expected_filt.py :
 * 600 ticks : 200 mix=0, 200 mix=765 (3 canaux DC vol 15), 200 mix=255
 * (1 canal DC vol 15). R7=0x3F (tons+bruits désactivés → continu). */
static void poke_mix(AY *ay, int phase) {
    ay->regs[7] = 0x3F;
    if (phase == 0) {
        ay->regs[8] = ay->regs[9] = ay->regs[10] = 0x00;
    } else if (phase == 1) {
        ay->regs[8] = ay->regs[9] = ay->regs[10] = 0x0F;
    } else {
        ay->regs[8] = 0x0F; ay->regs[9] = ay->regs[10] = 0x00;
    }
}

static void test_filt_sequences(void) {
    static const uint8_t modes[FILT_N_SCENARIOS] = {0, 1, 2, 3, 0};
    static const uint8_t vols[FILT_N_SCENARIOS]  = {64, 64, 64, 64, 127};
    AY *ay = ay_create(0);
    ay_set_spa_mode(ay, 1);
    for (int sc = 0; sc < FILT_N_SCENARIOS; sc++) {
        ay_reset(ay);
        spa_write_reg(ay, 0x11, 64);           /* CUTOFF=64 */
        spa_write_reg(ay, 0x12, 4);            /* RESONANCE=4 */
        spa_write_reg(ay, 0x13, vols[sc]);     /* VOLUME */
        spa_write_reg(ay, 0x10, modes[sc] << 1);/* CONFIG MODE */
        double max_err = 0.0;
        for (int t = 0; t < FILT_N_TICKS; t++) {
            poke_mix(ay, t < 200 ? 0 : (t < 400 ? 1 : 2));
            ay_step_tick(ay);
            double err = fabs(ay->filt_y - expected_filt[sc][t]);
            if (err > max_err) max_err = err;
        }
        char msg[80];
        snprintf(msg, sizeof(msg), "séquence filtre scénario %d (err max %.3g)",
                 sc, max_err);
        CHECK(max_err < 1e-9, msg);
        if (max_err >= 1e-9)
            printf("  scénario %d : err max = %.3g\n", sc, max_err);
    }
    /* HP bipolaire : l'excursion négative est présente et reproduite */
    double hp_min = 0.0;
    for (int t = 0; t < FILT_N_TICKS; t++)
        if (expected_filt[2][t] < hp_min) hp_min = expected_filt[2][t];
    CHECK(hp_min < -0.01, "HP : excursion négative attendue présente");
    ay_destroy(ay);
}

static void test_filt_clip(void) {
    AY *ay = ay_create(0);
    ay_set_spa_mode(ay, 1);

    /* Scénario CLIP : 3 canaux ton à fc, RESONANCE=15, VOLUME=127, LP.
     * fc(96) ≈ 2979 Hz ; TP=37 → fT = 1750000/(16·37) ≈ 2956 Hz. */
    ay_reset(ay);
    spa_write_reg(ay, 0x11, 96);
    spa_write_reg(ay, 0x12, 15);
    spa_write_reg(ay, 0x13, 127);
    spa_write_reg(ay, 0x10, 0x00);              /* LP */
    ay->regs[7] = 0x38;                          /* tons A/B/C actifs, bruits off */
    ay->regs[8] = ay->regs[9] = ay->regs[10] = 0x0F;
    for (int ch = 0; ch < 3; ch++) {
        ay->regs[2 * ch] = 37; ay->regs[2 * ch + 1] = 0;   /* TP=37 */
    }
    for (int i = 0; i < 40000 && !ay->clip; i++)
        ay_step_tick(ay);
    CHECK(ay->clip == 1, "CLIP : se positionne à r=15 + vol=127 (T7)");
    CHECK(spa_read_reg(ay, 0x15) == 0x02, "CLIP : STATUS lit le bit1");
    CHECK(ay->clip == 0, "CLIP : auto-effacé par la lecture STATUS");

    /* Scénario sans CLIP : même ton, RESONANCE=0, VOLUME=64 */
    ay_reset(ay);
    spa_write_reg(ay, 0x11, 96);
    spa_write_reg(ay, 0x12, 0);
    spa_write_reg(ay, 0x13, 64);
    ay->regs[7] = 0x38;
    ay->regs[8] = ay->regs[9] = ay->regs[10] = 0x0F;
    for (int ch = 0; ch < 3; ch++) {
        ay->regs[2 * ch] = 37; ay->regs[2 * ch + 1] = 0;
    }
    for (int i = 0; i < 40000; i++)
        ay_step_tick(ay);
    CHECK(ay->clip == 0, "CLIP : reste à 0 à r=0 + vol=64");

    ay_destroy(ay);
}

static void test_filt_atomic(void) {
    /* W8 : une écriture entre deux ticks n'est visible qu'au tick
     * suivant (capture atomique à la frontière d'échantillon). */
    AY *ay = ay_create(0);
    ay_set_spa_mode(ay, 1);
    ay_reset(ay);
    spa_write_reg(ay, 0x11, 127);
    ay_step_tick(ay);
    CHECK(ay->filt_cutoff == 127, "atomique : coefficients à CUTOFF=127");
    spa_write_reg(ay, 0x11, 0);       /* écriture entre deux ticks */
    CHECK(ay->filt_cutoff == 127, "atomique : pas de prise en compte immédiate");
    ay_step_tick(ay);
    CHECK(ay->filt_cutoff == 0, "atomique : visible au tick suivant");
    ay_destroy(ay);
}

static void test_spa_raw_identity(void) {
    /* W2 (niveau unitaire) : même schedule de ticks en mode SPA et non-SPA
     * → ay_mix() identique à chaque tick. */
    AY *a = ay_create(0);
    AY *b = ay_create(0);
    ay_set_spa_mode(b, 1);
    ay_reset(a); ay_reset(b);
    int identical = 1;
    for (int t = 0; t < 600; t++) {
        int phase = t < 200 ? 0 : (t < 400 ? 1 : 2);
        poke_mix(a, phase);
        poke_mix(b, phase);
        ay_step_tick(a);
        ay_step_tick(b);
        if (ay_mix(a) != ay_mix(b)) { identical = 0; break; }
    }
    CHECK(identical, "SPA : mix brut identique au mode Z1 (W2 unitaire)");
    ay_destroy(a);
    ay_destroy(b);
}


/* ==================== Z3 : UART MIDI simulée ($18/$19) ==================== */

static struct {
    int count;
    uint8_t bytes[16];
    double t0[16], t1[16];
} g_tx;

static void on_tx_rec(void *ctx, uint8_t byte, double t_debut, double t_fin) {
    (void)ctx;
    if (g_tx.count < 16) {
        g_tx.bytes[g_tx.count] = byte;
        g_tx.t0[g_tx.count] = t_debut;
        g_tx.t1[g_tx.count] = t_fin;
    }
    g_tx.count++;
}

static void advance_us(AY *ay, double us) {
    ay_advance(ay, us / 1e6);
}

static void test_uart(void) {
    AY *ay = ay_create(AY_DEFAULT_FA);
    ay_set_spa_mode(ay, 1);

    /* --- Sans attache : idle Z2 strict (bit-identique) --- */
    ay_reset(ay);
    CHECK(spa_read_reg(ay, 0x18) == 0, "UART idle : MDATA lu = 0");
    CHECK(spa_read_reg(ay, 0x19) == 0x00, "UART idle : MSTATUS = $00");
    spa_write_reg(ay, 0x18, 0x90);
    CHECK(spa_read_reg(ay, 0x19) == 0x00, "UART idle : écriture droppée, TXBUSY reste 0");
    CHECK(g_tx.count == 0, "UART idle : aucun callback TX");

    /* --- RX cadence réelle : arrivées à 320 µs, RXRDY set/effacé --- */
    {
        static const uint8_t rx[] = {0x90, 0x3C, 0x40};
        g_tx.count = 0;
        ay_reset(ay);
        ay_uart_attach(ay, rx, sizeof(rx), 0.0, AY_UART_BYTE_S, on_tx_rec, NULL);
        CHECK(spa_read_reg(ay, 0x19) == 0x00, "RX : MSTATUS=0 avant le temps");
        advance_us(ay, 1.0);                    /* 1re arrivée due à t=0 */
        CHECK(spa_read_reg(ay, 0x19) == 0x01, "RX : RXRDY=1 après 1re arrivée");
        CHECK(spa_read_reg(ay, 0x18) == 0x90, "RX : MDATA = 1er octet");
        CHECK(spa_read_reg(ay, 0x19) == 0x00, "RX : RXRDY effacé par la lecture");
        advance_us(ay, 318.0);                  /* t ≈ 319 µs : 2e pas due */
        CHECK(spa_read_reg(ay, 0x19) == 0x00, "RX : 2e octet pas encore à 319 µs");
        advance_us(ay, 4.0);                    /* t ≈ 323 µs : 2e due (320) */
        CHECK(spa_read_reg(ay, 0x19) == 0x01, "RX : RXRDY=1 à ~320 µs");
        CHECK(spa_read_reg(ay, 0x18) == 0x3C, "RX : MDATA = 2e octet");
        advance_us(ay, 320.0);                  /* t ≈ 643 µs : 3e due (640) */
        CHECK(spa_read_reg(ay, 0x18) == 0x40, "RX : MDATA = 3e octet");
        CHECK(ay->rx_lost == 0, "RX : aucune perte en cadence lue à temps");
    }

    /* --- Overrun burst : 3 octets au même instant → 1 lu, 2 perdus
     * silencieusement, AUCUN flag d'overrun (spec §3bis, buffer 1 octet) --- */
    {
        static const uint8_t rx[] = {0x11, 0x22, 0x33};
        ay_reset(ay);
        ay_uart_attach(ay, rx, sizeof(rx), 0.0, 0.0, on_tx_rec, NULL);   /* burst */
        advance_us(ay, 1.0);
        CHECK(spa_read_reg(ay, 0x19) == 0x01,
              "Overrun burst : MSTATUS = RXRDY seul (bits 7:2 = 0, pas de flag)");
        CHECK(spa_read_reg(ay, 0x18) == 0x11, "Overrun burst : 1er octet lu");
        CHECK(ay->rx_lost == 2, "Overrun burst : 2 octets perdus silencieusement");
        CHECK(spa_read_reg(ay, 0x19) == 0x00, "Overrun burst : RXRDY effacé après lecture");
    }

    /* --- Overrun cadence réelle : octet suivant arrive avant lecture --- */
    {
        static const uint8_t rx[] = {0xAA, 0xBB};
        ay_reset(ay);
        ay_uart_attach(ay, rx, sizeof(rx), 0.0, AY_UART_BYTE_S, on_tx_rec, NULL);
        advance_us(ay, 1.0);                    /* 1er arrivé, non lu */
        advance_us(ay, 400.0);                  /* 2e dû à 320 µs, RXRDY encore 1 */
        CHECK(ay->rx_lost == 1, "Overrun cadence : 2e octet perdu (non lu à temps)");
        CHECK(spa_read_reg(ay, 0x18) == 0xAA, "Overrun cadence : buffer = 1er octet");
    }

    /* --- TX : émission 320 µs, TXBUSY pollable, écriture pendant busy
     * ignorée (choix oracle documenté, spec = indéfini) --- */
    {
        g_tx.count = 0;
        ay_reset(ay);
        ay_uart_attach(ay, NULL, 0, 0.0, AY_UART_BYTE_S, on_tx_rec, NULL);
        advance_us(ay, 10.0);                   /* t = 10 µs */
        spa_write_reg(ay, 0x18, 0x90);
        CHECK(g_tx.count == 1 && g_tx.bytes[0] == 0x90, "TX : octet émis au callback");
        CHECK(fabs((g_tx.t1[0] - g_tx.t0[0]) - AY_UART_BYTE_S) < 1e-9,
              "TX : durée d'émission = 320 µs exactes (trame 10 bits/31250)");
        CHECK(spa_read_reg(ay, 0x19) == 0x02, "TX : TXBUSY=1 pendant l'émission");
        spa_write_reg(ay, 0x18, 0x99);          /* pendant TXBUSY → ignoré */
        CHECK(g_tx.count == 1, "TX : écriture pendant TXBUSY ignorée (pas de 2e émission)");
        advance_us(ay, 305.0);                  /* t ≈ 315 µs : encore busy (fin 330) */
        CHECK(spa_read_reg(ay, 0x19) == 0x02, "TX : TXBUSY encore 1 à ~315 µs");
        advance_us(ay, 20.0);                   /* t ≈ 335 µs : fin atteinte (330) */
        CHECK(spa_read_reg(ay, 0x19) == 0x00, "TX : TXBUSY retombé après 320 µs");
        spa_write_reg(ay, 0x18, 0x3C);
        CHECK(g_tx.count == 2 && g_tx.bytes[1] == 0x3C, "TX : 2e octet émis après busy");
        CHECK(g_tx.t0[1] - g_tx.t0[0] >= AY_UART_BYTE_S - 1e-6,
              "TX : départs espacés d'au moins 320 µs");
    }

    /* --- Reset : UART idle, schedule RX réarmé --- */
    {
        static const uint8_t rx[] = {0x55};
        ay_reset(ay);
        ay_uart_attach(ay, rx, sizeof(rx), 0.0, AY_UART_BYTE_S, on_tx_rec, NULL);
        advance_us(ay, 1.0);
        CHECK(spa_read_reg(ay, 0x19) == 0x01, "Reset : RXRDY avant reset");
        ay_reset(ay);
        CHECK(spa_read_reg(ay, 0x19) == 0x00, "Reset : UART idle (RXRDY=0, TXBUSY=0)");
        CHECK(ay->rx_lost == 0 && ay->rx_index == 0, "Reset : compteurs RX réarmés");
        advance_us(ay, 1.0);
        CHECK(spa_read_reg(ay, 0x18) == 0x55, "Reset : schedule RX rejoué depuis le début");
    }

    ay_destroy(ay);
}

int main(void) {
    printf("--- Table DAC ---\n");
    test_dac_table();
    printf("--- Formes d'enveloppe (16) ---\n");
    test_envelope_shapes();
    printf("--- CONT=0 maintien niveau final (Q1 prime) ---\n");
    test_cont0_hold();
    printf("--- Fréquences fT / fN / fE ---\n");
    test_tone_frequency();
    test_noise_frequency();
    test_envelope_frequency();
    printf("--- Mixage ---\n");
    test_mixer();
    printf("--- Lectures registres ---\n");
    test_register_read();
    printf("--- Redémarrage enveloppe ---\n");
    test_env_restart_on_r13();
    printf("--- Échantillonnage ---\n");
    test_sampling();
    printf("--- SHA-256 ---\n");
    test_sha256();
    printf("--- SPA : registres étendus (Z2) ---\n");
    test_spa_registers();
    printf("--- SPA : coefficients filtre ---\n");
    test_filt_coeffs();
    printf("--- SPA : séquences filtre ---\n");
    test_filt_sequences();
    printf("--- SPA : CLIP ---\n");
    test_filt_clip();
    printf("--- SPA : capture atomique ---\n");
    test_filt_atomic();
    printf("--- SPA : identité mix brut ---\n");
    test_spa_raw_identity();
    printf("--- UART MIDI (Z3) ---\n");
    test_uart();

    printf("---\nTotal: %d tests, %d passed, %d failed\n",
           tests_run, tests_run - tests_failed, tests_failed);
    return tests_failed ? 1 : 0;
}
