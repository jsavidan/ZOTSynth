/* aydump.c -- outil de dump PCM de référence AY (ZOTSynth, jalon Z1).
 *
 * Exécute un programme Z80 (octets assemblés à la main, script texte) sur
 * la machine 48K+AY émulée, capture le mix mono AY échantillon par
 * échantillon à fs, et exporte :
 *   <outdir>/<name>.pcm   échantillons u16le = entiers mixeur exacts
 *                          (somme des 3 dac_amp, 0..765) — SEULE convention
 *                          d'export du projet (arbitrage Q4, 27/12/2026)
 *   <outdir>/<name>.json  sidecar obligatoire : fA, fs, durée, nb
 *                          échantillons, SHA256 du .pcm, script + SHA256,
 *                          commande, date UTC, commit du fork.
 *
 * Usage : aydump <script.txt> <outdir>
 * Le commit du fork est lu dans l'environnement ZOTSYNTH_COMMIT (rempli
 * par scripts/run_dumps.sh) ; « unknown » si absent.
 *
 * Format du script (lignes « cle valeur », # = commentaire) :
 *   name <nom>            (obligatoire)
 *   load <addr>           adresse de chargement (0x4000-0xFFFF, défaut 0x8000)
 *   hex <octets...>       programme Z80 (octets hex, obligatoire)
 *   duration_ms <ms>      durée de capture (défaut 100)
 *   fa <hz>               horloge AY (défaut AY_DEFAULT_FA = 1750000, ADR-HORLOGE)
 *   fs <hz>               fréquence d'échantillonnage (défaut 48000)
 *   desc <texte>          description libre
 *
 * Libc seule. */

#include "ay.h"
#include "spectrum.h"
#include "sha256.h"
#include "rom.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MAX_HEX 65536   /* Z13 : player+mus Phantasie III (~18 Ko) */
#define MAX_NAME 128
#define MAX_DESC 512

typedef struct {
    uint16_t *data;
    size_t count, cap;
} SampleBuf;

typedef struct {
    int32_t *data;
    size_t count, cap;
} FiltBuf;

static void on_sample(void *ctx, uint16_t mix) {
    SampleBuf *b = (SampleBuf *)ctx;
    if (b->count == b->cap) {
        b->cap = b->cap ? b->cap * 2 : 8192;
        b->data = realloc(b->data, b->cap * sizeof(uint16_t));
        if (!b->data) { fprintf(stderr, "aydump: out of memory\n"); exit(1); }
    }
    b->data[b->count++] = mix;
}

static void on_sample_filt(void *ctx, int32_t y) {
    FiltBuf *b = (FiltBuf *)ctx;
    if (b->count == b->cap) {
        b->cap = b->cap ? b->cap * 2 : 8192;
        b->data = realloc(b->data, b->cap * sizeof(int32_t));
        if (!b->data) { fprintf(stderr, "aydump: out of memory\n"); exit(1); }
    }
    b->data[b->count++] = y;
}

/* Z12 : dump du mix AY par tick (drapeau ZOTSYNTH_MIXDUMP=<chemin>).
 * u16le, une valeur par pas de tick AY (tick 0 = premier pas de filtre,
 * t=0) ; mix = ay_mix() post-update = entrée x exacte du pas k. */
static FILE *g_xin = NULL;
static int g_mixdump = 0;
typedef struct {
    uint64_t sample_idx;   /* index reglog (échantillons 48 kHz émis) */
    uint8_t index, value;
    uint64_t tick_effect;  /* premier pas de filtre voyant l'écriture */
} XinWrite;
static XinWrite *g_xw = NULL;
static size_t g_xw_n = 0, g_xw_cap = 0;

static void on_tick_xin(void *ctx, uint64_t tick_index, uint16_t mix) {
    (void)ctx; (void)tick_index;
    if (g_xin) {
        uint8_t lo = (uint8_t)(mix & 0xFF);
        uint8_t hi = (uint8_t)(mix >> 8);
        fwrite(&lo, 1, 1, g_xin);
        fwrite(&hi, 1, 1, g_xin);
    }
}

/* Reglog (Z2) : trace des accès registres étendus/hors carte, indexée par
 * le nombre d'échantillons déjà émis. Écrit au fil de l'eau dans le fichier
 * <name>.reglog (CSV : sample,op,reg,value). */
