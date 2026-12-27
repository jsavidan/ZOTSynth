# Convention d'échantillonnage et de stimulus oracle — T1-T3

Réponse au point 2 de la demande MNS/S1b (INBOX
`2026-12-27-demande-stimulus-t1-t3.md`). Références code : `ay_advance`
(`ay.c`), `zx_ay_sync` (`spectrum.c`), sidecars JSON des dumps.

## 1. Base de temps

- `ay->t` : secondes (double), origine = reset. Mis à jour à chaque
  `ay_advance` appelé par `zx_ay_sync` **après chaque instruction Z80**
  (`spectrum.c`) — le temps du modèle est donc quantifié à la frontière
  d'instruction (4-23 T-states ≈ 1,1-6,6 µs à 3,5 MHz), pas cycle-exact
  intra-instruction.
- Ticks AY aux instants `k / fA` (k = 0, 1, 2, … ; `next_tick_time`
  part de 0), fA = 1 750 000 Hz (ADR-HORLOGE).
- Échantillons aux instants `n / fs` (`next_sample_time` part de 0),
  fs = 48 000 Hz (sidecars).

## 2. Ordre de traitement dans ay_advance (confirmé)

`ay_advance(dt)` traite les événements **par ordre temporel croissant**
jusqu'à `target = t + dt` :

```
boucle :
  si next_tick_time <= next_sample_time :        # tick prioritaire à temps égal
      ay_step_tick() ; next_tick_time += 1/fA
  sinon :
      émettre échantillon (ay_mix() de l'état courant) ; next_sample_time += 1/fs
```

- **À temps égal, le tick est traité EN PREMIER** (condition `<=`) :
  l'échantillon n émis à `t_n = n/fs` capture l'état **après tous les
  ticks AY d'instant ≤ t_n**. C'est bien la convention « état après tous
  les ticks de temps ≤ t_n » de la NOTE-R11 §4.3 — **confirmée**.
- L'échantillon 0 (t = 0) est émis après le tick 0 : état initial
  post-tick-0, avant toute écriture du programme Z80 (premières
  écritures à t ≥ ~6 µs).
- La valeur capturée est `ay_mix()` **recalculé depuis l'état courant**
  (somme des 3 `dac_amp`) — simplification (b) documentée en Z1 : le
  VHDL somme multiplexée par phases `cnt_div` avec un skew de quelques
  ticks entre canaux, invisible à fs << fA/4 (48 kHz << 437,5 kHz).

## 3. Comptage des échantillons — le sidecar fait foi

L'échantillon n est émis ssi `next_sample_time(n) <= ay->t` à la fin du
dernier `ay_advance` de la capture. `next_sample_time` est accumulé par
additions répétées de `1/fs` en double : à la frontière, la comparaison
peut trancher d'un échantillon selon la dérive floating-point.
**Conséquence mesurée** (déterministe, rejouabilité vérifiée) : le nombre
d'échantillons vaut `durée×fs/1000` **ou** `+1` selon les dumps :

| Dump | durée | samples (sidecar) | durée×fs/1000 |
|---|---|---|---|
| env_shape_00..15, noise_np16 | 100 ms | 4801 | 4800 |
| tone_tp0253 | 100 ms | **4800** | 4800 |
| tone_sweep | 150 ms | **7200** | 7200 |
| silence, tone_tp0064 | 50 ms | 2401 | 2400 |
| tone_tp0008 | 20 ms | 961 | 960 |
| tone_tp1000 | 200 ms | 9601 | 9600 |
| tone_tp4095 | 400 ms | 19201 | 19200 |

**Règle pour le banc VHDL : échantillonner `t_n = n/fs` pour
n = 0 .. samples-1 en lisant `samples` dans le sidecar du dump** — ne pas
déduire le compte de la durée. (Note R11 §4.3 indiquait « 100 ms → 4801 » :
vrai pour la plupart des dumps 100 ms, mais tone_tp0253 en compte 4800.)

## 4. Trace de stimulus — format et conversion

Fichiers `<name>.stim.csv` (CSV avec en-tête) :

```
t_s,op,reg,val
0.000006000,L,07,
0.000014286,W,07,3E
```

- `t_s` : `ay->t` au moment de l'accès, secondes flottantes (9 décimales),
  origine = reset. Conversion banc : cycle CLK 112 MHz = `round(t_s ×
  112e6)` ; tick AY = `round(t_s × 1.75e6)` (ce_psg = CLK/64).
- `op` : `L` = latch d'index (écriture port $FFFD, `reg` = index, colonne
  `val` vide) ; `W` = écriture donnée (port $BFFD, `reg` = latch courant,
  `val` = donnée) ; `R` = lecture (port $FFFD, `reg` = latch, `val` =
  valeur lue).
- Mapping vers le protocole bus du banc (NOTE-R11 §3, I_BC2='1') :
  `L` → BDIR/BC2/BC1 = `111` (address, I_DA = reg) ; `W` → `110`
  (write, I_DA = val) ; `R` → `011` (read). Maintenir les signaux stables
  autour d'un front CLK comme indiqué en NOTE-R11 §3.
- Les temps sont ceux du **modèle oracle** (quantification instruction,
  §1) — c'est ce qui garantit la cohérence avec les PCM oracle produits
  sur la même base de temps.
- La trace est un **observateur pur** : chaque replay vérifie que le PCM
  reste SHA256-identique à la référence commitée (contrôle intégré dans
  `scripts/run_stim_t1t3.sh`, 24/24 vérifiés).
