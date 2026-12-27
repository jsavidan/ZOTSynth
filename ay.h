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
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define AY_DEFAULT_FA   1750000.0   /* Hz, ACTÉ ADR-HORLOGE MNS 27/12/2026 (ce_psg = 112MHz/64, mesure S1) */
#define AY_MIX_MAX      765         /* 3 * 255 */
#define AY_NUM_REGS     16

/* SPA-8913 (Z2) : rails Q2.30 en unités réelles (spec AT2150A §5.6) */
#define AY_Q30_RAIL_MAX  (4.0 - 1.0 / 1073741824.0)   /* 4 - 2^-30 */
#define AY_Q30_RAIL_MIN  (-4.0)
/* Scaling chaîne filtrée acté (Q1) : x = mix << 20, y_int = floor(y_reel * 1024) */
#define AY_FILT_SHIFT    20
#define AY_FILT_SCALE    1024.0                          /* 2^20 */

/* Table DAC 32 entrées, copiée verbatim de YM2149.vhd (p_op_mixer) :
 * « measured outputs from a real chip for a single isolated channel
 *  into a 1K load ». Index = amplitude 5 bits (0..31). */
extern const uint8_t ay_dac_table[32];

typedef void (*AYSampleFn)(void *ctx, uint16_t mix);
/* Callback échantillon filtré (mode SPA Z2) : y_int signé (grille unités
 * DAC/mix, y_int = floor(y_réel * 1024), excursion bipolaire possible). */
typedef void (*AYSampleFiltFn)(void *ctx, int32_t y_int);
/* Callback reglog (mode SPA Z2) : accès registre étendu/hors carte.
 * sample_idx = nombre d'échantillons déjà émis au moment de l'accès. */
typedef void (*AYRegLogFn)(void *ctx, uint64_t sample_idx, int is_write,
                           uint8_t index, uint8_t value);

/* Callback fin de tick AY (Z12, drapeau ZOTSYNTH_MIXDUMP côté aydump) :
 * appelé en fin de ay_step_tick, APRÈS la mise à jour de l'état AY et
 * après spa_filter_tick. tick_index = index du pas (0-based, t=k/fA) ;
 * mix = ay_mix() de l'état post-update — exactement l'entrée x du pas
 * de filtre k. NULL par défaut : aucun effet (bit-identique). */
typedef void (*AYTickFn)(void *ctx, uint64_t tick_index, uint16_t mix);

/* UART MIDI (Z3, spec §3bis) : 31250 bauds, trame 10 bits (start + 8
 * données + stop) → temps d'émission d'un octet = 10/31250 = 320 µs. */
#define AY_UART_BYTE_S   (10.0 / 31250.0)

/* Callback émission TX (UART attaché) : octet émis, t_debut/t_fin en
 * secondes sur l'axe ay->t (origine = reset). */
typedef void (*AYTxFn)(void *ctx, uint8_t byte, double t_debut, double t_fin);

/* Callback bus AY (trace de stimulus T1-T3, demande MNS/S1b INBOX
 * 2026-12-27-demande-stimulus-t1-t3) : chaque accès bus dans l'ordre
 * temporel. op : 'L' = latch d'index (écriture $FFFD, reg = index),
 * 'W' = écriture donnée ($BFFD, reg = latch courant, val = donnée),
 * 'R' = lecture ($FFFD, reg = latch courant, val = valeur lue).
 * t_s = ay->t au moment de l'accès (secondes, origine = reset) — temps
 * du modèle oracle, quantifié à la dernière synchro instruction Z80
 * (≤ ~1 instruction, documenté NOTE z3b). */
typedef void (*AYBusFn)(void *ctx, double t_s, char op, uint8_t reg,
                        uint8_t val);

