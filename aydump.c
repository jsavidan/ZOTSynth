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

#define MAX_HEX 8192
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

/* Reglog (Z2) : trace des accès registres étendus/hors carte, indexée par
 * le nombre d'échantillons déjà émis. Écrit au fil de l'eau dans le fichier
 * <name>.reglog (CSV : sample,op,reg,value). */
static FILE *g_reglog = NULL;
static void on_reg(void *ctx, uint64_t sample_idx, int is_write,
                   uint8_t index, uint8_t value) {
    (void)ctx;
    if (g_reglog)
        fprintf(g_reglog, "%llu,%c,%02X,%02X\n",
                (unsigned long long)sample_idx, is_write ? 'W' : 'R',
                index, value);
}

static int parse_script(const char *path, char *name, size_t namesz,
                        uint32_t *load_addr, uint8_t *hex, size_t *hexlen,
                        double *duration_ms, double *fa, double *fs,
                        char *desc, size_t descsz, int *spa) {
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "aydump: cannot open %s\n", path); return -1; }
    /* Ligne large : les programmes déroulés (ex. tone_sweep) produisent des
     * lignes hex de plusieurs kilos-octets. */
    static char line[65536];
    *load_addr = 0x8000; *hexlen = 0; *duration_ms = 100;
    *fa = AY_DEFAULT_FA; *fs = 48000; *spa = 0;
    name[0] = '\0'; desc[0] = '\0';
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
        }
    }
    fclose(f);
    if (name[0] == '\0' || *hexlen == 0) {
        fprintf(stderr, "aydump: script %s incomplete (name/hex requis)\n", path);
        return -1;
    }
    if (*load_addr < 0x4000 || *load_addr + *hexlen > 0x10000) {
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
    int spa = 0;
    if (parse_script(script_path, name, sizeof(name), &load_addr, hex, &hexlen,
                     &duration_ms, &fa, &fs, desc, sizeof(desc), &spa) != 0)
        return 1;
    if (getenv("ZOTSYNTH_SPA") && atoi(getenv("ZOTSYNTH_SPA")))
        spa = 1;   /* forçage ligne de commande/environnement (replays) */

    /* Machine 48K + AY attaché (drapeau : sans attachement, ZOT strict). */
    static ZXSpectrum zx;
    zx_init(&zx, zx_spectrum_rom);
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

    /* Charge le programme Z80 en RAM et place PC/SP. Le programme commence
     * par DI (interruptions masquées : z80_interrupt les ignore si iff1=0). */
    memcpy(&zx.memory[load_addr - 0x4000], hex, hexlen);
    zx.cpu.pc = (uint16_t)load_addr;
    zx.cpu.sp = 0xF000;

    /* Capture pendant duration_ms (temps machine en T-states à 3,5 MHz). */
    uint64_t start = (uint64_t)zx.frame_count * ZX_TSTATES_PER_FRAME +
                     zx.frame_tstates;
    uint64_t target = start + (uint64_t)(duration_ms * 3500.0);
    uint64_t guard = 0;
    for (;;) {
        zx_tick(&zx, 0);
        uint64_t now = (uint64_t)zx.frame_count * ZX_TSTATES_PER_FRAME +
                       zx.frame_tstates;
        if (now >= target) break;
        if (++guard > 200000000ULL) {
            fprintf(stderr, "aydump: guard limit reached (programme bouclé ?)\n");
            ay_destroy(ay);
            return 1;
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
    fprintf(f, "  \"generator\": \"aydump (ZOTSynth %s)\",\n", spa ? "Z2" : "Z1");
    fprintf(f, "  \"model\": \"YM2149 du core MiST (analogique) + spec SPA-8913 §6 (fonctionnel, formes 4-7 maintenues à 31)%s\"\n",
            spa ? " + chaîne SVF TPT double (Z2, cadence fA, CLIP checkpoints rails Q2.30)" : "");
    fprintf(f, "}\n");
    fclose(f);

    printf("aydump: %s samples=%zu pcm_sha256=%s%s%s\n", name, buf.count, pcm_sha,
           spa ? " filt_sha256=" : "", spa ? filt_sha : "");

    free(buf.data);
    free(fbuf.data);
    ay_destroy(ay);
    return 0;
}
