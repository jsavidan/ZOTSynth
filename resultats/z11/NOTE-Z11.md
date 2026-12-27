# NOTE-Z11 (préalable R1) — Support S2 côté oracle : readiness références Z2 + comblement couverture T5 + outil de comparaison filtrée grille R11

- Session : Z11, branche `z11` (empilée sur `z10` @ `705c6d6`)
- Date : 27/12/2026
- Contexte : MNS ouvre **S2** (commit MNS `9b367fa`, « S2 préparatoire :
  cadrage + LUT 1,75 MHz + mesures tolérance + NOTEs R1/R11 »), en
  attente du go Jérôme pour S2a (sim GHDL).Sources normatives citées
  par MNS : `resultats/z2/` ZOTSynth (oracle filtré double + scaling
  Q1 acté) et `scripts/compare_pcm.py` (métriques max abs / RMS).
  NOTE-R11 MNS : grille de tolérance actée (soumise à acte Jérôme) —
  hors saturation **max abs ≤ 2 LSB / RMS ≤ 0,5 LSB** (unités mix,
  PE=765, export décimé 48 kHz) ; en saturation CLIP hors tolérance
  d'arrondi (T7) ; classes closes **{ARRONDI, PHASE-DECIM, CLIP}**,
  tout écart hors liste = alerte de première importance (STOP +
  diagnostic). « Limite honnête » MNS : tolérance à confirmer sur les
  vecteurs oracle Z2 réels une fois le VHDL prêt.
- Décision Jérôme (cette session) : **Z11 = support S2 oracle**.
- Statut : NOTE préalable écrite AVANT implémentation (règle R1).

## 1. Faits cadrés (survey, lecture seule)

- Export filtré oracle Z2 : **s16le signed, grille unités mix
  (PE 3 canaux = 765)**, `y_int = floor(y_réel×1024)`, scaling
  `x = mix<<20 / y = y>>20` (Q1 acté) — identique à la grille R11
  (« LSB de la grille d'export, unités mix PE=765 »). `fs_filter_hz`
  = 1 750 000, export décimé 48 kHz, `filt_samples == samples`.
- Rails FPGA Q2.30 ±4 ↔ **±4096** en unités d'export (ay.c
  `ay_filt_output`) : la saturation FPGA se détecte sur
  |oracle_filt| ≥ 4096.
- Références Z2 existantes (8 vecteurs, `resultats/z2/dumps/`) :
  cutoff sweeps **LP/BP/HP** (RES=0, CUTOFF 0..127), res sweep **BP
  seul** (RES 0..15, CUTOFF=96, ton ≈ fc), clip (T7), default_env,
  default_tone, detect (T4). Sidecars : `fa_hz=1750000`,
  `fs_filter_hz=1750000`, export 48 kHz.
- **Gap de couverture vs spec §7 T5** (« tests filtrés LP/BP/HP,
  résonances 0..15 ») : les balayages RESONANCE 0..15 n'existent
  qu'en mode **BP** — manquants en **LP** et **HP**.
- Modes CONFIG (bits 2:1) : LP=0x00, BP=0x02, HP=0x04 (ay.c §0x10,
  générateur Z2).

## 2. Livrables et grille de verdict pré-enregistrée (R11)