typedef struct AY {
    /* --- configuration --- */
    double fa;              /* horloge AY (rôle de ce_psg), Hz */
    double sample_rate;     /* fs export-échantillonnage, 0 = désactivé */
    AYSampleFn on_sample;   /* callback échantillon brut (mix u16) */
    void *on_sample_ctx;
    AYSampleFiltFn on_sample_filt; /* callback échantillon filtré (SPA) */
    void *on_sample_filt_ctx;
    AYRegLogFn on_reg;      /* callback reglog registres étendus (SPA) */
    void *on_reg_ctx;
    AYTickFn on_tick;       /* callback fin de tick AY (Z12, drapeau mixdump) */
    void *on_tick_ctx;
    AYBusFn on_bus;         /* callback trace de stimulus bus (T1-T3) */
    void *on_bus_ctx;
    uint8_t index_mask;     /* 0x0F hors SPA (VHDL addr(3:0)) ; 0xFF en SPA (ADR-NC2) */
    uint8_t ioa_in, iob_in; /* ports E/S (R14/R15), défaut 0 */
    int io_out_read_in;     /* défaut 1 (generic IO_OUT_READ_IN du VHDL) */

    /* --- mode SPA-8913 (Z2) --- */
    int spa_enabled;        /* 0 = mode Z1 strict (défaut, bit-identique) */
    uint8_t spa_config;     /* $10 : MODE bits 2:1 (val & 0x06), défaut 0 = LP */
    uint8_t spa_cutoff;     /* $11 : 0..127, défaut 127 */
    uint8_t spa_resonance;  /* $12 : 0..15, défaut 0 */
    uint8_t spa_volume;     /* $13 : 0..127, défaut 64 (gain v/64) */
    uint8_t clip;           /* $15 bit1 : CLIP sticky, auto-effacé à la lecture STATUS */

    /* --- filtre SVF TPT (mode SPA, cadence = 1 pas par tick AY, §4bis NOTE-Z2) --- */
    double filt_ic1, filt_ic2;        /* intégrateurs (double, non clampés : oracle voit tout) */
    double filt_a1, filt_a2, filt_a3, filt_k; /* coefficients cachés (fs = fA) */
    uint8_t filt_cutoff, filt_resonance;     /* clé du cache de coefficients */
    int filt_coeffs_valid;
    double filt_y;           /* dernière sortie post-gain (réel, domaine Q2.30 ±4) */

    /* --- base de temps oracle (secondes) --- */
    double t;
    double next_tick_time;    /* prochain tick ENA (1/fA) */
    double next_sample_time;  /* prochain échantillon export (1/fs) */
    uint64_t sample_count;    /* échantillons export émis (index reglog) */
    uint64_t tick_count;      /* pas de tick AY exécutés (Z12 ; index du
                                 prochain pas = tick d'effet d'une écriture
                                 SPA appliquée à l'instant courant) */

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

    /* --- UART MIDI (Z3, spec §3bis) — actif seulement si ay_uart_attach
     * a été appelé ; sinon comportement idle Z2 strict (bit-identique) --- */
    int uart_attached;
    uint8_t rx_buf;          /* octet RX (buffer 1 octet, spec §3bis) */
    int rx_rdy;              /* RXRDY = MSTATUS bit0 */
    double tx_end;           /* fin d'émission TX ; TXBUSY = (t < tx_end) */
    const uint8_t *rx_data;  /* octets à injecter (possédés par l'appelant) */
    size_t rx_len, rx_index;
    double rx_delay;         /* instant 1re arrivée RX (axe ay->t) */
    double rx_interval;      /* gap entre arrivées RX (s) ; 0 = burst (même instant) */
    double rx_next_time;     /* prochaine arrivée RX due */
    uint64_t rx_lost;        /* pertes silencieuses (overrun buffer 1 octet) */
    AYTxFn on_tx;            /* callback par octet émis (NULL = TX muet) */
    void *on_tx_ctx;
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
 * pilotage direct). En mode SPA, enchaîne un pas de filtre SVF TPT. */
void ay_step_tick(AY *ay);

/* Active/désactive le mode SPA-8913 (Z2) : décodage index 8 bits
 * (index_mask 0xFF, ADR-NC2), carte registres $10-$19, chaîne filtrée
 * SVF TPT toujours active. Désactivé (défaut) = mode Z1 strict. */
void ay_set_spa_mode(AY *ay, int enabled);

/* Sortie filtrée courante convertie en entier export (Q1) :
 * y_int = floor(filt_y * 1024), clampé s16. Hors SPA : 0. */
int32_t ay_filt_output(AY *ay);

/* Mix mono courant : somme des 3 dac_amp (0..765), recalculé depuis
 * l'état (simplification (b)). */
uint16_t ay_mix(AY *ay);

/* Attache l'UART MIDI simulé (Z3, spec §3bis). rx = octets à injecter
 * (NULL et/ou rx_len 0 = pas de RX), rx_delay_s = instant de la première
 * arrivée sur l'axe ay->t (origine = reset), rx_interval_s = gap entre
 * arrivées (AY_UART_BYTE_S = 320 µs = cadence MIDI réelle ; 0 = burst,
 * tous les octets au même instant — vecteur overrun T9). on_tx = callback
 * par octet émis (NULL = TX muet mais TXBUSY simulé). L'UART est idle au
 * reset (RXRDY=0, TXBUSY=0).
 * Sans attache : $18 lu = 0, $19 = $00, écriture $18 droppée (idle Z2). */
void ay_uart_attach(AY *ay, const uint8_t *rx, size_t rx_len,
                    double rx_delay_s, double rx_interval_s,
                    AYTxFn on_tx, void *on_tx_ctx);

#ifdef __cplusplus
}
#endif

#endif /* AY_H */
