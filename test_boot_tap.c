/* test_boot_tap.c — Z13 E4 : boot end-to-end de resultats/z13/phantasie3.tap
 * sous la ROM 48K réelle, headless (aucun SDL).
 *
 * Scénario rejoué au clavier matrice (comme un utilisateur) :
 *   boot → écran copyright ; frappe J (mot-clé LOAD en mode K),
 *   SYM+P ×2 (guillemets), ENTER → la ROM charge le bloc PROGRAM
 *   (autostart ligne 10) qui enchaîne LOAD "" CODE (bloc CODE à $8000)
 *   puis RANDOMIZE USR 32768 → le player démarre et joue la musique.
 *
 * Vérifications (grille NOTE-Z13) :
 *   E4a écran de boot décodé (font ROM $3D00) contient « Sinclair » ;
 *   E4b la frappe produit bien LOAD "" à l'écran (mode K + guillemets) ;
 *   E4c le bloc CODE du .tap est présent tel quel en RAM à $8000 ;
 *   E4d le reglog SPA montre R $16 = $89 : init_all du player exécuté,
 *       donc USR 32768 a sauté à la bonne adresse (l'encodage du nombre
 *       dans la ligne BASIC tokenisée est validé par l'exécution) ;
 *   E4e des écritures bus AY (regs 0-13) affluent puis continuent
 *       (bloc d'init + musique) ;
 *   E4f PC dans la plage du player ;
 *   E4g SPACE → bascule filtre : W $10/$11/$12 au reglog (filtré puis
 *       retour défauts reset), deux bascules ;
 *   E4h border rouge (2) en filtré, blanc (7) en brut.
 *
 * Usage : ./test_boot_tap [chemin.tap]
 * Code de sortie 0 si toutes les vérifications passent, 1 sinon.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "spectrum.h"
#include "tzx.h"
#include "ay.h"
#include "rom.h"

/* --- traces AY/SPA en mémoire ------------------------------------------- */

#define MAX_REGLOG 8192
static int rl_n;
static struct { char op; uint8_t reg, val; } rl[MAX_REGLOG];

static void on_reg(void *ctx, uint64_t sample_idx, int is_write,
                   uint8_t index, uint8_t value) {
    (void)ctx; (void)sample_idx;
    if (rl_n < MAX_REGLOG) {
        rl[rl_n].op = is_write ? 'W' : 'R';
        rl[rl_n].reg = index;
        rl[rl_n].val = value;
        rl_n++;
    }
}

static uint64_t bus_w[256];      /* écritures bus AY par registre */
static uint64_t bus_total;

static void on_bus(void *ctx, double t_s, char op, uint8_t reg, uint8_t val) {
    (void)ctx; (void)t_s; (void)val;
    if (op == 'W') {
        bus_w[reg]++;
        bus_total++;
    }
}

/* --- avance machine (EAR alimenté pendant la lecture de bande) ----------- */

static ZXSpectrum *G_zx;
static TZXPlayer *G_tape;
static int G_tape_on;

static void run_frame(void) {
    if (G_tape_on && tzx_is_playing(G_tape)) {
        do {
            zx_set_ear(G_zx, tzx_update(G_tape, G_zx->cpu.clocks));
        } while (!zx_tick(G_zx, 0));
    } else {
        zx_frame(G_zx);
    }
}

static void run_frames(int n) {
    for (int i = 0; i < n; i++)
        run_frame();
}

static void key_tap(int row, int bit, int hold, int gap) {
    zx_key_down(G_zx, row, bit);
    run_frames(hold);
    zx_key_up(G_zx, row, bit);
    run_frames(gap);
}

/* --- décodage écran (display file + font ROM $3D00) ---------------------- */

static void decode_screen(ZXSpectrum *zx, char out[24][33]) {
    for (int cr = 0; cr < 24; cr++) {
        for (int cc = 0; cc < 32; cc++) {
            uint8_t bits[8];
            for (int l = 0; l < 8; l++) {
                int y = cr * 8 + l;
                uint16_t addr = (uint16_t)(0x4000 + ((y & 0xC0) << 5)
                                           + ((y & 0x07) << 8)
                                           + ((y & 0x38) << 2) + cc);
                bits[l] = zx->memory[addr - 0x4000];
            }
            char ch = '?';
            for (int c = 32; c < 128; c++) {
                int match = 1, inv = 1;
                for (int l = 0; l < 8; l++) {
                    uint8_t fnt = zx_spectrum_rom[0x3D00 + (c - 32) * 8 + l];
                    if (bits[l] != fnt) match = 0;
                    if (bits[l] != (uint8_t)~fnt) inv = 0;
                }
                if (match || inv) { ch = (char)c; break; }
            }
            out[cr][cc] = ch;
        }
        out[cr][32] = '\0';
    }
}

static void print_screen(ZXSpectrum *zx, const char *titre) {
    char scr[24][33];
    decode_screen(zx, scr);
    printf("--- écran : %s ---\n", titre);
    for (int r = 0; r < 24; r++)
        printf("|%s|\n", scr[r]);
}

