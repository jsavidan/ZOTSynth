/* ay.c -- AY-3-8912/YM2149 model for ZOTSynth (oracle SPA-8913, jalon Z1).
 * Voir ay.h pour le contrat de modèle (deux autorités : analogique = module
 * du core, fonctionnel = spec §6) et les simplifications documentées. */

#include "ay.h"
#include <stdlib.h>
#include <string.h>
#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

/* Table DAC 32 entrées verbatim de YM2149.vhd (p_op_mixer, case chan_amp).
 * amp 31..0 → FF D9 BA 9F 88 74 63 54 48 3D 34 2C 25 1F 1A 16
 *              13 10 0D 0B 09 08 07 06 05 04 03 03 02 02 01 00 */
const uint8_t ay_dac_table[32] = {
    0x00, 0x01, 0x02, 0x02, 0x03, 0x03, 0x04, 0x05,
    0x06, 0x07, 0x08, 0x09, 0x0B, 0x0D, 0x10, 0x13,
    0x16, 0x1A, 0x1F, 0x25, 0x2C, 0x34, 0x3D, 0x48,
    0x54, 0x63, 0x74, 0x88, 0x9F, 0xBA, 0xD9, 0xFF
};

AY *ay_create(double fa) {
    AY *ay = calloc(1, sizeof(AY));
    if (!ay) return NULL;
    ay->fa = (fa > 0) ? fa : AY_DEFAULT_FA;
    ay->index_mask = 0x0F;   /* Z1 : fidèle à addr(3 downto 0) du VHDL */
    ay->io_out_read_in = 1;  /* défaut du generic IO_OUT_READ_IN */
    ay_reset(ay);
    return ay;
}

void ay_destroy(AY *ay) {
    free(ay);
}

/* Recharge l'état initial de l'enveloppe depuis R13 (env_reset VHDL).
 * ATTACK (bit 2) = 0 → départ à 31 en descendant ; 1 → départ à 0 en montant. */
static void ay_env_restart(AY *ay) {
    if (ay->regs[13] & 0x04) {
        ay->env_vol = 0;
        ay->env_inc = 1;
    } else {
        ay->env_vol = 31;
        ay->env_inc = 0;
    }
    ay->env_hold = 0;
}

void ay_reset(AY *ay) {
    memset(ay->regs, 0, sizeof(ay->regs));
    ay->latch = 0;
    ay->t = 0;
    ay->next_tick_time = 0;
    ay->next_sample_time = 0;
    ay->sample_count = 0;
    ay->tick_count = 0;       /* Z12 : indexation des pas de tick (drapeau mixdump) */
    ay->cnt_div = 0;         /* init FPGA du VHDL (pas de reset sur p_divider) */
    ay->noise_div = 0;
    ay->ena_div = 0;
    ay->ena_div_noise = 0;
    memset(ay->tone_cnt, 0, sizeof(ay->tone_cnt));
    memset(ay->tone_op, 0, sizeof(ay->tone_op));  /* simplif. (c) */
    ay->noise_cnt = 0;
    ay->poly17 = 0;          /* simplif. (c) : le VHDL n'a pas de reset LFSR */
    ay->env_cnt = 0;
    ay->env_ena = 0;
    ay_env_restart(ay);      /* R13 = 0 après reset → vol 31, descente */

    /* SPA-8913 (Z2) : défauts de reset spec §2 */
    ay->spa_config = 0x00;       /* LP */
    ay->spa_cutoff = 127;
    ay->spa_resonance = 0;
    ay->spa_volume = 64;
    ay->clip = 0;
    ay->filt_ic1 = 0.0;
    ay->filt_ic2 = 0.0;
    ay->filt_coeffs_valid = 0;
    ay->filt_y = 0.0;

    /* UART MIDI (Z3) : idle au reset (spec §3bis : RXRDY=0, TXBUSY=0) */
    ay->rx_buf = 0;
    ay->rx_rdy = 0;
    ay->tx_end = 0.0;
    ay->rx_index = 0;
    ay->rx_next_time = ay->rx_delay;
    ay->rx_lost = 0;
}

void ay_set_spa_mode(AY *ay, int enabled) {
    ay->spa_enabled = enabled ? 1 : 0;
    ay->index_mask = ay->spa_enabled ? 0xFF : 0x0F;  /* ADR-NC2 : 8 bits en SPA */
}

