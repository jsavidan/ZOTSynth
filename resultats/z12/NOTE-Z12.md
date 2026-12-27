# NOTE-Z12 — Support S2 rejouage T5 : dumps du mix AY (x_in) par tick à 1,75 MHz (R1 + grille pré-enregistrée)

Session Z12, branche `z12` (créée depuis `z11` @ `cac0d34`). Rédigée
**avant implémentation** (règle projet R1/R11). Dérogation Jérôme 1 h
(28/12 ~00:40) : avancer sans micro-arbitrages ; dépôt INBOX inclus.

## 1. Faits cadrés (survey, lecture seule — 28/12 ~00:40)

**Demande** : thread INBOX MNS/S2
`2026-12-27-demande-stimulus-t5-xin-par-tick.md` (27/12 19:15, nouveau
thread dédié rejouage T5) : pour `spa_res_sweep_{lp,bp,hp}`, un dump du
mix AY `x_in` **par tick AY à 1,75 MHz** (mix ∈ [0,765], somme des 3
dac_amp) — leur datapath filtre à 1,75 MHz et le `.pcm` brut décimé
48 kHz perd l'information inter-samples ; ils ne veulent pas re-simuler
le YM2149 (variable supplémentaire). Format au choix oracle (texte
`tick mix` ou u16le). Sidecar demandé : fa_hz, nb ticks, SHA256 payload,
**conventions de phase** (capture du mix par le filtre ; prise d'effet
des écritures SPA $10/$11/$12), même décimation que `*_filt.pcm`.

**Code oracle (ay.c, spectrum.c, aydump.c) — conventions mesurées sur
source** :
- `ay_advance` traite dans l'ordre temporel les ticks AY
  (`ay_step_tick` aux temps t = k/fA, k 0-based, `next_tick_time` init
  à 0 → premier pas à t=0) et les samples d'export 48 kHz.
- `ay_step_tick` : mise à jour de l'état AY (diviseurs, tons, bruit,
  enveloppe — sémantique non-bloquante sur anciens enables), **puis en
  fin de tick** `spa_filter_tick` si SPA. `spa_filter_tick` lit
  `x = ay_mix(ay)/1024` — `ay_mix` calculé depuis l'état **post-update**
  du tick k. → **le pas de filtre k consomme le mix de l'état après la
  k-ième mise à jour AY**.
- `on_sample` (brut) / `on_sample_filt` (filtré) appellent
  `ay_mix()` / `ay_filt_output()` aux temps d'échantillon j/48000 →
  valeur tenue du **dernier tick AY ≤ t_j** (convention Z1/Z2 confirmée).
