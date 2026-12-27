/* diag_lag1_oracle.c — harnais d'instrumentation ZOTSynth (diagnostic
 * LAG1, 27/12/2026). Rejoue le stim env_shape_00 en avancant TICK PAR
 * TICK (semantique ay_advance inchangee : memes evenements, meme ordre
 * temporel), journalise chaque pas d'enveloppe avec l'index de tick
 * exact (derive de next_tick_time), et collecte les echantillons pour
 * validation contre la reference commitée.
 *
 * Compile : cc -O2 -I. -o /tmp/diag_lag1_oracle /tmp/diag_lag1_oracle.c ay.c sha256.c -lm
 * Usage   : /tmp/diag_lag1_oracle <stim.csv> <ref.pcm> <duration_s>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#include "ay.h"

static uint16_t *samples = NULL;
static size_t nsamples = 0, capsamples = 0;

static void on_sample(void *ctx, uint16_t mix) {
    (void)ctx;
    if (nsamples >= capsamples) {
        capsamples = capsamples ? capsamples * 2 : 8192;
        samples = realloc(samples, capsamples * sizeof(uint16_t));
    }
    samples[nsamples++] = mix;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s stim.csv ref.pcm duration_s\n", argv[0]);
        return 2;
    }
    const char *stim_path = argv[1];
    const char *ref_path = argv[2];
    double duration_s = atof(argv[3]);

    AY *ay = ay_create(1750000.0);
    ay_set_sample_rate(ay, 48000.0, on_sample, NULL);

    FILE *rf = fopen(stim_path, "r");
    if (!rf) { perror("stim"); return 2; }
    char line[256];
    fgets(line, sizeof(line), rf); /* en-tete */

    typedef struct { double t; char op; unsigned reg, val; } Ev;
    Ev *evs = NULL; size_t nevs = 0, capevs = 0;
    while (fgets(line, sizeof(line), rf)) {
        char op; unsigned reg, val = 0; double t;
        if (sscanf(line, "%lf,%c,%x,%x", &t, &op, &reg, &val) < 3) continue;
        if (nevs >= capevs) {
            capevs = capevs ? capevs * 2 : 64;
            evs = realloc(evs, capevs * sizeof(Ev));
        }
        evs[nevs].t = t; evs[nevs].op = op;
        evs[nevs].reg = reg; evs[nevs].val = val; nevs++;
    }
    fclose(rf);

    const double EPS = 1e-15;   /* >> erreur float (~1e-22), << tick (5.7e-7) */
    size_t iev = 0;
    printf("# pas d'enveloppe (vol change) : tick, t_s, env_cnt_avant, vol old->new\n");
    while (ay->t < duration_s) {
        double next_ev = (iev < nevs) ? evs[iev].t : duration_s + 1.0;
        double target;
        int is_ev = 0;
        if (next_ev <= ay->next_tick_time) { target = next_ev; is_ev = 1; }
        else { target = ay->next_tick_time + EPS; }
        if (target > duration_s) target = duration_s;
        if (target > ay->t) {
            int vol_before = ay->env_vol;
            uint16_t ec_before = ay->env_cnt;
            ay_advance(ay, target - ay->t);
            if (!is_ev && ay->env_vol != vol_before) {
                long long last_tick = llround(ay->next_tick_time * ay->fa) - 1;
                printf("STEP tick=%lld t=%.9f env_cnt_avant=%u vol %d->%d\n",
                       last_tick, ay->t, ec_before, vol_before, ay->env_vol);
            }
        }
        if (is_ev && iev < nevs) {
            if (evs[iev].op == 'L') ay_latch(ay, (uint8_t)evs[iev].reg);
            else if (evs[iev].op == 'W') ay_write(ay, (uint8_t)evs[iev].val);
            else if (evs[iev].op == 'R') ay_read(ay);
            iev++;
        }
    }

    long long last_tick = llround(ay->next_tick_time * ay->fa) - 1;
    printf("# total dernier_tick=%lld samples=%zu t_final=%.9f\n",
           last_tick, nsamples, ay->t);

    FILE *f = fopen(ref_path, "rb");
    if (f) {
        fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
        size_t nref = (size_t)sz / 2;
        uint16_t *ref = malloc(nref * sizeof(uint16_t));
        if (fread(ref, 2, nref, f) != nref) { /* tronque */ }
        fclose(f);
        size_t n = nsamples < nref ? nsamples : nref;
        size_t diff = 0, first = (size_t)-1;
        for (size_t i = 0; i < n; i++)
            if (samples[i] != ref[i]) { diff++; if (first == (size_t)-1) first = i; }
        printf("# validation ref: nref=%zu nsamples=%zu diff_prefixe=%zu", nref,
               nsamples, diff);
        if (diff) printf(" (premier idx %zu: harnais=%u ref=%u)", first,
                         samples[first], ref[first]);
        printf("\n");
        free(ref);
    }
    return 0;
}