/* --- Carte registres étendus SPA-8913 (Z2, spec §2-§3, conventions Q4) --- */

static void spa_reglog(AY *ay, int is_write, uint8_t index, uint8_t value) {
    if (ay->on_reg)
        ay->on_reg(ay->on_reg_ctx, ay->sample_count, is_write, index, value);
}

/* Événements UART dus à l'instant `now` (axe ay->t) : arrivées RX.
 * Appelé aux frontières de tick dans ay_advance. Pas d'événement de fin
 * TX : TXBUSY est calculée à la lecture de MSTATUS (t < tx_end).
 * Buffer RX 1 octet : un octet arrivant alors que RXRDY=1 est perdu
 * silencieusement (spec §3bis, pas de flag d'overrun en 0.1). */
static void uart_events(AY *ay, double now) {
    while (ay->rx_index < ay->rx_len && now >= ay->rx_next_time) {
        if (ay->rx_rdy) {
            ay->rx_lost++;
        } else {
            ay->rx_buf = ay->rx_data[ay->rx_index];
            ay->rx_rdy = 1;
        }
        ay->rx_index++;
        ay->rx_next_time += ay->rx_interval;  /* 0 en burst : tous dus */
    }
}

void ay_uart_attach(AY *ay, const uint8_t *rx, size_t rx_len,
                    double rx_delay_s, double rx_interval_s,
                    AYTxFn on_tx, void *on_tx_ctx) {
    ay->uart_attached = 1;
    ay->rx_data = rx;
    ay->rx_len = rx_len;
    ay->rx_delay = rx_delay_s;
    ay->rx_interval = rx_interval_s;
    ay->on_tx = on_tx;
    ay->on_tx_ctx = on_tx_ctx;
    ay->rx_index = 0;
    ay->rx_next_time = rx_delay_s;
    ay->rx_rdy = 0;
    ay->rx_buf = 0;
    ay->tx_end = 0.0;
    ay->rx_lost = 0;
}

static uint8_t spa_read(AY *ay, uint8_t index) {
    uint8_t v = 0;
    switch (index) {
    case 0x10: v = 0; break;                    /* CONFIG : W strict (Q4a) */
    case 0x11: v = 0; break;                    /* CUTOFF : W strict */
    case 0x12: v = 0; break;                    /* RESONANCE : W strict */
    case 0x13: v = 0; break;                    /* VOLUME : W strict */
    case 0x14: v = 0; break;                    /* réservé DRIVE : non câblé */
    case 0x15:                                   /* STATUS : bit0=0, bit1=CLIP sticky */
        v = ay->clip ? 0x02 : 0x00;
        ay->clip = 0;                           /* auto-effacé à la lecture (seul ce bit) */
        break;
    case 0x16: v = 0x89; break;                 /* ID (détection spec §3) */
    case 0x17: v = 0x01; break;                 /* REV */
    case 0x18:                                   /* MDATA : octet RX, efface RXRDY */
        if (ay->uart_attached) {
            v = ay->rx_buf;
            ay->rx_rdy = 0;
        } else {
            v = 0;                              /* UART idle Z2 */
        }
        break;
    case 0x19:                                   /* MSTATUS : bit0=RXRDY, bit1=TXBUSY */
        if (ay->uart_attached) {
            v = (uint8_t)((ay->rx_rdy ? 0x01 : 0x00) |
                          ((ay->t < ay->tx_end) ? 0x02 : 0x00));
        } else {
            v = 0x00;                           /* UART idle Z2 */
        }
        break;
    default:   v = 0; break;                    /* hors carte : lecture = 0 (spec §3) */
    }
    spa_reglog(ay, 0, index, v);
    return v;
}