static FILE *g_reglog = NULL;
static void on_reg(void *ctx, uint64_t sample_idx, int is_write,
                   uint8_t index, uint8_t value) {
    if (g_reglog)
        fprintf(g_reglog, "%llu,%c,%02X,%02X\n",
                (unsigned long long)sample_idx, is_write ? 'W' : 'R',
                index, value);
    /* Z12 (drapeau ZOTSYNTH_MIXDUMP) : ctx = AY* ; enregistre le tick
     * d'effet exact de chaque écriture SPA (index du premier pas de
     * filtre qui verra la nouvelle valeur = tick_count à l'instant de
     * l'écriture). Sans mixdump : ctx ignoré, sortie reglog inchangée. */
    if (g_mixdump && ctx && is_write) {
        AY *ay = (AY *)ctx;
        if (g_xw_n == g_xw_cap) {
            g_xw_cap = g_xw_cap ? g_xw_cap * 2 : 64;
            g_xw = realloc(g_xw, g_xw_cap * sizeof(XinWrite));
            if (!g_xw) { fprintf(stderr, "aydump: out of memory\n"); exit(1); }
        }
        g_xw[g_xw_n].sample_idx = sample_idx;
        g_xw[g_xw_n].index = index;
        g_xw[g_xw_n].value = value;
        g_xw[g_xw_n].tick_effect = ay->tick_count;
        g_xw_n++;
    }
}

/* UART MIDI (Z3) : configuration issue des clés de script rxfile/txfile/
 * rxdelay_ms/rxgap_us (arbitrage Q2 NOTE-Z3 : octets bruts + clés script ;
 * rxgap_us = 0 → burst, tous les octets au même instant). */
typedef struct {
    char rxfile[1024];
    char txfile[1024];
    double rxdelay_ms;
    double rxgap_us;      /* défaut 320 (cadence MIDI réelle) ; 0 = burst */
    int present;          /* au moins une clé UART présente */
} UartCfg;

/* Memdump (Z5) : clés script « memdump <addr> <len> <fichier> » — dump
 * RAM binaire en fin de capture (preuve FIFO du pilote v2 : indices,
 * compteurs push/pop, ovf_cnt, isr_cnt). Plusieurs clés autorisées.
 * Sans clé : comportement inchangé (drapeau). */
#define MAX_MEMDUMPS 8
typedef struct {
    uint32_t addr;
    uint32_t len;
    char file[256];
} MemDump;
typedef struct {
    MemDump d[MAX_MEMDUMPS];
    int count;
} MemDumpCfg;

/* Callback TX (Z3) : écrit l'octet dans le fichier TX (octets bruts) et
 * une ligne dans le txlog CSV (sample,octet,t_debut_us,t_fin_us) — preuve
 * T8 du timing 31250 bauds / trame 10 bits. */
typedef struct {
    FILE *txfile;
    FILE *txlog;
    AY *ay;
    uint64_t tx_count;
} TxCtx;

static void on_tx_dump(void *ctx, uint8_t byte, double t_debut, double t_fin) {
    TxCtx *t = (TxCtx *)ctx;
    if (t->txfile) fputc(byte, t->txfile);
    if (t->txlog)
        fprintf(t->txlog, "%llu,%02X,%.3f,%.3f\n",
                (unsigned long long)t->ay->sample_count, byte,
                t_debut * 1e6, t_fin * 1e6);
    t->tx_count++;
}

/* Trace de stimulus bus (T1-T3, demande MNS/S1b INBOX 2026-12-27) :
 * chaque accès AY (latch $FFFD / écriture $BFFD / lecture $FFFD) avec le
 * temps du modèle oracle ay->t. CSV : t_s,op,reg,val — op L/W/R ; pour
 * L la colonne val est vide (l'index est dans reg). */
static FILE *g_stim = NULL;
static uint64_t g_stim_count = 0;
static void on_bus_stim(void *ctx, double t_s, char op, uint8_t reg,
                        uint8_t val) {
    (void)ctx;
    if (!g_stim) return;
    if (op == 'L')
        fprintf(g_stim, "%.9f,L,%02X,\n", t_s, reg);
    else
        fprintf(g_stim, "%.9f,%c,%02X,%02X\n", t_s, op, reg, val);
    g_stim_count++;
}