static int screen_contains(ZXSpectrum *zx, const char *needle) {
    char scr[24][33];
    decode_screen(zx, scr);
    for (int r = 0; r < 24; r++)
        if (strstr(scr[r], needle))
            return 1;
    return 0;
}

/* --- programme ------------------------------------------------------------ */

#define ROW_J     6, 3   /* mode K : mot-clé LOAD */
#define ROW_SYM   7, 1
#define ROW_P     5, 0
#define ROW_ENTER 6, 0
#define ROW_SPACE 7, 0

int main(int argc, char **argv) {
    const char *path = argc > 1 ? argv[1] : "resultats/z13/phantasie3.tap";
    const char *player_path = "resultats/z13/player.bin";

    /* lire le .tap */
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); return 1; }
    fseek(f, 0, SEEK_END);
    long fsize = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *data = malloc((size_t)fsize);
    if (!data || fread(data, 1, (size_t)fsize, f) != (size_t)fsize) {
        fprintf(stderr, "lecture %s échouée\n", path);
        return 1;
    }
    fclose(f);

    /* parser les blocs TAP : [len16 LE][flag][payload][checksum] ×4
     *   bloc 0 : header PROGRAM, bloc 1 : BASIC, bloc 2 : header CODE,
     *   bloc 3 : data CODE (player+mus à $8000) */
    uint8_t *blk[8];
    int blk_len[8], nb = 0;
    long off = 0;
    while (off + 2 <= fsize && nb < 8) {
        int len = data[off] | (data[off + 1] << 8);
        if (off + 2 + len > fsize) break;
        blk[nb] = data + off + 2;      /* pointe sur le flag */
        blk_len[nb] = len;             /* flag + payload + checksum */
        nb++;
        off += 2 + len;
    }
    if (nb < 4) {
        fprintf(stderr, ".tap invalide : %d blocs (4 attendus)\n", nb);
        return 1;
    }
    /* payload = bloc + 1 (après le flag), longueur - 2 (flag + checksum) ;
     * header : type à +1, nom +2..+11, datalen +12..+13, param1 +14..+15 */
    uint8_t *code = blk[3] + 1;
    int code_len = blk_len[3] - 2;
    int load_addr = blk[2][14] | (blk[2][15] << 8);   /* param1 du header CODE */
    printf("tap : %d blocs, bloc CODE = %d octets à $%04X\n",
           nb, code_len, load_addr);

    /* taille du player (pour la borne haute du PC) */
    int player_size = code_len;
    FILE *pf = fopen(player_path, "rb");
    if (pf) {
        fseek(pf, 0, SEEK_END);
        player_size = (int)ftell(pf);
        fclose(pf);
    }

    /* machine : ROM 48K + AY (convention projet « 48K+AY », fa = 1,75 MHz) */
    ZXSpectrum *zx = calloc(1, sizeof(ZXSpectrum));
    zx_init(zx, zx_spectrum_rom);
    AY *ay = ay_create(1750000.0);
    if (!ay) { fprintf(stderr, "ay_create failed\n"); return 1; }
    ay_set_spa_mode(ay, 1);
    ay->on_reg = on_reg;
    ay->on_bus = on_bus;
    zx_attach_ay(zx, ay);

    TZXPlayer tape;
    memset(&tape, 0, sizeof(tape));
    if (tzx_load(&tape, data, (int)fsize) != 0) {
        fprintf(stderr, "tzx_load failed\n");
        return 1;
    }
    G_zx = zx; G_tape = &tape; G_tape_on = 0;

    int results[8] = {0};
    const char *names[8] = {
        "E4a boot ROM (écran Sinclair)",
        "E4b frappe LOAD \"\" à l'écran",
        "E4c bloc CODE en RAM à $8000",
        "E4d player démarré (R $16=$89)",
        "E4e musique : écritures bus AY",
        "E4f PC dans le player",
        "E4g SPACE bascule le filtre",
        "E4h border rouge/blanc",
    };

    /* --- phase A : boot ROM (attendre que le copyright soit à l'écran :
     * l'init ROM prend ~85 frames ici ; frapper avant serait perdu) --- */
    int boot_frames = 0;
    while (boot_frames < 400 && !screen_contains(zx, "Sinclair")) {
        run_frame();
        boot_frames++;
    }
    printf("boot : copyright à l'écran après %d frames\n", boot_frames);
    print_screen(zx, "boot");
    results[0] = screen_contains(zx, "Sinclair");
    run_frames(10);

    /* --- phase B : frappe LOAD "" --- */
    key_tap(ROW_J, 6, 6);
    for (int k = 0; k < 2; k++) {
        zx_key_down(zx, ROW_SYM);
        zx_key_down(zx, ROW_P);
        run_frames(6);
        zx_key_up(zx, ROW_SYM);
        zx_key_up(zx, ROW_P);
        run_frames(6);
    }
    print_screen(zx, "après frappe J + SYM-P ×2");
    results[1] = screen_contains(zx, "LOAD");

    /* --- phase C : bande + ENTER --- */
    tzx_play(&tape, zx->cpu.clocks);
    G_tape_on = 1;
    run_frames(10);
    key_tap(ROW_ENTER, 6, 6);

    /* --- phase D : chargement (jusqu'à 180 s de bande) --- */
    int frames = 0;
    while (frames < 9000 && tzx_is_playing(&tape)) {
        run_frame();
        frames++;
        if (frames % 1500 == 0) {
            printf("... chargement : frame %d\n", frames);
            print_screen(zx, "pendant chargement");
        }
    }
    printf("chargement terminé après %d frames (%.1f s machine)\n",
           frames, frames / 50.08);
    G_tape_on = 0;
    zx_set_ear(zx, 0);
    print_screen(zx, "fin de bande");

    /* laisser le player tourner */
    run_frames(200);

    /* --- vérifications post-boot --- */
    /* E4c : le bloc CODE est chargé à $8000. Les 23 derniers octets du
     * player sont des DONNÉES MUTABLES (ay_val..chan2, $820B-$8221 d'après
     * player_listing.txt) qui changent pendant l'exécution : on les exclut
     * de la comparaison. Le code et le .mus (lus seulement) doivent être
     * identiques au .tap. */
    int data_off = player_size - 23;
    int mism = 0, mism_out = 0;
    for (int i = 0; i < code_len; i++) {
        if (zx->memory[0x8000 - 0x4000 + i] != code[i]) {
            mism++;
            if (i < data_off || i >= player_size) {
                if (mism_out < 5)
                    printf("  divergence offset %d ($%04X) : tap=%02X ram=%02X\n",
                           i, 0x8000 + i, code[i], zx->memory[0x4000 + i]);
                mism_out++;
            }
        }
    }
    results[2] = (load_addr == 0x8000) && (mism_out == 0);
    printf("E4c : %d divergences RAM/.tap dont %d hors zone data player\n",
           mism, mism_out);

    int seen_id = 0;
    for (int i = 0; i < rl_n; i++)
        if (rl[i].op == 'R' && rl[i].reg == 0x16 && rl[i].val == 0x89)
            seen_id = 1;
    results[3] = seen_id;

    uint64_t ay_w = 0;
    for (int r = 0; r < 0x10; r++)
        ay_w += bus_w[r];
    uint64_t t0 = bus_total;
    run_frames(50);
    results[4] = (ay_w >= 14) && (bus_total > t0);
    printf("écritures bus AY regs 0-13 : %llu (total bus %llu → %llu en 50 frames)\n",
           (unsigned long long)ay_w, (unsigned long long)t0,
           (unsigned long long)bus_total);

    uint16_t pc = zx->cpu.pc;
    results[5] = (pc >= 0x8000 && pc < 0x8000 + player_size);
    printf("PC = $%04X (player $8000-$%04X)\n", pc, 0x8000 + player_size - 1);

    /* --- phase F : bascules SPACE --- */
    int rl_before = rl_n;
    key_tap(ROW_SPACE, 6, 6);
    run_frames(10);
    int border_filt = zx->border_color;
    int tog1 = 0;
    for (int i = rl_before; i < rl_n; i++)
        if (rl[i].op == 'W' && rl[i].reg == 0x11 && rl[i].val == 0x40)
            tog1 = 1;

    rl_before = rl_n;
    key_tap(ROW_SPACE, 6, 6);
    run_frames(10);
    int border_raw = zx->border_color;
    int tog2 = 0;
    for (int i = rl_before; i < rl_n; i++)
        if (rl[i].op == 'W' && rl[i].reg == 0x11 && rl[i].val == 0x7F)
            tog2 = 1;

    results[6] = tog1 && tog2;
    results[7] = (border_filt == 2 && border_raw == 7);
    printf("bascules : filtré(CUTOFF=$40)=%d brut(CUTOFF=$7F)=%d, "
           "border %d puis %d\n", tog1, tog2, border_filt, border_raw);

    print_screen(zx, "final");

    /* --- verdict --- */
    printf("\n");
    int all = 1;
    for (int i = 0; i < 8; i++) {
        printf("  %-34s : %s\n", names[i], results[i] ? "PASS" : "ECHEC");
        if (!results[i]) all = 0;
    }
    printf("VERDICT E4 : %s\n", all ? "PASS" : "ECHEC");

    /* dump du reglog SPA pour le rapport */
    printf("\nreglog SPA (%d entrées) :\n", rl_n);
    for (int i = 0; i < rl_n && i < 40; i++)
        printf("  %c $%02X = $%02X\n", rl[i].op, rl[i].reg, rl[i].val);
    if (rl_n > 40)
        printf("  ... (%d entrées au total)\n", rl_n);

    ay_destroy(ay);
    free(zx);
    free(data);
    return all ? 0 : 1;
}