static void spa_write(AY *ay, uint8_t index, uint8_t val) {
    switch (index) {
    case 0x10: ay->spa_config = val & 0x06; break;      /* bits réservés ignorés */
    case 0x11: if (val <= 127) ay->spa_cutoff = val; break;  /* >127 ignoré */
    case 0x12: ay->spa_resonance = val & 0x0F; break;   /* bits 7:4 masqués (Q4c) */
    case 0x13: if (val <= 127) ay->spa_volume = val; break;  /* >127 ignoré */
    case 0x14: break;                                 /* réservé : ignoré */
    case 0x15: case 0x16: case 0x17: case 0x19: break; /* R : ignorés */
    case 0x18:                                   /* MDATA : octet TX */
        if (ay->uart_attached && !(ay->t < ay->tx_end)) {
            /* émission démarrée : TXBUSY jusqu'à t + 320 µs (trame 10 bits
             * à 31250 bauds). Émission muette si pas de callback. */
            ay->tx_end = ay->t + AY_UART_BYTE_S;
            if (ay->on_tx)
                ay->on_tx(ay->on_tx_ctx, val, ay->t, ay->tx_end);
        }
        /* Sinon : UART idle Z2 (droppé) ou TXBUSY actif — spec §3bis :
         * « comportement indéfini » ; choix oracle documenté (NOTE-Z3) :
         * octet ignoré, l'accès reste tracé au reglog. */
        break;
    default: break;                                   /* hors carte : écriture ignorée (spec §3) */
    }
    spa_reglog(ay, 1, index, val);
}

/* --- Filtre SVF TPT (Z2, double ; cadence = 1 pas par tick AY, NOTE-Z2 §4bis) --- */

/* Checkpoint CLIP (Q2 acté) : double strictement au-delà des rails Q2.30.
 * Convention de bord : cas à ±1 LSB Q2.30 du rail = ambigus, documentés. */
static void clip_check(AY *ay, double v) {
    if (v > AY_Q30_RAIL_MAX || v < AY_Q30_RAIL_MIN)
        ay->clip = 1;
}

static void spa_update_coeffs(AY *ay) {
    if (ay->filt_coeffs_valid &&
        ay->filt_cutoff == ay->spa_cutoff &&
        ay->filt_resonance == ay->spa_resonance)
        return;
    /* Mappings AT2150A §5.2/§5.3 repris par SPA §6bis ; fs = fA (cadence
     * filtre = tick AY, NOTE-Z2 §4bis, ADR-HORLOGE action 3). */
    double fc = 40.0 * pow(300.0, (double)ay->spa_cutoff / 127.0);
    double Q  = 0.5 + 3.5 * (double)ay->spa_resonance / 15.0;
    double k  = 1.0 / Q;
    double g  = tan(M_PI * fc / ay->fa);
    double a1 = 1.0 / (1.0 + g * (g + k));
    ay->filt_a1 = a1;
    ay->filt_a2 = g * a1;
    ay->filt_a3 = g * ay->filt_a2;
    ay->filt_k  = k;
    ay->filt_cutoff = ay->spa_cutoff;
    ay->filt_resonance = ay->spa_resonance;
    ay->filt_coeffs_valid = 1;
}

/* Un pas TPT par tick AY (cadence fA). Entrée : mix courant << 20 en réel
 * Q2.30 (x = mix/1024, rail ±4). Sortie post-gain stockée dans filt_y.
 * Sémantique d'exécution miroir du modèle STonSynth (checkpoints CLIP),
 * mais SANS clamp : l'oracle double voit tout, CLIP signale seulement. */
static void spa_filter_tick(AY *ay) {
    spa_update_coeffs(ay);

    double x = (double)ay_mix(ay) / AY_FILT_SCALE;   /* mix << 20 en réel */

    double v3 = x - ay->filt_ic2;
    clip_check(ay, v3);

    double p1 = ay->filt_a1 * ay->filt_ic1;
    double p2 = ay->filt_a2 * v3;
    clip_check(ay, p1);
    clip_check(ay, p2);
    double v1 = p1 + p2;
    clip_check(ay, v1);

    double p3 = ay->filt_a2 * ay->filt_ic1;
    double p4 = ay->filt_a3 * v3;
    clip_check(ay, p3);
    clip_check(ay, p4);
    double v2 = ay->filt_ic2 + p3 + p4;
    clip_check(ay, v2);

    double ic1_new = 2.0 * v1 - ay->filt_ic1;
    double ic2_new = 2.0 * v2 - ay->filt_ic2;
    clip_check(ay, ic1_new);
    clip_check(ay, ic2_new);

    /* Sortie selon MODE (bits 2:1 de CONFIG) ; MODE=3 → LP (Q4b, ligne
     * AT2150A « défaut du switch »). */
    uint8_t mode = (ay->spa_config >> 1) & 0x03;
    double y;
    if (mode == 1) {                 /* BP */
        y = v1;
    } else if (mode == 2) {          /* HP : y = x - k·v1 - v2 */
        double pk = ay->filt_k * v1;
        clip_check(ay, pk);
        y = x - pk - v2;
        clip_check(ay, y);
    } else {                         /* LP (mode 0 et 3) */
        y = v2;
    }

    /* VOLUME post-filtre (gain v/64, capture atomique au tick) */
    double yg = y * ((double)ay->spa_volume / 64.0);
    clip_check(ay, yg);

    ay->filt_ic1 = ic1_new;
    ay->filt_ic2 = ic2_new;
    ay->filt_y = yg;
}