- `spectrum.c zx_tick` : `z80_step` (une écriture de port appelle
  `ay_write` **à ay->t = fin de l'instruction précédente**) **puis**
  `zx_ay_sync` avance l'AY des cycles de l'instruction. → une écriture
  SPA appliquée à t0 est vue par le **premier pas de filtre de temps
  > t0**, index = nombre de pas déjà exécutés (compteur entier exact).
- `spa_reglog` (ay.c:97) loggue **`ay->sample_count`** en 1ʳᵉ colonne :
  c'est le nombre d'**échantillons d'export 48 kHz** déjà émis, **PAS le
  tick AY 1,75 MHz** (vérifié sur `spa_res_sweep_lp.reglog` : écritures
  $12 espacées de 2977 → 62 ms à 48 kHz ✓, soit ≈108 500 ticks AY).
  **Conséquence pour S2** : le reglog existant ne doit pas être interprété
  comme des ticks AY (facteur fA/fs = 875/24 ≈ 36,458) ; les ticks
  d'effet exacts seront fournis dans le sidecar xin.
- `ay_create` = `calloc` → tout nouveau champ de struct AY est à zéro
  par construction ; `ay_reset` ne touche pas les callbacks.

## 2. Livrables et grille de verdict pré-enregistrée

**Livrable** : pour chacun des 3 vecteurs, ` <name>_xin.pcm` (u16le, une
valeur par tick AY, tick 0 = premier pas de filtre) + `<name>_xin.json`
(fa_hz, ticks, format, SHA256 payload, conventions de phase, décimation,
`spa_writes` avec **tick d'effet exact** de chaque écriture SPA,
commande, fork_commit) + manifeste SHA256. Tout derrière la variable
d'environnement **`ZOTSYNTH_MIXDUMP`** (absente → comportement
strictement inchangé). Format **u16le binaire** choisi (choix délégué à
l'oracle par S2) : 1 837 500 ticks ≈ 3,7 Mo/vecteur vs ~20 Mo en texte.

- **D1 non-régression défaut** : `make test` vert ; ZEXALL byte-identique
  au log z11 ; re-run des 3 scripts **sans** ZOTSYNTH_MIXDUMP →
  `.pcm`/`_filt.pcm`/`.reglog` SHA256 identiques aux sidecars existants.
- **D2 hook derrière drapeau** : avec ZOTSYNTH_MIXDUMP, re-run des 3
  scripts → `.pcm`/`_filt.pcm`/`.reglog` SHA256 **toujours identiques**
  aux références (le hook ne perturbe pas le calcul) + `_xin.pcm` produit.
- **D3 cohérence décimation** : décimer `_xin.pcm` (sample j = tick
  ⌊j×875/24⌋, valeur tenue dernier tick ≤ t_j) → **identique au `.pcm`
  brut de référence** (byte-identique ; tout écart mesuré et expliqué).
- **D4 sidecar complet** : `_xin.json` avec tous les champs ci-dessus,
  conventions de phase rédigées exactement (capture mix post-update =
  entrée du pas k ; effet écriture = tick_count à l'écriture, fourni par
  entrée dans `spa_writes`).
- **D5 spa_writes cohérents** : ticks d'effet strictement croissants ;
  sweeps : 16 écritures $12 espacées de ≈108 500 ticks (62 ms) ;
  écritures d'init $10/$11/$12 en tête.
- **D6 rejouabilité** : double run avec mixdump → SHA256 `_xin.pcm`
  identiques.
- **D7 manifests** : SHA256 sur payloads uniquement (`_xin.pcm`),
  jamais les sidecars JSON.

**Hors scope** : modification des scripts existants, régénération des
références Z2/Z11, tout changement de comportement par défaut, touche à
la VM MNS.

## 3. Résultats (28/12 ~19:35, exécution de la grille)

**Implémentation** : callback `on_tick` en fin de `ay_step_tick` (après
mise à jour AY et après `spa_filter_tick`) + compteur `tick_count`
(ay.h/ay.c) ; drapeau `ZOTSYNTH_MIXDUMP=<chemin>` dans aydump → dump
u16le une valeur par tick + sidecar `<name>_xin.json` (conventions de
phase, `spa_writes` avec tick d'effet exact = `tick_count` à l'écriture,
SHA256 payload). `on_reg_ctx = AY*` (handler inchangé sans mixdump).
Aucun changement de comportement par défaut.

**Grille — VERDICT GLOBAL : PASS** (`resultats/z12/verification_z12.txt`,
script `scripts/z12/verify_z12.py`) :
- **D1** sans drapeau : re-run des 3 scripts → `.pcm`/`_filt.pcm`/
  `.reglog` SHA256 **identiques** aux sidecars de référence (9/9
  payloads) ; ZEXALL **byte-identique** au log z11 (`8a3ef15f…a46d`,
  ligne `EXIT=0` de capture reproduite) ; `make test` vert
  (158/58/78/238/113, mêmes comptes qu'en Z11).
- **D2** avec drapeau : les mêmes 9 payloads restent **byte-identiques**
  aux références — le hook ne perturbe pas le calcul.
- **D3** décimation xin → brut : 50401 samples comparés par vecteur ;
  **5 écarts sur 2101 frontières exactes** (j multiple de 24 → t_j =
  k/fA pile), **tous mesurés et expliqués** : à ces 5 points la
  référence vaut `xin[k-1]` (l'accumulation flottante de la boucle
  d'événements oracle a émis le sample avant le tick) — écart ≤ 1 tick
  AY, couvert par la classe PHASE-DECIM. Partout ailleurs : identique.
- **D4** sidecars xin complets : ticks = **1 837 502** par vecteur,
  SHA256 payload vérifié, conventions de phase rédigées.
- **D5** `spa_writes` : 18 entrées par vecteur (init $10/$11/$12 puis
  $12 = 00..0F), ticks d'effet **strictement croissants** ; CONFIG $10 =
  00/02/04 selon LP/BP/HP (effet tick 141) ; 16 écritures $12 espacées
  de **108 529 ticks** (62,02 ms ✓ ≈ 108 500 pré-enregistré).
- **D6** rejouabilité : double run → SHA256 xin identiques
  (`2268f92a…f02e9` pour les 3 vecteurs — le mix AY est indépendant du
  mode de filtre, seul le sidecar diffère par le CONFIG).
- **D7** manifeste `resultats/z12/dumps/SHA256SUMS.txt` sur les 3
  payloads `_xin.pcm` uniquement.

**Livrables** (`resultats/z12/dumps/`, runner rejouable
`scripts/z12/run_dumps_z12.sh`) : `spa_res_sweep_{lp,bp,hp}_xin.pcm`
(u16le, 1 837 502 ticks, 3 675 004 octets chacun) + `_xin.json`
(sidecar) + `SHA256SUMS.txt`. Branche `z12`, commit code `a604490`.

**Point d'attention transmis à S2** : la 1ʳᵉ colonne du `.reglog`
existant est `ay->sample_count` (échantillons 48 kHz émis), **pas** le
tick AY 1,75 MHz (facteur 875/24 ≈ 36,458) — les ticks d'effet exacts
sont dans `spa_writes[].tick_effect` des sidecars xin.

## 4. Réponse INBOX déposée (dérogation Jérôme 1 h)

Thread S2 `2026-12-27-demande-stimulus-t5-xin-par-tick.md` — réponse
remplie (échange 2/2, thread clos après) : format u16le choisi, chemins
branche `z12` + SHA256, **correction reglog** (1ʳᵉ colonne =
sample_count 48 kHz, pas tick AY), conventions de phase exactes
(capture xin[k] = entrée du pas k ; effet écriture = tick_count fourni
dans spa_writes), décimation + les 5 écarts frontière expliqués,
point de phase datapath (+1 tick) rappelé, non-régression prouvée.