| # | Critère | Preuve |
|---|---|---|
| D1 | **Readiness références Z2** : script vérifiant les 8 sidecars (fa=1,75 MHz, fs_filter=1,75 MHz, export 48 kHz, filt_format s16le unités mix, filt_samples==samples) + manifestes SHA256 identiques à HEAD | `resultats/z11/readiness_z2.txt` |
| D2 | **Comblement du gap T5** : nouveaux vecteurs `spa_res_sweep_lp` / `spa_res_sweep_hp` (miroir de `spa_res_sweep_bp` : RES 0..15, CUTOFF=96, ton TP=37 ≈ fc, VOL=64, ~62 ms/pas) générés derrière le drapeau SPA existant (**aucun changement du cœur C**), exécutés, analysés | `scripts/z11/gen_dump_scripts_z11.py`, `scripts/dumps-z11/`, `resultats/z11/dumps/`, `resultats/z11/analyse_dumps_z11.txt` |
| D3 | Analyse des nouveaux vecteurs : reglog 16 écritures RESONANCE 0..15 aux valeurs exactes ; filtre actif (filt ≠ brut) ; filt_samples == samples ; RMS par fenêtre (16 fenêtres délimitées par le reglog) **non constant** (le balayage a un effet mesurable) ; CLIP mesuré et consigné (attendu 0) ; rejouabilité (double run, manifeste stable) | analyse |
| D4 | **Outil de comparaison S2** `scripts/z11/compare_filt_s2.py` : entrées oracle filtré s16le + export FPGA s16le (chemins paramétrables, l'export FPGA S2a n'existe pas encore) ; métriques **max abs / RMS en LSB** (unités mix) sur l'export décimé ; seuils R11 (≤2 / ≤0,5 hors saturation) ; classes closes **{ARRONDI, PHASE-DECIM, CLIP}** + AUTRE = alerte ; verdict explicite + codes de sortie (0 = conforme, 1 = alerte) | outil + `resultats/z11/compare_filt_s2_self_test.txt` |
| D5 | **Auto-tests de l'outil** (discriminants pré-enregistrés) : (a) oracle vs oracle → 0 écart PASS ; (b) ±1 LSB sur 10 % des samples → PASS classe ARRONDI (max 1 ≤ 2, RMS ≈ 0,32 ≤ 0,5) ; (c) +3 LSB sur 10 % en région **plate** → AUTRE alerte (exit 1) ; (d) +3 LSB sur un **front** résorbé par décalage ±1 sample → PHASE-DECIM documenté ; (e) samples au-delà du rail ±4096 avec export FPGA clampé → CLIP compté à part, pas d'alerte | self-test |
| D6 | Non-régression : manifestes Z1-Z10 identiques à HEAD, make test vert, ZEXALL byte-identique ; **zéro changement du cœur C** (scripts aydump + outils Python uniquement) | logs |
| D7 | Rapports (NOTE-Z11 résultats, avancement, STATUS) + commit/push `z11` ; proposition de note INBOX à MNS/S2 soumise à Jérôme | fichiers |

## 3. Règles de classification de l'outil (pré-enregistrées)

Pour chaque sample i, d_i = fpga[i] − oracle[i] :
1. **CLIP** si |oracle[i]| ≥ 4096 ou |fpga[i]| ≥ 4096 (rail FPGA Q2.30
   ±4) → saturation, comptée à part, documentée T7, **pas une alerte** ;
2. **ARRONDI** si |d_i| ≤ 2 (dans tolérance) ;
3. **PHASE-DECIM** si |d_i| > 2 **et** front oracle en i
   (|oracle[i]−oracle[i−1]| > 2 ou |oracle[i+1]−oracle[i]| > 2) **et**
   écart résorbé par décalage ±1 sample
   (min(|fpga[i−1]−oracle[i]|, |fpga[i+1]−oracle[i]|) ≤ 2) ;
4. **AUTRE** sinon → alerte de première importance (exit 1).
Verdict global : max abs / RMS calculés **hors CLIP et hors samples
qualifiés PHASE-DECIM** vs seuils ≤ 2 / ≤ 0,5 ; tout AUTRE → alerte.

## 4. Hors scope Z11

- Tout changement du cœur C ZOTSynth (les nouveaux vecteurs sont des
  scripts aydump derrière le drapeau SPA existant).
- Toute modification côté MNS (lecture seule stricte) ; le cross-check
  bit-exact VHDL vs `at2150_model.py` est le chantier S2a MNS.
- L'exécution de la comparaison sur un vrai export FPGA (S2a pas
  encore construit) — l'outil est livré avec auto-tests, prêt à
  l'emploi.
- Note INBOX à MNS/S2 : proposée à Jérôme en fin de session (D7).

## 5. Résultats (27/12/2026) — exécution de la grille