int32_t ay_filt_output(AY *ay) {
    if (!ay->spa_enabled) return 0;
    /* Q1 acté : y_int = floor(y_réel * 1024) (décalage arithmétique =
     * floor, ligne AT2150A), clampé à la plage s16 d'export. Les rails
     * Q2.30 (±4) correspondent à ±4096 : jamais atteints en s16. */
    double yi = floor(ay->filt_y * AY_FILT_SCALE);
    if (yi > 32767.0) yi = 32767.0;
    if (yi < -32768.0) yi = -32768.0;
    return (int32_t)yi;
}

void ay_set_sample_rate(AY *ay, double fs, AYSampleFn fn, void *ctx) {
    ay->sample_rate = (fs > 0) ? fs : 0;
    ay->on_sample = fn;
    ay->on_sample_ctx = ctx;
    ay->next_sample_time = ay->t;
}

void ay_latch(AY *ay, uint8_t val) {
    ay->latch = val;
    if (ay->on_bus)
        ay->on_bus(ay->on_bus_ctx, ay->t, 'L', val, 0);
}

void ay_write(AY *ay, uint8_t val) {
    if (ay->spa_enabled && ay->latch >= 0x10) {
        spa_write(ay, ay->latch, val);   /* registres étendus / hors carte */
        if (ay->on_bus)
            ay->on_bus(ay->on_bus_ctx, ay->t, 'W', ay->latch, val);
        return;
    }
    uint8_t idx = ay->latch & ay->index_mask;
    ay->regs[idx] = val;
    if (idx == 13)
        ay_env_restart(ay);  /* env_reset VHDL, appliqué immédiatement (a) */
    if (ay->on_bus)
        ay->on_bus(ay->on_bus_ctx, ay->t, 'W', ay->latch, val);
}

static uint8_t ay_read_inner(AY *ay) {
    if (ay->spa_enabled && ay->latch >= 0x10)
        return spa_read(ay, ay->latch);  /* registres étendus / hors carte */
    uint8_t idx = ay->latch & ay->index_mask;
    switch (idx) {
    case 0:  return ay->regs[0];
    case 1:  return ay->regs[1] & 0x0F;
    case 2:  return ay->regs[2];
    case 3:  return ay->regs[3] & 0x0F;
    case 4:  return ay->regs[4];
    case 5:  return ay->regs[5] & 0x0F;
    case 6:  return ay->regs[6] & 0x1F;
    case 7:  return ay->regs[7];
    case 8:  return ay->regs[8]  & 0x1F;
    case 9:  return ay->regs[9]  & 0x1F;
    case 10: return ay->regs[10] & 0x1F;
    case 11: return ay->regs[11];
    case 12: return ay->regs[12];
    case 13: return ay->regs[13] & 0x0F;
    case 14:
        /* p_rdata : input si R7 bit6 = 0 (port en entrée) ou
         * IO_OUT_READ_IN = 1 (défaut du module) ; sinon registre de sortie. */
        if (!(ay->regs[7] & 0x40) || ay->io_out_read_in)
            return ay->ioa_in;
        return ay->regs[14];
    case 15:
        if (!(ay->regs[7] & 0x80) || ay->io_out_read_in)
            return ay->iob_in;
        return ay->regs[15];
    }
    return 0;
}

uint8_t ay_read(AY *ay) {
    uint8_t v = ay_read_inner(ay);
    if (ay->on_bus)
        ay->on_bus(ay->on_bus_ctx, ay->t, 'R', ay->latch, v);
    return v;
}

/* Un tick ENA = un front clk_sys avec ENA=1 du VHDL. Tous les processus
 * lisent les valeurs AVANT le front (sémantique signaux VHDL) : on calcule
 * tout le next-state depuis l'état courant, puis on commit. */
