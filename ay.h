/* ay.h -- AY-3-8912/YM2149 model for ZOTSynth (oracle SPA-8913, jalon Z1).
 *
 * Modèle de référence pour la baseline AY normative (spec SPA-8913 §6,
 * /Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md).
 *
 * Deux autorités (arbitrage Jérôme 27/12/2026, NOTE-Z1 §5) :
 *   - ANALOGIQUE : réplique du module PSG du core MiST (YM2149.vhd de
 *     gyurco/ZX_Spectrum-128K_MIST @ 82e9c4c) — table DAC 32 entrées
 *     mesurée sur puce réelle copiée verbatim, mixage linéaire mono
 *     (somme des 3 canaux, 0..765), cadences du module (SEL non câblée
 *     → préscalaire /8, ce_psg = fA).
 *   - FONCTIONNEL : spec §6 normative — 16 formes d'enveloppe, CONT=0 =
 *     course unique puis maintien au NIVEAU FINAL. Écart connu du module
 *     (finding Z1) : ses formes 4-7 (CONT=0, ATTACK=1) wrappe à 0 au lieu
 *     de maintenir à 31 (off-by-one is_top vs is_top_m1) — même bug que
 *     l'audio.c de l'AT2150A côté MSS (non-conformité (4), corrigé en C2).
 *     L'oracle implémente la spec : formes 4-7 maintenues à 31.
 *
 * Cadences (fA = horloge AY paramétrique, défaut 1750000 Hz (ADR-HORLOGE
 * MNS acté 27/12/2026), rôle de
 * ce_psg dans le core ; jamais codée en dur dans les formules) :
 *   fT = fA / (16 * TP)     ton, TP 12 bits (0 traité comme 1)
 *   fN = fA / (16 * NP)     bruit, NP 5 bits (0 traité comme 1), LFSR 17 bits
 *   pas d'enveloppe = fA / (8 * EP), 32 pas par cycle (YM2149 double
 *   cadence/résolution) → cycle = 256 * EP / fA, EP 16 bits (0 comme 1)
 *
 * Simplifications documentées vs VHDL (NOTE-Z1 H6) :
 *   (a) redémarrage d'enveloppe appliqué immédiatement à l'écriture R13
 *       (VHDL : au front clk_sys suivant, écart < 1/fA) ;
 *   (b) mix calculé par échantillon depuis l'état courant (VHDL : somme
 *       multiplexée par phases cnt_div, mise à jour à fA/4, skew de
 *       quelques ticks entre canaux — invisible à fs << fA/4) ;
 *   (c) LFSR bruit et bascules ton initialisés à 0 (le VHDL n'a pas de
 *       reset sur ces registres — point à vérifier en S1) ;
 *   (d) index de registre = latch & index_mask (0x0F en Z1, fidèle à
 *       addr(3 downto 0) du VHDL ; Z2 étendra pour les registres SPA).
 *
 * Libc seule. Tout est en double précision à l'intérieur ; la sortie
 * (mix) est un entier exact 0..765.
 */

#ifndef AY_H
#define AY_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define AY_DEFAULT_FA   1750000.0   /* Hz, ACTÉ ADR-HORLOGE MNS 27/12/2026 (ce_psg = 112MHz/64, mesure S1) */
#define AY_MIX_MAX      765         /* 3 * 255 */
#define AY_NUM_REGS     16

/* Table DAC 32 entrées, copiée verbatim de YM2149.vhd (p_op_mixer) :
 * « measured outputs from a real chip for a single isolated channel
 *  into a 1K load ». Index = amplitude 5 bits (0..31). */
extern const uint8_t ay_dac_table[32];

typedef void (*AYSampleFn)(void *ctx, uint16_t mix);

typedef struct AY {
    /* --- configuration --- */
    double fa;              /* horloge AY (rôle de ce_psg), Hz */
    double sample_rate;     /* fs échantillonnage, 0 = désactivé */
    AYSampleFn on_sample;   /* callback échantillon (mix u16) */
    void *on_sample_ctx;
    uint8_t index_mask;     /* 0x0F en Z1 (VHDL addr(3:0)) */
    uint8_t ioa_in, iob_in; /* ports E/S (R14/R15), défaut 0 */
    int io_out_read_in;     /* défaut 1 (generic IO_OUT_READ_IN du VHDL) */

    /* --- base de temps oracle (secondes) --- */
    double t;
    double next_tick_time;    /* prochain tick ENA (1/fA) */
    double next_sample_time;  /* prochain échantillon (1/fs) */

    /* --- registres + latch d'index --- */
    uint8_t regs[AY_NUM_REGS];
    uint8_t latch;

    /* --- diviseur maître (p_divider, SEL=1 → /8) --- */
    uint8_t cnt_div;         /* 4 bits, recharge à 7 */
    uint8_t noise_div;
    uint8_t ena_div;         /* registered : lu old par les autres processus */
    uint8_t ena_div_noise;   /* registered */

    /* --- générateurs de ton (p_tone_gens) --- */
    uint16_t tone_cnt[3];    /* 12 bits */
    uint8_t  tone_op[3];

    /* --- générateur de bruit (p_noise_gen) --- */
    uint8_t  noise_cnt;      /* 5 bits */
    uint32_t poly17;         /* LFSR 17 bits, sortie = bit 0 */

    /* --- enveloppe (p_envelope_freq + p_envelope_shape) --- */
    uint16_t env_cnt;
    uint8_t  env_ena;        /* registered */
    uint8_t  env_vol;        /* 5 bits (0..31) */
    uint8_t  env_inc;        /* 1 = monte, 0 = descend */
    uint8_t  env_hold;
} AY;

/* Crée un AY à l'horloge fa (AY_DEFAULT_FA si fa <= 0). */
AY *ay_create(double fa);
void ay_destroy(AY *ay);

/* Reset type RESET_L du module : registres à 0, enveloppe rechargée
 * depuis R13=0 (ATTACK=0 → env_vol=31, descente), compteurs à 0. */
void ay_reset(AY *ay);

/* Active l'échantillonnage à fs Hz avec callback (fs <= 0 désactive). */
void ay_set_sample_rate(AY *ay, double fs, AYSampleFn fn, void *ctx);

/* Protocole bus 128K : $FFFD = latch d'index, $BFFD = donnée.
 * L'index effectif = latch & index_mask (wrap mod 16 en Z1, fidèle VHDL).
 * Écrire R13 redémarre l'enveloppe immédiatement (simplification (a)). */
void ay_latch(AY *ay, uint8_t val);
void ay_write(AY *ay, uint8_t val);

/* Lecture $FFFD : contenu registre avec les masquages de p_rdata
 * (R1/R3/R5 : nibble haut à 0 ; R6/R8-R10 : 5 bits ; R13 : 4 bits ;
 * R14/R15 : ports E/S selon io_out_read_in et R7). */
uint8_t ay_read(AY *ay);

/* Avance le temps de dt secondes : traite les ticks ENA et émet les
 * échantillons dans l'ordre temporel. */
void ay_advance(AY *ay, double dt);

/* Avance exactement d'un tick ENA (usage : tests unitaires et harnais à
 * pilotage direct). */
void ay_step_tick(AY *ay);

/* Mix mono courant : somme des 3 dac_amp (0..765), recalculé depuis
 * l'état (simplification (b)). */
uint16_t ay_mix(AY *ay);

#ifdef __cplusplus
}
#endif

#endif /* AY_H */