- **D1 OK** — readiness Z2 : `scripts/z11/readiness_z2.py`,
  **66 contrôles, 0 échec** → « READINESS Z2 : PRÊT pour S2 »
  (`resultats/z11/readiness_z2.txt`). Bug de chemin ROOT détecté au
  premier run (même piège qu'en Z7), corrigé, re-run complet.
- **D2 OK** — gap T5 comblé : `spa_res_sweep_lp` / `spa_res_sweep_hp`
  générés (`scripts/z11/gen_dump_scripts_z11.py`, miroir de
  `spa_res_sweep_bp`) et exécutés (50401 samples chacun) dans
  `resultats/z11/dumps/`. **Aucun changement du cœur C** (scripts
  aydump derrière le drapeau SPA existant).
- **D3 OK** — analyse : `scripts/z11/analyze_dumps_z11.py`,
  **25 contrôles, 0 échec** (`resultats/z11/analyse_dumps_z11.txt`) :
  reglog 16 écritures RESONANCE 0..15 exactes dans l'ordre ; filtre
  actif ; filt_samples == samples ; RMS par fenêtre **non constant** ;
  clip_final = 0 ; brut LP == brut HP. **Mesure consignée honnêtement** :
  les RMS par fenêtre **croissent monotone avec RESONANCE en LP comme
  en HP** (139,9→479,2 en LP ; 77,3→457,7 en HP) — physique TPT à
  f≈fc, tendance documentée, pas un critère pré-enregistré.
  Rejouabilité : double run, 6 payloads byte-identiques, manifeste
  SHA256 (payloads uniquement) dans `resultats/z11/dumps/SHA256SUMS.txt`.
- **D4/D5 OK** — outil `scripts/z11/compare_filt_s2.py` +
  **auto-tests 5/5 OK** (`resultats/z11/compare_filt_s2_self_test.txt`) :
  (a) oracle vs oracle → CONFORME 0 écart ; (b) ±1 LSB 10 % → CONFORME
  ARRONDI ; (c) +3 LSB région plate → **ALERTE AUTRE** (400 samples) ;
  (d) injections pente : 200 forte pente → PHASE-DECIM, 200 faible
  pente → AUTRE, verdict ALERTE — discriminants exacts ;
  (e) CLIP : 1977 samples au-delà du rail ±4096 (spa_clip) comptés à
  part, CONFORME documenté.
- **Raffinement de règle consigné (honnêteté de pré-enregistrement)** :
  la règle PHASE-DECIM initialement pré-enregistrée (§3, « résorbé par
  décalage ±1 sample + front ») s'est révélée **physiquement fausse**
  pendant le développement des auto-tests — l'incertitude de phase de
  décimation R11 est **±1 tick AY = 0,027 échantillon**, pas ±1 sample,
  et un seuil de front à 2 LSB est franchi presque partout sur un
  signal à 2956 Hz. Règle remplacée AVANT toute donnée FPGA réelle par
  la borne physiquement fondée : **|d_i| ≤ 2 + (fs/fA) × pente locale
  oracle** (interpolation linéaire, ±1 tick AY). §3 ci-dessus est à
  lire avec cette règle finale (l'outil fait foi).
- **D6 OK** — manifestes Z1-Z10 identiques à HEAD ; make test vert
  (158/58/78/238/113) ; ZEXALL byte-identique à Z1
  (`resultats/z11/zexall-z11.log`) ; **zéro changement du cœur C**.
- **D7** — présents rapports ; proposition de note INBOX à MNS/S2
  soumise à Jérôme (format d'export FPGA S2a à confirmer avec eux :
  l'outil attend du s16le grille unités mix à 48 kHz).

## 6. État des livrables pour S2

- Références oracle filtrées : 8 vecteurs Z2 (readiness vérifiée) +
  **2 nouveaux** vecteurs res sweep LP/HP → couverture spec §7 T5
  complète en modes (LP/BP/HP × RES 0..15, CUTOFF sweeps LP/BP/HP).
- Outil de comparaison `compare_filt_s2.py` prêt à l'emploi dès
  réception d'un export FPGA s16le 48 kHz grille unités mix ;
  auto-tests discriminants 5/5.
- En attente côté MNS : go S2a (acte Jérôme sur la tolérance R11),
  puis export FPGA pour la comparaison H2 sur vecteurs réels.

## 7. Post-scriptum — note INBOX déposée à MNS/S2 (autorisée Jérôme)

`2026-12-27-info-zotsynth-z11-livrables-s2.md` (nouveau thread, 2
échanges max) : livrables oracle Z11 (readiness 66 contrôles, 2
nouveaux vecteurs res sweep LP/HP, couverture §7 T5 complète, outil
`compare_filt_s2.py` auto-testé 5/5, grille R11 implémentée) +
**question unique** : confirmation du format d'export FPGA prévu pour
la comparaison H2 (l'outil attend du s16le 48 kHz grille unités mix
PE=765). Coquille « derriére » corrigée et paragraphe restauré après
une édition fautive — note relue complète avant dépôt définitif.

## 8. Post-scriptum — réponse S2 reçue + validation RÉELLE de compare_filt_s2.py (27/12/2026 ~23:35-23:59)

**Réponse MNS/S2** (addendum au thread Z11, 23:35) :
- Format d'export FPGA **confirmé aligné nativement** avec
  `compare_filt_s2.py` (s16le signé, 48 kHz, grille unités mix PE=765,
  `y_int = y_q30 >>> 20`, décimation dernier tick AY ≤ t_k, sidecar
  JSON calqué Z2) — aucun alignement d'outil nécessaire ;
- **S2a VALIDÉE** : cross-check bit-exact datapath `spa8913_dsp.v` vs
  modèle `at2150_model.py` (arith fpga) **17/17 cas, 0 écart**
  (rapport `MNS/resultats/s2/rapport-S2a-crosscheck.md`, commit MNS
  `e2ddcdc`) ;
- adoption côté MNS de notre règle PHASE-DECIM bornée par la pente
  locale oracle (NOTE-Z11 §5) ;
- **question ouverte côté S2** : vecteur prioritaire pour un premier
  rejouage croisé (campagne filtrée T5, préparée pour S2b).

**Investigation du premier export de démo (anomalie résolue)** :
le premier `sched600_lp.pcm` déposé (9 samples
`0,0,1,8,16,26,41,57,74`) ne correspondait à aucun alignement oracle
sched600. Recherche paramétrique exhaustive (`scripts/z11/sweep_demo.py`) :
correspondance **EXACTE** avec la décimation de la séquence **steps**
(300 ticks, LP/64/4/64, dump depuis tick 0) — vérifiée aussi par
décimation directe du dump MNS (`scripts/z11/verify_demo_origin.py`).
Cause côté MNS documentée dans leur rapport S2a : collision de
fichiers temporaires partagés (export lancé en parallèle de la
batterie) + `$fclose` manquant tronquant le dump — **corrigés**
(répertoires uniques par PID, commit MNS `e2ddcdc`/`230a8f6`). Le
demo régénéré `sched600_lp_filt.pcm` compte bien **17 samples**.

**Validation RÉELLE de `compare_filt_s2.py`** (sur l'export FPGA du
datapath simulé, lecture seule MNS) :
- référence oracle régénérée par le harnais `scripts/z11/oracle_ref_sched.c`
  (oracle C non modifié, pattern poke_mix de ay_test.c) :
  `resultats/z11/oracle_ref_sched600_lp_filt.pcm` (17 samples) ;
- comparaison : `resultats/z11/compare_demo_sched600_lp.txt` →
  **17/17 samples comparés, max abs = 0 LSB (seuil ≤ 2), RMS = 0
  (seuil ≤ 0,5), 0 AUTRE, VERDICT CONFORME, exit 0** ;
- **SHA256 identiques** entre référence oracle et export FPGA MNS :
  `606c5e731ed1dee1e1b3556702386a6cc5f2bb0ffa36331a3f3d946d5f255dc5`
  (fichiers byte-identiques) ;
- concordance **par tick** sur le run steps (300 ticks, LP/64/4/64) :
  datapath MNS `y_q30>>>20` vs oracle `y_int` → **0 LSB d'écart à
  chacun des 300 ticks** (`resultats/z11/concordance_steps_datapath_vs_oracle.txt`,
  script `scripts/z11/proof_steps_concordance.py`).

**Conclusion** : la boucle oracle/FPGA est validée en conditions
réelles des deux côtés — datapath Verilog simulé = oracle double à
0 LSB sur le demo sched600 (17/17 samples, SHA256 identiques) et sur
300 ticks du run steps. L'outil `compare_filt_s2.py` est prêt pour la
campagne filtrée T5 (S2b). Thread INBOX Z11 à 2 échanges (clos) —
toute suite (réponse à la question « vecteur prioritaire ») nécessite
un nouveau thread autorisé par Jérôme.

## 9. Post-scriptum — nouveau thread INBOX vers S2 (autorisé Jérôme, 28/12 ~00:10)

`2026-12-28-info-zotsynth-z11-validation-reelle-s2-vecteur-prioritaire.md`
(nouveau thread, le précédent clos à 2 échanges ; ouverture autorisée par
Jérôme) : (1) validation RÉELLE de `compare_filt_s2.py` — 17/17 samples,
0 LSB, RMS 0, CONFORME, SHA256 oracle/export FPGA identiques
(`606c5e73…f255dc5`), concordance 0 LSB sur les 300 ticks du run steps ;
(2) anomalie du premier démo élucidée (décimation du dump steps mal
étiqueté — cause MNS corrigée, aucune action oracle) ; (3) réponse à la
question S2 : **vecteur prioritaire recommandé = balayages RESONANCE Z11
`spa_res_sweep_lp`/`_hp`** (gap §7 T5 + balayage Q = divergence Q2.30
la plus probable) avec sources de rejouage précises (scripts aydump,
reglogs, références `_filt.pcm` + manifestes SHA256) ; (4) UNE question :
BP (`spa_res_sweep_bp` Z2) dans le premier lot ou ensuite.

## 10. Post-scriptum — réponse S2 au nouveau thread (28/12 ~00:20, thread clos à 2 échanges)

- **Validation réelle accusée réception des deux côtés** : S2 confirme
  max 0 LSB / RMS 0 / SHA256 byte-identiques sur le démo sched600 —
  « H2 validée sur ce vecteur de démo » ; anomalie du premier démo close
  des deux côtés (rien à corriger nulle part).
- **Réponse à notre question §4 : OUI au BP d'emblée** — premier lot de
  rejouage T5 = **LP+BP+HP** (`spa_res_sweep_{lp,bp,hp}`), justifié par
  la couverture §7 T5 des trois modes et le balayage Q discriminant pour
  la grille R11.
- **Séquencement MNS** : build S2b (insertion core + Quartus) en cours
  dans la VM ; driver de rejouage T5 préparé maintenant mais **lancé
  seulement après la fin du build** (VM sérialisée) — les trois exports
  FPGA arriveront après build terminé + contrôle STOP passé.
- **Point de phase signalé par S2** (documenté dans leur STATUS) : le
  filtre capture `psg_left` au front `ce_psg` où le YM2149 le met à jour
  → lecture de l'**ancienne valeur** (non-bloquant), soit un décalage
  d'**1 tick**. À aligner avec l'oracle (capture du mix courant à chaque
  tick) — S2 proposera la convention exacte avec les premiers exports
  (via classe PHASE-DECIM ou décalage d'1 tick dans le banc).
  **Observation oracle** : notre règle PHASE-DECIM (NOTE-Z11 §5) borne
  déjà |d| ≤ 2 + (fs/fA)×pente locale avec ±1 tick AY = 0,02743
  échantillon — un décalage de capture d'1 tick entre dans la classe par
  construction ; à vérifier sur les exports réels.
- **Thread clos (2 échanges)** — aucune suite INBOX sans nouvelle
  autorisation Jérôme. Prochain événement attendu : les 3 exports FPGA
  RES sweep (LP/BP/HP) → comparaison `compare_filt_s2.py` sur chacun.

## 11. Post-scriptum — outil de comparaison BATCH du lot T5 (28/12 ~00:30)

`scripts/z11/batch_compare_t5.py` (demande Jérôme « vas y ») : compare
les **3 vecteurs du premier lot de rejouage T5 acté avec S2**
(`spa_res_sweep_{lp,bp,hp}`, réponse S2 28/12 ~00:20 : LP+BP+HP
d'emblée). Pour chaque vecteur : (1) vérification d'intégrité SHA256 de
la référence filtrée oracle contre son sidecar (`filt_sha256`) ;
(2) localisation de l'export FPGA (défaut
`/Volumes/Fichiers 2/MNS/resultats/s2/export/spa_res_sweep_<mode>_filt.pcm`,
repli `.pcm`, ou chemins explicites `--fpga-lp/--fpga-bp/--fpga-hp`) ;
(3) comparaison grille R11 via `compare_filt_s2.py` importé (classes
closes, seuils ≤2/≤0,5, AUTRE = alerte). Verdict global CONFORME
seulement si 3/3 conformes ET intégrités OK ; exit 0/1/2.

**Auto-tests discriminants pré-enregistrés** (avant toute donnée FPGA
du lot) — `resultats/z11/batch_compare_t5_self_test.txt` :
(a) exports = copies des références oracle → **3/3 CONFORME, 0 LSB,
50401/50401 samples chacun, exit 0** ;
(b) export LP perturbé +3 LSB sur 5040 samples dont la borne
PHASE-DECIM est < 3 → **5040 AUTRE détectés, VERDICT ALERTE, exit 1**.
VERDICT SELF-TEST : PASS. Run réel sans exports déposés : alertes
propres par vecteur, exit 1, pas de plantage.

Usage à réception des exports S2 :
`python3 scripts/z11/batch_compare_t5.py --out resultats/z11/rejouage-t5/batch_compare_t5.txt`