static int parse_script(const char *path, char *name, size_t namesz,
                        uint32_t *load_addr, uint8_t *hex, size_t *hexlen,
                        double *duration_ms, double *fa, double *fs,
                        char *desc, size_t descsz, int *spa,
                        UartCfg *uart, int *stim, double *cpu_hz,
                        char *replay, size_t replaysz, MemDumpCfg *md) {
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "aydump: cannot open %s\n", path); return -1; }
    /* Ligne large : les programmes déroulés (ex. tone_sweep) produisent des
     * lignes hex de plusieurs kilos-octets. */
    static char line[65536];
    *load_addr = 0x8000; *hexlen = 0; *duration_ms = 100;
    *fa = AY_DEFAULT_FA; *fs = 48000; *spa = 0;
    name[0] = '\0'; desc[0] = '\0';
    memset(uart, 0, sizeof(*uart));
    uart->rxgap_us = 320.0;   /* cadence MIDI réelle 31250 bauds */
    *stim = 0;
    *cpu_hz = 3500000.0;      /* défaut nominal (Z4) */
    md->count = 0;            /* memdumps (Z5) */
    replay[0] = '\0';
    while (fgets(line, sizeof(line), f)) {
        size_t linelen = strlen(line);
        if (linelen == sizeof(line) - 1 && line[linelen - 1] != '\n') {
            fprintf(stderr, "aydump: ligne trop longue dans %s\n", path);
            fclose(f);
            return -1;
        }
        char *p = line;
        while (*p == ' ' || *p == '\t') p++;
        if (*p == '#' || *p == '\n' || *p == '\0') continue;
        char key[64];
        char *val = p;
        /* isole la clé puis pointe val sur le reste de la ligne */
        while (*val && *val != ' ' && *val != '\t' && *val != '\n') val++;
        size_t keylen = (size_t)(val - p);
        if (keylen >= sizeof(key)) keylen = sizeof(key) - 1;
        memcpy(key, p, keylen);
        key[keylen] = '\0';
        while (*val == ' ' || *val == '\t') val++;
        val[strcspn(val, "\r\n")] = '\0';   /* retire le fin de ligne */
        if (strcmp(key, "name") == 0) {
            snprintf(name, namesz, "%s", val);
        } else if (strcmp(key, "load") == 0) {
            *load_addr = (uint32_t)strtoul(val, NULL, 0);
        } else if (strcmp(key, "hex") == 0) {
            char *tok = strtok(val, " \t\n");
            while (tok && *hexlen < MAX_HEX) {
                hex[(*hexlen)++] = (uint8_t)strtoul(tok, NULL, 16);
                tok = strtok(NULL, " \t\n");
            }
            if (tok) {
                fprintf(stderr, "aydump: trop d'octets hex (max %d)\n", MAX_HEX);
                fclose(f);
                return -1;
            }
        } else if (strcmp(key, "duration_ms") == 0) {
            *duration_ms = strtod(val, NULL);
        } else if (strcmp(key, "fa") == 0) {
            *fa = strtod(val, NULL);
        } else if (strcmp(key, "fs") == 0) {
            *fs = strtod(val, NULL);
        } else if (strcmp(key, "desc") == 0) {
            snprintf(desc, descsz, "%s", val);
        } else if (strcmp(key, "spa") == 0) {
            *spa = atoi(val) ? 1 : 0;
        } else if (strcmp(key, "rxfile") == 0) {
            snprintf(uart->rxfile, sizeof(uart->rxfile), "%s", val);
            uart->present = 1;
        } else if (strcmp(key, "txfile") == 0) {
            snprintf(uart->txfile, sizeof(uart->txfile), "%s", val);
            uart->present = 1;
        } else if (strcmp(key, "rxdelay_ms") == 0) {
            uart->rxdelay_ms = strtod(val, NULL);
            uart->present = 1;
        } else if (strcmp(key, "rxgap_us") == 0) {
            uart->rxgap_us = strtod(val, NULL);
            uart->present = 1;
        } else if (strcmp(key, "stim") == 0) {
            *stim = atoi(val) ? 1 : 0;
        } else if (strcmp(key, "cpu_hz") == 0) {
            *cpu_hz = strtod(val, NULL);
        } else if (strcmp(key, "replay") == 0) {
            snprintf(replay, replaysz, "%s", val);
        } else if (strcmp(key, "memdump") == 0) {
            /* memdump <addr> <len> <fichier> (Z5, preuve FIFO RAM) */
            if (md->count >= MAX_MEMDUMPS) {
                fprintf(stderr, "aydump: trop de clés memdump (max %d)\n",
                        MAX_MEMDUMPS);
                fclose(f);
                return -1;
            }
            char *tok = strtok(val, " \t");
            if (!tok) { fprintf(stderr, "aydump: memdump: addr requis\n");
                        fclose(f); return -1; }
            uint32_t addr = (uint32_t)strtoul(tok, NULL, 0);
            tok = strtok(NULL, " \t");
            if (!tok) { fprintf(stderr, "aydump: memdump: len requis\n");
                        fclose(f); return -1; }
            uint32_t len = (uint32_t)strtoul(tok, NULL, 0);
            tok = strtok(NULL, " \t");
            if (!tok) { fprintf(stderr, "aydump: memdump: fichier requis\n");
                        fclose(f); return -1; }
            if (len == 0 || addr < 0x4000 || addr + len > 0x10000) {
                fprintf(stderr, "aydump: memdump hors RAM 48K\n");
                fclose(f);
                return -1;
            }
            MemDump *d = &md->d[md->count++];
            d->addr = addr;
            d->len = len;
            snprintf(d->file, sizeof(d->file), "%s", tok);
        }
    }
    fclose(f);
    if (name[0] == '\0') {
        fprintf(stderr, "aydump: script %s incomplete (name requis)\n", path);
        return -1;
    }
    if (replay[0] == '\0' && *hexlen == 0) {
        fprintf(stderr, "aydump: script %s incomplete (hex ou replay requis)\n",
                path);
        return -1;
    }
    if (*hexlen > 0 &&
        (*load_addr < 0x4000 || *load_addr + *hexlen > 0x10000)) {
        fprintf(stderr, "aydump: load address out of RAM range\n");
        return -1;
    }
    return 0;
}