void ay_step_tick(AY *ay) {
    uint8_t old_ena_div = ay->ena_div;
    uint8_t old_ena_div_noise = ay->ena_div_noise;
    uint8_t old_env_ena = ay->env_ena;
    uint8_t new_ena_div = 0, new_ena_div_noise = 0, new_env_ena = 0;

    /* p_divider (SEL=1 → recharge (not 1)&"111" = 7, soit /8) */
    if (ay->cnt_div == 0) {
        ay->cnt_div = 7;
        new_ena_div = 1;
        if (ay->noise_div) new_ena_div_noise = 1;  /* lit l'ANCIEN noise_div */
        ay->noise_div ^= 1;
    } else {
        ay->cnt_div--;
    }

    /* p_tone_gens : compte sur l'ANCIEN ena_div ; TP=0 traité comme 1 */
    if (old_ena_div) {
        for (int ch = 0; ch < 3; ch++) {
            uint16_t tp = ((uint16_t)(ay->regs[2 * ch + 1] & 0x0F) << 8) |
                          ay->regs[2 * ch];
            uint16_t comp = (tp == 0) ? 0 : (uint16_t)(tp - 1);
            if (ay->tone_cnt[ch] >= comp) {
                ay->tone_cnt[ch] = 0;
                ay->tone_op[ch] ^= 1;
            } else {
                ay->tone_cnt[ch]++;
            }
        }
    }

    /* p_noise_gen : décale le LFSR sur l'ANCIEN ena_div_noise ; NP=0 comme 1.
     * Feedback : poly17(0) ^ poly17(2) ^ (poly17 == 0), sortie = bit 0. */
    if (old_ena_div_noise) {
        uint8_t np = ay->regs[6] & 0x1F;
        uint8_t comp = (np == 0) ? 0 : (uint8_t)(np - 1);
        if (ay->noise_cnt >= comp) {
            ay->noise_cnt = 0;
            uint32_t fb = (ay->poly17 & 1) ^ ((ay->poly17 >> 2) & 1) ^
                          (ay->poly17 == 0 ? 1u : 0u);
            ay->poly17 = (fb << 16) | (ay->poly17 >> 1);
        } else {
            ay->noise_cnt++;
        }
    }

    /* p_envelope_freq : compte sur l'ANCIEN ena_div ; EP=0 traité comme 1 */
    if (old_ena_div) {
        uint16_t ep = ((uint16_t)ay->regs[12] << 8) | ay->regs[11];
        uint16_t comp = (ep == 0) ? 0 : (uint16_t)(ep - 1);
        if (ay->env_cnt >= comp) {
            ay->env_cnt = 0;
            new_env_ena = 1;
        } else {
            ay->env_cnt++;
        }
    }

    /* p_envelope_shape : agit sur l'ANCIEN env_ena.
     * Sémantique fonctionnelle = spec §6 (autorité fonctionnelle) :
     * CONT=0 = course unique puis maintien au NIVEAU FINAL. Le module
     * (VHDL) utilise is_top pour la course montante CONT=0, ce qui wrappe
     * à 0 au lieu de maintenir à 31 (finding Z1, même bug que audio.c
     * AT2150A corrigé en C2 côté MSS) ; l'oracle utilise is_top_m1. */
    if (old_env_ena) {
        int is_bot    = (ay->env_vol == 0);
        int is_bot_p1 = (ay->env_vol == 1);
        int is_top_m1 = (ay->env_vol == 30);
        int is_top    = (ay->env_vol == 31);
        uint8_t old_vol = ay->env_vol;
        uint8_t old_inc = ay->env_inc;
        uint8_t old_hold = ay->env_hold;
        (void)old_vol;

        if (!old_hold)
            ay->env_vol = (uint8_t)((ay->env_vol + (old_inc ? 1 : 31)) & 31);

        int cont  = (ay->regs[13] >> 3) & 1;
        int alt    = (ay->regs[13] >> 1) & 1;
        int holdb  = ay->regs[13] & 1;

        if (!cont) {
            if (!old_inc) {
                if (is_bot_p1) ay->env_hold = 1;      /* tient à 0 (niveau final) */
            } else {
                if (is_top_m1) ay->env_hold = 1;      /* SPEC §6 : tient à 31 */
            }
        } else if (holdb) {
            if (!old_inc) {
                if (alt) { if (is_bot) ay->env_hold = 1; }
                else     { if (is_bot_p1) ay->env_hold = 1; }
            } else {
                if (alt) { if (is_top) ay->env_hold = 1; }
                else     { if (is_top_m1) ay->env_hold = 1; }
            }
        } else if (alt) {
            if (!old_inc) {
                if (is_bot_p1) ay->env_hold = 1;
                if (is_bot) { ay->env_hold = 0; ay->env_inc = 1; }
            } else {
                if (is_top_m1) ay->env_hold = 1;
                if (is_top) { ay->env_hold = 0; ay->env_inc = 0; }
            }
        }
        /* cont=1, hold=0, alt=0 : course libre, wrap mod 32 (formes 8/12) */
    }

    ay->ena_div = new_ena_div;
    ay->ena_div_noise = new_ena_div_noise;
    ay->env_ena = new_env_ena;

    /* Mode SPA (Z2) : un pas de filtre SVF TPT par tick AY (cadence fA,
     * NOTE-Z2 §4bis). Hors SPA : aucun effet (bit-identique Z1). */
    if (ay->spa_enabled)
        spa_filter_tick(ay);

    /* Z12 : hook fin de tick (activé uniquement par ZOTSYNTH_MIXDUMP côté
     * aydump). Appelé APRÈS la mise à jour AY et après spa_filter_tick :
     * le mix passé est exactement l'entrée x du pas de filtre k (même
     * état post-update, ay_mix pur). Sans callback : simple incrément
     * entier, aucun effet sur les sorties (bit-identique). */
    if (ay->on_tick)
        ay->on_tick(ay->on_tick_ctx, ay->tick_count, ay_mix(ay));
    ay->tick_count++;
}

