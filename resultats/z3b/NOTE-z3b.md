# NOTE z3b — Traces de stimulus T1-T3 + dumps de transitions NC-1

- Session : z3b (branche `z3b`, empilée sur `z3` @ `50f1144`)
- Date : 27/12/2026
- Origine : demande MNS/S1b, INBOX
  `2026-12-27-demande-stimulus-t1-t3.md` (arbitrage Jérôme : option A —
  l'oracle exporte la trace, identité des stimulus garantie par
  construction). Réponse déposée dans la même INBOX.
- Références : NOTE-R11 MNS
  (`/Volumes/Fichiers 2/MNS/resultats/s1-nc1/NOTE-R11.md` §3/§4.2/§4.3).

## 1. Objet

1. Trace de stimulus horodatée pour chacun des 24 dumps de
   `resultats/z2/dumps-z1-regen/` (format `t_s,op,reg,val`, temps =
   `ay->t` du modèle oracle).
2. Confirmation documentée de la convention d'échantillonnage oracle.
3. Trois dumps de transitions NC-1 (retrigger course / retrigger hold /
   CONT=1 vs CONT=0) avec leurs traces.

## 2. Implémentation

- `ay.h`/`ay.c` : callback `on_bus` (`AYBusFn`) appelé dans `ay_latch`
  (op `L`), `ay_write` (op `W`) et `ay_read` (op `R`, wrapper
  `ay_read_inner`) avec `t_s = ay->t`. Observateur pur : aucun état
  modifié.
- `aydump.c` : clé de script `stim 1` + env `ZOTSYNTH_STIM` ; écrit
  `<name>.stim.csv` (en-tête `t_s,op,reg,val`, `%.9f` secondes) dans les
  deux modes (SPA et non-SPA) ; sidecar enrichi (`stim_file`,
  `stim_sha256`, `stim_accesses`, `stim_format`).
- `scripts/run_stim_t1t3.sh` : partie 1 = replay des 24 scripts Z1 avec
  `ZOTSYNTH_STIM=1`, **vérification SHA256 du PCM contre la référence
  commitée** (24/24 identiques), copie des traces dans
  `resultats/z2/dumps-z1-regen/stim/` + manifeste ; partie 2 = génération
  et exécution des 3 dumps de transitions dans `resultats/z3b/dumps/` +
  manifeste + analyse.
- `scripts/z3b/*.asm` : 3 programmes Z80 assemblés par `scripts/z80asm.py`
  (assembleur custom Z3) ; `scripts/gen_dump_scripts_t1t3.py` ;
  `scripts/analyze_stim_t1t3.py`.

## 3. Convention d'échantillonnage (point 2 de la demande)

Document complet : `resultats/z3b/convention-echantillonnage.md`.
L'essentiel :
- `ay_advance` traite ticks et échantillons par ordre temporel croissant,
  **tick prioritaire à temps égal** → l'échantillon à `t_n = n/fs`
  capture l'état **après tous les ticks AY d'instant ≤ t_n** (formulation
  NOTE-R11 §4.3 confirmée exacte).
- Valeur = `ay_mix()` recalculé depuis l'état courant (simplification (b)
  Z1).
- **Comptage** : émission de l'échantillon n ssi `next_sample_time(n) <=
  ay->t` final, avec accumulation en double → le compte vaut
  durée×fs/1000 **ou +1** selon les dumps (mesuré : tone_tp0253 100 ms →
  4800 ; env_shape_* 100 ms → 4801 ; tone_sweep 150 ms → 7200).
  **Le champ `samples` du sidecar fait foi** (n = 0..samples-1).
- Temps de stimulus quantifiés à la dernière synchro instruction Z80
  (`zx_ay_sync` après chaque instruction) : précision ≤ ~1 instruction
  (1,1-6,6 µs). Validation croisée MNS/S1b : 1er latch de env_shape_04 à
  6,000 µs = 21 T-states (DI 4 + LD BC 10 + LD A 7) — cohérent.

## 4. Grille de verdict et résultats (mesurés)

| # | Attendu | Résultat |
|---|---|---|
| S1 | 24 traces `.stim.csv` + manifeste, format `t_s,op,reg,val` | ✅ `resultats/z2/dumps-z1-regen/stim/` + `SHA256SUMS.txt` |
| S2 | PCM des replays **inchangés** (observateur pur) | ✅ 24/24 SHA256-identiques à la référence commitée (contrôle intégré au runner) |
| S3 | Convention d'échantillonnage documentée | ✅ `resultats/z3b/convention-echantillonnage.md` + réponse INBOX |
| S4 | 3 dumps de transitions avec traces + sidecars | ✅ `resultats/z3b/dumps/` (u16le + JSON + stim + manifeste) |
| S5 | retrigger_course : chute mi-course puis maintien 31 | ✅ chute 44→0 à 24,0 ms, nouvelle course, maintien 255 |
| S6 | retrigger_hold : plateau puis chute puis maintien | ✅ plateau 255, chute 255→0 à ~50 ms, maintien 255 |
| S7 | cont1_vs_cont0 : CONT=1 wraps, CONT=0 maintien | ✅ phase 1 ≥ 2 wraps, phase 2 sans wrap, maintien 255 |
| S8 | Analyses structurelles des traces (monotonie, pairing L→W/R) | ✅ 222/222 contrôles (`resultats/z3b/analyse_stim_t1t3.txt`) |
| S9 | Non-régression Z2/Z3 après modifs ay.c/aydump.c | ✅ manifestes Z2 (8+24) et Z3 (5) identiques à HEAD |
| S10 | make test + ZEXALL + rejouabilité | ✅ 158/158, 58, 78/78, 238/238, 100/100 asm ; ZEXALL byte-identique Z1 (`8a3ef15f…a46d`) ; manifestes stim stables en double exécution |

Note DAC : table logarithmique (dac_amp[20]=44, dac_amp[31]=255) —
amplitude des chutes de retrigger proportionnelle au niveau atteint ;
seuils d'analyse calibrés en conséquence (chute détectée : niveau ≥ 30 →
≤ 5, transitoire d'init de 2 ms exclu).

## 5. Constats MNS/S1b accusés réception (INBOX, 2e échange)

- Validation croisée du modèle temporel côté MNS (1er latch env_shape_04
  = 6,000 µs = 21 T-states) — aligné avec la documentation z3b.
- Constat annexe MNS : aucune contention ULA encourue par les programmes
  de dump (ports $FFFD/$BFFD impairs, code en 0x8000 hors plage
  contendue) — simplifie toute re-traduction.
- Chaîne de simulation MNS prête (`MNS/sim/s1-nc1/`) ; simulation lancée
  après la fin du build hardware s1-nc1 (règle VM).