static void sha256_file(const char *path, char out_hex[65]) {
    FILE *f = fopen(path, "rb");
    if (!f) { snprintf(out_hex, 65, "unreadable"); return; }
    SHA256_CTX c; uint8_t buf[8192], dig[32];
    sha256_init(&c);
    size_t n;
    while ((n = fread(buf, 1, sizeof(buf), f)) > 0)
        sha256_update(&c, buf, n);
    fclose(f);
    sha256_final(&c, dig);
    sha256_hex(dig, out_hex);
}

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "usage: aydump <script.txt> <outdir>\n");
        return 2;
    }
    const char *script_path = argv[1];
    const char *outdir = argv[2];

    char name[MAX_NAME], desc[MAX_DESC];
    uint32_t load_addr; uint8_t hex[MAX_HEX]; size_t hexlen;
    double duration_ms, fa, fs;
    int spa = 0, stim = 0;
    double cpu_hz = 3500000.0;
    char replay[1024] = "";
    UartCfg uart;
    MemDumpCfg mdc;
    if (parse_script(script_path, name, sizeof(name), &load_addr, hex, &hexlen,
                     &duration_ms, &fa, &fs, desc, sizeof(desc), &spa,
                     &uart, &stim, &cpu_hz, replay, sizeof(replay), &mdc) != 0)
        return 1;
    if (getenv("ZOTSYNTH_STIM") && atoi(getenv("ZOTSYNTH_STIM")))
        stim = 1;   /* forçage environnement (replays traces T1-T3) */
    if (getenv("ZOTSYNTH_CPU_HZ"))
        cpu_hz = strtod(getenv("ZOTSYNTH_CPU_HZ"), NULL);   /* Z4 turbo */
    if (getenv("ZOTSYNTH_REPLAY"))
        snprintf(replay, sizeof(replay), "%s", getenv("ZOTSYNTH_REPLAY"));
    if (uart.present && !spa) {
        fprintf(stderr, "aydump: clés UART (rxfile/txfile/...) requièrent spa 1\n");
        return 1;
    }
    if (getenv("ZOTSYNTH_SPA") && atoi(getenv("ZOTSYNTH_SPA")))
        spa = 1;   /* forçage ligne de commande/environnement (replays) */

    /* Machine 48K + AY attaché (drapeau : sans attachement, ZOT strict). */
    static ZXSpectrum zx;
    zx_init(&zx, zx_spectrum_rom);
    if (cpu_hz != 3500000.0)
        zx_set_cpu_hz(&zx, cpu_hz);   /* Z4 turbo (défaut inchangé) */
    AY *ay = ay_create(fa);
    if (!ay) { fprintf(stderr, "aydump: ay_create failed\n"); return 1; }
    if (spa) ay_set_spa_mode(ay, 1);
    zx_attach_ay(&zx, ay);

    SampleBuf buf = {0};
    FiltBuf fbuf = {0};
    ay_set_sample_rate(ay, fs, on_sample, &buf);
    char reglog_path[1024] = "";
    if (spa) {
        ay->on_sample_filt = on_sample_filt;
        ay->on_sample_filt_ctx = &fbuf;
        ay->on_reg = on_reg;
        snprintf(reglog_path, sizeof(reglog_path), "%s/%s.reglog", outdir, name);
        g_reglog = fopen(reglog_path, "w");
        if (!g_reglog) { fprintf(stderr, "aydump: cannot write %s\n", reglog_path); return 1; }
    }

    /* Z12 : dump du mix AY par tick, derrière ZOTSYNTH_MIXDUMP=<chemin>
     * (absent → comportement strictement inchangé). on_reg_ctx = AY*
     * pour les ticks d'effet exacts des écritures SPA (le handler
     * n'utilise ctx que si g_mixdump ; reglog inchangé sinon). */
    ay->on_reg_ctx = ay;
    {
        const char *xd = getenv("ZOTSYNTH_MIXDUMP");
        if (xd && xd[0]) {
            g_mixdump = 1;
            g_xin = fopen(xd, "wb");
            if (!g_xin) { fprintf(stderr, "aydump: cannot write %s\n", xd); return 1; }
            ay->on_tick = on_tick_xin;
            ay->on_tick_ctx = NULL;
        }
    }

    /* UART MIDI simulé (Z3) : attache seulement si des clés UART sont
     * présentes — sinon comportement idle Z2 strict (bit-identique). */
    uint8_t *rx_data = NULL;
    size_t rx_len = 0;
    TxCtx txctx = {0};
    char txfile_path[1024] = "", txlog_path[1024] = "";
    if (uart.present) {
        if (uart.rxfile[0]) {
            FILE *rf = fopen(uart.rxfile, "rb");
            if (!rf) { fprintf(stderr, "aydump: cannot open %s\n", uart.rxfile); return 1; }
            fseek(rf, 0, SEEK_END);
            long sz = ftell(rf);
            fseek(rf, 0, SEEK_SET);
            if (sz > 0) {
                rx_data = malloc((size_t)sz);
                if (!rx_data || fread(rx_data, 1, (size_t)sz, rf) != (size_t)sz) {
                    fprintf(stderr, "aydump: cannot read %s\n", uart.rxfile);
                    return 1;
                }
                rx_len = (size_t)sz;
            }
            fclose(rf);
        }
        if (uart.txfile[0]) {
            snprintf(txfile_path, sizeof(txfile_path), "%s/%s",
                     outdir, strrchr(uart.txfile, '/') ? strrchr(uart.txfile, '/') + 1
                                                       : uart.txfile);
            txctx.txfile = fopen(txfile_path, "wb");
            if (!txctx.txfile) { fprintf(stderr, "aydump: cannot write %s\n", txfile_path); return 1; }
            snprintf(txlog_path, sizeof(txlog_path), "%s/%s.txlog", outdir, name);
            txctx.txlog = fopen(txlog_path, "w");
            if (!txctx.txlog) { fprintf(stderr, "aydump: cannot write %s\n", txlog_path); return 1; }
        }
        txctx.ay = ay;
        ay_uart_attach(ay, rx_data, rx_len, uart.rxdelay_ms / 1000.0,
                       uart.rxgap_us / 1e6, on_tx_dump, &txctx);
    }

    /* Trace de stimulus bus (T1-T3) : active dans les deux modes
     * (SPA et non-SPA) — observateur pur, ne modifie pas le modèle. */
    char stim_path[1024] = "";
    if (stim) {
        snprintf(stim_path, sizeof(stim_path), "%s/%s.stim.csv", outdir, name);
        g_stim = fopen(stim_path, "w");
        if (!g_stim) { fprintf(stderr, "aydump: cannot write %s\n", stim_path); return 1; }
        fprintf(g_stim, "t_s,op,reg,val\n");
        ay->on_bus = on_bus_stim;
        g_stim_count = 0;
    }

    /* Capture : deux modes (Z4).
     * - programme : charge le Z80 et tick la machine (cpu_hz paramétrable,
     *   défaut 3,5 MHz) ;
     * - replay : CPU parkée, la trace stim pilote l'AY directement aux
     *   temps ay->t de la trace ( fidele au banc unitaire MNS ). */
    uint64_t replay_reads = 0, replay_read_mismatches = 0;
    if (replay[0]) {
        FILE *rf = fopen(replay, "r");
        if (!rf) { fprintf(stderr, "aydump: cannot open %s\n", replay); return 1; }
        char line[256];
        double duration_s = duration_ms / 1000.0;
        if (!fgets(line, sizeof(line), rf)) { /* en-tête */
            fprintf(stderr, "aydump: %s vide\n", replay); return 1;
        }
        while (fgets(line, sizeof(line), rf)) {
            char op;
            unsigned reg, val = 0;
            double t;
            /* formats : "t,L,rr," (val vide) ou "t,W,rr,vv" / "t,R,rr,vv" */
            if (sscanf(line, "%lf,%c,%x,%x", &t, &op, &reg, &val) < 3)
                continue;
            if (t > ay->t)
                ay_advance(ay, t - ay->t);
            if (op == 'L') {
                ay_latch(ay, (uint8_t)reg);
            } else if (op == 'W') {
                ay_write(ay, (uint8_t)val);
            } else if (op == 'R') {
                uint8_t got = ay_read(ay);
                replay_reads++;
                if (got != (uint8_t)val)
                    replay_read_mismatches++;
            }
        }
        fclose(rf);
        if (ay->t < duration_s)
            ay_advance(ay, duration_s - ay->t);
    } else {
        /* Charge le programme Z80 en RAM et place PC/SP. Le programme
         * commence par DI (interruptions masquées : z80_interrupt les
         * ignore si iff1=0). */
        memcpy(&zx.memory[load_addr - 0x4000], hex, hexlen);
        zx.cpu.pc = (uint16_t)load_addr;
        zx.cpu.sp = 0xF000;

        /* Capture pendant duration_ms de temps RÉEL (T-states scalés
         * avec cpu_hz, Z4 turbo). */
        uint64_t start = (uint64_t)zx.frame_count * zx.tstates_per_frame +
                         zx.frame_tstates;
        uint64_t target = start +
            (uint64_t)(duration_ms * zx.cpu_hz / 1000.0);
        uint64_t guard_limit =
            (uint64_t)(500000000ULL * zx.cpu_hz / 3500000.0); /* Z13 : tune 58 s */
        uint64_t guard = 0;
        for (;;) {
            zx_tick(&zx, 0);
            uint64_t now = (uint64_t)zx.frame_count * zx.tstates_per_frame +
                           zx.frame_tstates;
            if (now >= target) break;
            if (++guard > guard_limit) {
                fprintf(stderr, "aydump: guard limit reached (programme bouclé ?)\n");
                ay_destroy(ay);
                return 1;
            }
        }
    }

    /* Écriture du .pcm (u16le) */
    char pcm_path[1024], json_path[1024];
    snprintf(pcm_path, sizeof(pcm_path), "%s/%s.pcm", outdir, name);
    snprintf(json_path, sizeof(json_path), "%s/%s.json", outdir, name);
    FILE *f = fopen(pcm_path, "wb");
    if (!f) { fprintf(stderr, "aydump: cannot write %s\n", pcm_path); return 1; }
    for (size_t i = 0; i < buf.count; i++) {
        uint8_t lo = (uint8_t)(buf.data[i] & 0xFF);
        uint8_t hi = (uint8_t)(buf.data[i] >> 8);
        fwrite(&lo, 1, 1, f);
        fwrite(&hi, 1, 1, f);
    }
    fclose(f);

    /* Export filtré (mode SPA, Z2) : <name>_filt.pcm en s16le signé
     * (Q1 acté : grille unités DAC/mix, y_int = floor(y_réel*1024)). */
    char filt_path[1024] = "";
    char filt_sha[65] = "";
    if (spa) {
        snprintf(filt_path, sizeof(filt_path), "%s/%s_filt.pcm", outdir, name);
        FILE *ff = fopen(filt_path, "wb");
        if (!ff) { fprintf(stderr, "aydump: cannot write %s\n", filt_path); return 1; }
        for (size_t i = 0; i < fbuf.count; i++) {
            int16_t v = (int16_t)fbuf.data[i];
            uint8_t lo = (uint8_t)(v & 0xFF);
            uint8_t hi = (uint8_t)((v >> 8) & 0xFF);
            fwrite(&lo, 1, 1, ff);
            fwrite(&hi, 1, 1, ff);
        }
        fclose(ff);
        sha256_file(filt_path, filt_sha);
        if (g_reglog) { fclose(g_reglog); g_reglog = NULL; }
    }

    if (txctx.txfile) fclose(txctx.txfile);
    if (txctx.txlog) fclose(txctx.txlog);
    if (g_stim) { fclose(g_stim); g_stim = NULL; }

    /* Memdumps RAM (Z5) : preuve FIFO du pilote v2 (indices, compteurs
     * push/pop, ovf_cnt, isr_cnt). Exécutés après la capture, état final. */
    char md_shas[MAX_MEMDUMPS][65];
    for (int i = 0; i < mdc.count; i++) {
        char md_path[1024];
        snprintf(md_path, sizeof(md_path), "%s/%s", outdir, mdc.d[i].file);
        FILE *mf = fopen(md_path, "wb");
        if (!mf) {
            fprintf(stderr, "aydump: cannot write %s\n", md_path);
            return 1;
        }
        /* zx.memory[0] = adresse 0x4000 (48K) ; bornes validées au parsing */
        fwrite(&zx.memory[mdc.d[i].addr - 0x4000], 1, mdc.d[i].len, mf);
        fclose(mf);
        sha256_file(md_path, md_shas[i]);
    }

    char pcm_sha[65], script_sha[65], reglog_sha[65] = "";
    sha256_file(pcm_path, pcm_sha);
    sha256_file(script_path, script_sha);
    if (spa && reglog_path[0]) sha256_file(reglog_path, reglog_sha);

    /* Sidecar JSON (champs minimaux exigés par l'arbitrage Q4) */
    const char *commit = getenv("ZOTSYNTH_COMMIT");
    if (!commit || !*commit) commit = "unknown";
    char date[64];
    time_t now_t = time(NULL);
    struct tm *tm_utc = gmtime(&now_t);   /* C standard (outil mono-thread) */
    strftime(date, sizeof(date), "%Y-%m-%dT%H:%M:%SZ", tm_utc);

    f = fopen(json_path, "w");
    if (!f) { fprintf(stderr, "aydump: cannot write %s\n", json_path); return 1; }
    fprintf(f, "{\n");
    fprintf(f, "  \"name\": \"%s\",\n", name);
    fprintf(f, "  \"desc\": \"%s\",\n", desc);
    fprintf(f, "  \"date_utc\": \"%s\",\n", date);
    fprintf(f, "  \"fa_hz\": %.1f,\n", fa);
    fprintf(f, "  \"fs_hz\": %.1f,\n", fs);
    fprintf(f, "  \"duration_ms\": %.1f,\n", duration_ms);
    fprintf(f, "  \"samples\": %zu,\n", buf.count);
    fprintf(f, "  \"format\": \"u16le mixer integers 0..765 (sum of 3 dac_amp)\",\n");
    fprintf(f, "  \"pcm_file\": \"%s.pcm\",\n", name);
    fprintf(f, "  \"pcm_sha256\": \"%s\",\n", pcm_sha);
    fprintf(f, "  \"script_file\": \"%s\",\n", script_path);
    fprintf(f, "  \"script_sha256\": \"%s\",\n", script_sha);
    fprintf(f, "  \"command\": \"");
    for (int i = 0; i < argc; i++) fprintf(f, "%s%s", i ? " " : "", argv[i]);
    fprintf(f, "\",\n");
    fprintf(f, "  \"fork_commit\": \"%s\",\n", commit);
    if (spa) {
        fprintf(f, "  \"spa\": true,\n");
        fprintf(f, "  \"fs_filter_hz\": %.1f,\n", fa);
        fprintf(f, "  \"fs_export_hz\": %.1f,\n", fs);
        fprintf(f, "  \"filt_file\": \"%s_filt.pcm\",\n", name);
        fprintf(f, "  \"filt_sha256\": \"%s\",\n", filt_sha);
        fprintf(f, "  \"filt_format\": \"s16le signed, grille unités DAC/mix (pleine échelle 3 canaux = 765), y_int = floor(y_réel*1024), scaling x=mix<<20 / y=y>>20 (Q1 acté)\",\n");
        fprintf(f, "  \"filt_samples\": %zu,\n", fbuf.count);
        fprintf(f, "  \"reglog_file\": \"%s.reglog\",\n", name);
        fprintf(f, "  \"reglog_sha256\": \"%s\",\n", reglog_sha);
        fprintf(f, "  \"clip_final\": %d,\n", ay->clip);
    } else {
        fprintf(f, "  \"spa\": false,\n");
    }
    fprintf(f, "  \"cpu_hz\": %.1f,\n", zx.cpu_hz);
    fprintf(f, "  \"tstates_per_frame\": %llu,\n",
            (unsigned long long)zx.tstates_per_frame);
    if (replay[0]) {
        fprintf(f, "  \"replay_file\": \"%s\",\n", replay);
        fprintf(f, "  \"replay_reads\": %llu,\n",
                (unsigned long long)replay_reads);
        fprintf(f, "  \"replay_read_mismatches\": %llu,\n",
                (unsigned long long)replay_read_mismatches);
    }
    if (stim) {
        char stim_sha[65] = "";
        sha256_file(stim_path, stim_sha);
        fprintf(f, "  \"stim_file\": \"%s.stim.csv\",\n", name);
        fprintf(f, "  \"stim_sha256\": \"%s\",\n", stim_sha);
        fprintf(f, "  \"stim_accesses\": %llu,\n",
                (unsigned long long)g_stim_count);
        fprintf(f, "  \"stim_format\": \"CSV t_s,op,reg,val ; op L=latch $FFFD (val vide), W=ecriture $BFFD, R=lecture $FFFD ; t_s = ay->t (secondes, origine reset, quantifie derniere synchro instruction)\",\n");
    }
    if (uart.present) {
        char rx_sha[65] = "", tx_sha[65] = "", txlog_sha[65] = "";
        if (uart.rxfile[0]) sha256_file(uart.rxfile, rx_sha);
        if (txfile_path[0]) sha256_file(txfile_path, tx_sha);
        if (txlog_path[0]) sha256_file(txlog_path, txlog_sha);
        fprintf(f, "  \"uart\": true,\n");
        fprintf(f, "  \"uart_baud\": 31250,\n");
        fprintf(f, "  \"rx_file\": \"%s\",\n", uart.rxfile);
        fprintf(f, "  \"rx_sha256\": \"%s\",\n", rx_sha);
        fprintf(f, "  \"rx_bytes\": %zu,\n", rx_len);
        fprintf(f, "  \"rx_delay_ms\": %.3f,\n", uart.rxdelay_ms);
        fprintf(f, "  \"rx_gap_us\": %.3f,\n", uart.rxgap_us);
        fprintf(f, "  \"rx_lost\": %llu,\n", (unsigned long long)ay->rx_lost);
        fprintf(f, "  \"tx_file\": \"%s\",\n",
                txfile_path[0] ? strrchr(txfile_path, '/') + 1 : "");
        fprintf(f, "  \"tx_sha256\": \"%s\",\n", tx_sha);
        fprintf(f, "  \"tx_bytes\": %llu,\n", (unsigned long long)txctx.tx_count);
        fprintf(f, "  \"txlog_file\": \"%s.txlog\",\n", name);
        fprintf(f, "  \"txlog_sha256\": \"%s\",\n", txlog_sha);
    } else {
        fprintf(f, "  \"uart\": false,\n");
    }
    if (mdc.count > 0) {
        fprintf(f, "  \"memdumps\": [\n");
        for (int i = 0; i < mdc.count; i++) {
            fprintf(f, "    {\"file\": \"%s\", \"addr\": \"0x%04X\", \"len\": %u, \"sha256\": \"%s\"}%s\n",
                    mdc.d[i].file, mdc.d[i].addr, mdc.d[i].len, md_shas[i],
                    i + 1 < mdc.count ? "," : "");
        }
        fprintf(f, "  ],\n");
    }
    fprintf(f, "  \"generator\": \"aydump (ZOTSynth %s)\",\n",
            uart.present ? "Z3" : (spa ? "Z2" : "Z1"));
    fprintf(f, "  \"model\": \"YM2149 du core MiST (analogique) + spec SPA-8913 §6 (fonctionnel, formes 4-7 maintenues à 31)%s\"\n",
            spa ? " + chaîne SVF TPT double (Z2, cadence fA, CLIP checkpoints rails Q2.30)" : "");
    fprintf(f, "}\n");
    fclose(f);

    /* Z12 : sidecar du dump mix par tick (drapeau ZOTSYNTH_MIXDUMP). */
    if (g_mixdump) {
        char xin_sha[65] = "";
        if (g_xin) { fclose(g_xin); g_xin = NULL; }
        {
            const char *xd = getenv("ZOTSYNTH_MIXDUMP");
            if (xd && xd[0]) sha256_file(xd, xin_sha);
        }
        char xjson_path[1024];
        snprintf(xjson_path, sizeof(xjson_path), "%s/%s_xin.json", outdir, name);
        FILE *xf = fopen(xjson_path, "w");
        if (!xf) { fprintf(stderr, "aydump: cannot write %s\n", xjson_path); return 1; }
        fprintf(xf, "{\n");
        fprintf(xf, "  \"name\": \"%s\",\n", name);
        fprintf(xf, "  \"desc\": \"%s\",\n", desc);
        fprintf(xf, "  \"date_utc\": \"%s\",\n", date);
        fprintf(xf, "  \"fa_hz\": %.1f,\n", fa);
        fprintf(xf, "  \"ticks\": %llu,\n", (unsigned long long)ay->tick_count);
        fprintf(xf, "  \"xin_file\": \"%s\",\n",
                strrchr(getenv("ZOTSYNTH_MIXDUMP"), '/')
                    ? strrchr(getenv("ZOTSYNTH_MIXDUMP"), '/') + 1
                    : getenv("ZOTSYNTH_MIXDUMP"));
        fprintf(xf, "  \"xin_sha256\": \"%s\",\n", xin_sha);
        fprintf(xf, "  \"xin_format\": \"u16le, une valeur par tick AY (mix 0..765, somme des 3 dac_amp), tick 0 = premier pas de filtre a t=0, tick k a t=k/fa_hz\",\n");
        fprintf(xf, "  \"phase_capture_mix\": \"le pas de filtre k consomme xin[k] = mix de l'etat AY APRES la k-ieme mise a jour de tick (ay_step_tick met a jour l'etat puis spa_filter_tick lit ay_mix de cet etat post-update ; le dump enregistre cette meme valeur en fin de tick)\",\n");
        fprintf(xf, "  \"phase_effet_ecriture_spa\": \"une ecriture SPA ($10/$11/$12/$13) appliquee pendant l'instruction CPU couvrant [t0,t1] prend effet a ay->t=t0 (fin de l'instruction precedente) ; le premier pas de filtre la voyant est le tick d'effet = tick_count a l'instant de l'ecriture (fourni par entree dans spa_writes) = floor(t0*fa)+1\",\n");
        fprintf(xf, "  \"decimation_export\": \"meme convention que *_pcm / *_filt.pcm (Z1/Z2) : valeur tenue au dernier tick AY <= t_j, t_j = j/fs_hz ; ratio fa/fs = 875/24\",\n");
        fprintf(xf, "  \"reglog_note\": \"la 1ere colonne du .reglog est ay->sample_count (echantillons export 48 kHz emis), PAS le tick AY 1,75 MHz ; utiliser spa_writes[].tick_effect pour piloter les parametres par tick AY\",\n");
        fprintf(xf, "  \"spa_writes\": [\n");
        for (size_t i = 0; i < g_xw_n; i++) {
            fprintf(xf, "    {\"reglog_sample\": %llu, \"reg\": \"%02X\", \"val\": \"%02X\", \"tick_effect\": %llu}%s\n",
                    (unsigned long long)g_xw[i].sample_idx,
                    g_xw[i].index, g_xw[i].value,
                    (unsigned long long)g_xw[i].tick_effect,
                    i + 1 < g_xw_n ? "," : "");
        }
        fprintf(xf, "  ],\n");
        fprintf(xf, "  \"command\": \"");
        for (int i = 0; i < argc; i++) fprintf(xf, "%s%s", i ? " " : "", argv[i]);
        fprintf(xf, "\",\n");
        fprintf(xf, "  \"fork_commit\": \"%s\",\n", commit);
        fprintf(xf, "  \"generator\": \"aydump (ZOTSynth Z12, drapeau ZOTSYNTH_MIXDUMP)\"\n");
        fprintf(xf, "}\n");
        fclose(xf);
        free(g_xw); g_xw = NULL; g_xw_n = g_xw_cap = 0;
        printf("aydump: %s xin ticks=%llu xin_sha256=%s\n", name,
               (unsigned long long)ay->tick_count, xin_sha);
    }

    printf("aydump: %s samples=%zu pcm_sha256=%s%s%s\n", name, buf.count, pcm_sha,
           spa ? " filt_sha256=" : "", spa ? filt_sha : "");

    free(buf.data);
    free(fbuf.data);
    free(rx_data);
    ay_destroy(ay);
    return 0;
}