uint16_t ay_mix(AY *ay) {
    /* p_chan_mixer + p_op_mixer + mixage linéaire mono (MIXER_VOLTABLE=0,
     * I_STEREO=0) : mix = dac_amp(A) + dac_amp(B) + dac_amp(C), 0..765.
     * Simplification (b) : calculé depuis l'état courant à chaque appel. */
    uint16_t mix = 0;
    uint8_t noise_op = ay->poly17 & 1;
    for (int ch = 0; ch < 3; ch++) {
        uint8_t tone_dis  = (ay->regs[7] >> ch) & 1;
        uint8_t noise_dis = (ay->regs[7] >> (3 + ch)) & 1;
        int mixed = (tone_dis || ay->tone_op[ch]) && (noise_dis || noise_op);
        uint8_t amp = 0;
        if (mixed) {
            uint8_t vol = ay->regs[8 + ch] & 0x1F;
            if (vol & 0x10) {
                amp = ay->env_vol;                 /* mode enveloppe */
            } else {
                uint8_t v = vol & 0x0F;
                amp = (v == 0) ? 0 : (uint8_t)(v * 2 + 1); /* niveau 31 env = 15 ton */
            }
        }
        mix = (uint16_t)(mix + ay_dac_table[amp]);
    }
    return mix;
}

void ay_advance(AY *ay, double dt) {
    if (dt <= 0) return;
    double target = ay->t + dt;
    double tick_period = 1.0 / ay->fa;
    double sample_period = (ay->sample_rate > 0) ? 1.0 / ay->sample_rate : 0;

    for (;;) {
        double next_tick = ay->next_tick_time;
        double next_sample = (ay->sample_rate > 0) ? ay->next_sample_time
                                                   : target + 1;
        if (next_tick > target && next_sample > target)
            break;
        if (next_tick <= next_sample) {
            if (next_tick > target) break;
            if (ay->uart_attached)
                uart_events(ay, ay->next_tick_time);
            ay_step_tick(ay);
            ay->next_tick_time += tick_period;
        } else {
            if (next_sample > target) break;
            if (ay->on_sample)
                ay->on_sample(ay->on_sample_ctx, ay_mix(ay));
            if (ay->spa_enabled && ay->on_sample_filt)
                ay->on_sample_filt(ay->on_sample_filt_ctx, ay_filt_output(ay));
            ay->sample_count++;
            ay->next_sample_time += sample_period;
        }
    }
    ay->t = target;
}
