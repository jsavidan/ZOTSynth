# STATUS.md — ZOTSynth (ancre de contexte)

Dernière mise à jour : 28/12/2026 (session Z13, démo Phantasie III .tap).

## État vrai

- **Z0 FAIT** (branche `z0`, poussée) : fork cloné, build M1 OK, ZEXALL
  67/67. Commit amont figé `1cb85ab`.
- **Z1 FAIT** (branche `z1`, poussée) : AY minimal derrière drapeau,
  24 dumps de référence, ay_test 145/145, analyse 423/423, ZEXALL 67/67
  (log SHA256 identique à Z0). **Archives Z1 à fA = 1 773 450 Hz**
  (historique branche `z1`).
- **Z2 FAIT** (branche `z2`, poussée) : registres étendus $10-$19 +
  chaîne double mix → SVF TPT (1 pas/tick AY, fs=fA) → VOLUME + CLIP
  sticky, derrière drapeau mode SPA. ay_test **207/207** (62 tests Z2,
  coefficients validés contre modèle Python indépendant à 1e-12,
  séquences 600 ticks à 1e-9) ; 8 vecteurs Z2 (T4/T5/T7 + point de
  contrôle §5) dans `resultats/z2/dumps/` (brut u16le + filtré s16le +
  reglog + sidecar), analyse **111/111** ; non-régression W2 : **24/24
  PCM bruts SHA256-identiques** en mode SPA ; log ZEXALL **byte-identique
  à Z1** (`8a3ef15f…a46d`) ; rejouabilité prouvée (manifestes payload).
  Grille W1-W10 : 10/10 (NOTE-Z2 §8). Rapport : `avancement.md`
  session Z2.
- **ADR MNS/S1 appliqués (27/12/2026, via INBOX MNS)** :
  - **ADR-HORLOGE** : fA oracle = **1 750 000 Hz** — appliqué
    (`AY_DEFAULT_FA`), 24 dumps Z1 régénérés dans
    `resultats/z2/dumps-z1-regen/` (analyse 423/423, rejouabilité 24/24) ;
  - **ADR-NC2** : mode SPA à décodage index 8 bits (`index_mask` 0xFF) —
    implémenté ;
  - **ADR-NC3 / NC-1 / NC-4** : aucune action oracle (déjà conformes) ;
  - **ADR-SVF-comparaison-tolerance** (arbitrage Jérôme 27/12 17:00) :
    cadence filtre **1 pas TPT/tick AY validée** ; comparaison
    oracle/FPGA **après décimation avec tolérance** (option B) ;
    métriques max abs + RMS relatif fournies par
    `scripts/compare_pcm.py` ; grille chiffrée à acter dans la NOTE S2
    côté MNS. Accusé de réception déposé dans l'INBOX.
- Commit amont figé : `1cb85abbbd1b5e00d9e2b7c6c2ab87b3f8c11cf3`
  (branche `main` locale inchangée).
- **Z13 FAIT** (branche `z13`, poussée) : démo « Phantasie III » —
  player Z80 IM 2 (546 o) + image .tap (17 541 o) bootable OSD MiST,
  grille E1-E6 PASS dont **E4 boot end-to-end sous ROM 48K réelle 8/8**
  (`test_boot_tap.c`) ; bug encodage BASIC forme entière Spectrum
  corrigé (preuve oracle ROM) ; E2 bit-exact 10 805/10 805 écritures ;
  E5 make test + ZEXALL verts ; E6 SHA256 stables. Livrable à écouter :
  `resultats/z13/phantasie3.tap` (ESPACE = bascule filtre SPA-8913).
  Preuves : `resultats/z13/NOTE-Z13.md` §3.

- **Z3 FAIT** (branche `z3`, poussée) : UART MIDI simulée $18/$19
  (spec §3bis) + pilote Z80 prototype. Modèle : 320 µs/octet exact
  (10 bits/31250), TXBUSY pollable, RX buffer 1 octet à perte
  silencieuse (rx_lost sidecar), RXRDY effacé à la lecture $18, UART
  attaché seulement si clés rxfile/txfile (sinon idle Z2 bit-identique).
  Assembleur **custom Python** `scripts/z80asm.py` (arbitrage Jérôme :
  pasmo/sjasmplus indisponibles) + `scripts/test_z80asm.py` 100/100
  intégré à `make test`. Pilote `scripts/z3/pilote.asm` (148 octets) :
  détect ID=$89, init filtre, trame de démarrage, drain RX + écho TX,
  Note On → note→CUTOFF / vélocité→VOLUME. 5 vecteurs
  (`resultats/z3/dumps/`, analyse **80/80**) : T8 (émissions 320,000 µs
  exactes), T9 echo (6/6), T9 burst (2 perdus silencieusement, pas de
  flag), T9 rate (20 octets à 320 µs → 18 écholés/2 perdus : le driver
  polling-echo ne tient pas le full-duplex à cadence réelle), pilote
  (mapping prouvé au reglog). ay_test **238/238** (31 tests UART) ;
  ZEXALL byte-identique à Z1 ; non-régression X1/X2 : manifestes Z2
  identiques à HEAD ; rejouabilité prouvée. Grille X : 8/8 (NOTE-Z3 §8).

- **z3b FAIT** (branche `z3b`, poussée) : action INBOX MNS/S1b — traces
  de stimulus horodatées T1-T3 (24 `.stim.csv` dans
  `resultats/z2/dumps-z1-regen/stim/` + manifeste, format
  `t_s,op,reg,val`, `t_s` = ay->t, observateur pur vérifié 24/24 PCM
  identiques) + convention d'échantillonnage documentée
  (`resultats/z3b/convention-echantillonnage.md` : tick prioritaire à
  temps égal ; **comptage = durée×fs/1000 ou +1, le sidecar `samples`
  fait foi**) + 3 dumps de transitions NC-1 (`resultats/z3b/dumps/` :
  retrigger course/hold, CONT=1 vs CONT=0, analysés 222/222). Callback
  `on_bus` (ay.c) + clé `stim 1`/env `ZOTSYNTH_STIM` (aydump.c).
  Non-régression Z2/Z3 identique à HEAD ; ZEXALL byte-identique ;
  rejouabilité prouvée. NOTE : `resultats/z3b/NOTE-z3b.md`. Réponses
  INBOX déposées (2 échanges) ; constats MNS/S1b accusés (modèle
  temporel validé croisé, aucune contention ULA sur les programmes de
  dump, sim MNS prête après build s1-nc1).

- **Z4 FAIT** (branche `z4`, poussée) : passe turbo 56 MHz (spec
  §6ter/§6quater, arbitrage Jérôme : scope = les deux). `cpu_hz` /
  `tstates_per_frame` paramétrables (défaut 3,5 MHz bit-identique,
  frame ~50,08 Hz conservée) + **mode replay de trace stim**
  (CPU parkée, clés `cpu_hz`/`replay`, env `ZOTSYNTH_CPU_HZ`/
  `ZOTSYNTH_REPLAY`). Résultats (NOTE-Z4 §7, analyse **116 contrôles,
  0 échecs**) : T1 non-régression OK ; 27 replay validés de bout en
  bout (préfixes bit-identiques, deltas compte ∈ {0,1} — amendement
  R11, 0 mismatch R, replay@56 == replay@3,5 SHA 27/27) ; **carte de
  dérive turbo** : 7/40 bit-identiques (silence/spa_detect/UART),
  33 dérivent par le chemin registres (max|Δ| brut 255, filtré 4551
  spa_clip) — la claim §6ter « PCM bit-identiques » ne tient que sans
  écriture audio timing-dépendante ; **UART turbo** : uart_t9_rate
  rx_lost **2→0** (le polling-echo tient le full-duplex 31250 bauds
  en turbo, §6quater mesuré), burst invariant (2, buffer 1 octet),
  TX 320 µs immuable. make test vert (158/58/78/238/100), ZEXALL
  byte-identique, rejouabilité prouvée (double run, manifestes
  stables). Preuves : `resultats/z4/` (NOTE-Z4.md, replay/ 27,
  replay-turbo/ 27, turbo/ 40, analyse_turbo_z4.txt, zexall-z4.log) ;
  scripts `gen_replay_scripts_z4.py`, `run_turbo_z4.sh`,
  `analyze_turbo_z4.py`, `dumps-z4-replay/` (27 scripts). Note d'info
  INBOX déposée côté MNS (S1b/S3).

- **Z5 FAIT** (branche `z5`, poussée) : pilote instrument v2 —
  **hybride polling serré (transport + application bus) + ISR frame
  50 Hz IM 2 (parse running status + décision mapping)**, arbitrage
  Jérôme Option B. **Amendement de design mesuré (§3 bis NOTE-Z5)** :
  CMDFIFO RAM — l'ISR ne touche plus au bus (fenêtres DI ⇒ interruptions
  frame perdues, isr_cnt=0 mesuré ; sans DI ⇒ hazard de latch,
  tx_bytes=42≠43 mesuré ; après CMDFIFO : isr_cnt=2 ET tx_bytes=43
  simultanés) — écart « zéro fenêtre DI » vs prescription **validé par Jérôme
  27/12** (preuves isr_cnt=2 + tx_bytes=43 simultanés). Assembleur étendu (im/ld i,a/reti/ld (nn),hl/JR forward/garde
  anti-collision) **113/113** ; clé `memdump` aydump (preuve FIFO) ;
  pilote `scripts/z5/pilote_v2.asm` (560 o). Résultats (NOTE-Z5 §8,
  analyse **36 contrôles / 0 échec**) : **T9b rx_lost=0** à 40 octets
  @320 µs (tx_bytes=43, RXFIFO==flux dans l'ordre, 38 mappings exacts,
  TX 320,000 µs) ; **budget pire cas 981 cycles = 280,3 µs ≤ 1 120**
  (marge 12,4 %, objectif design 560 non atteint documenté) ; turbo
  56 MHz fonctionnellement identique ; mapping Note On/Off latences
  13,79/11,06 ms ; running status OK ; **stress saturé : rx_lost=22**
  pendant les passes ISR (buffer puce 1 octet, FIFO RAM intactes) —
  motive la FIFO 64 o rév. B. make test vert (158/58/78/238/113),
  ZEXALL byte-identique, rejouabilité prouvée (38 payloads). Preuves :
  `resultats/z5/` (NOTE-Z5.md, dumps/ 5 vecteurs + memdumps, analyse,
  compte_cycles_boucle.txt, zexall-z5.log). Fil INBOX clos (2 échanges).

- **Z6 FAIT** (branche `z6`, poussée) : durcissement du pilote
  instrument v2 → **v3** (`scripts/z6/pilote_v3.asm`, 616 o ;
  arbitrage Jérôme « enchaine par le recommandé », interprétation
  signalée). G1 budget : **pire cas charge 777 cycles = 222,0 µs**
  (cible ≤ 800 atteinte, marge 30,6 % ; v2 : 981) — poll unique,
  inlinages, routines optimisées ; G2 drain CMDFIFO conditionnel
  (1 cmd en charge, 4 en idle — garde 4 max sous spec 1120) ;
  G3 parseur **multi-canaux** (6 écritures exactes au vecteur
  dédié) ; G4 MD5 spec re-consigné dans NOTE-Z1 §6
  (`0517ba23f499ae1d9f6cd4c2e5ce461b`). Résultats (NOTE-Z6 §6,
  analyse **30 contrôles / 1 échec documenté**) : non-régression
  fonctionnelle complète (rx_lost=0, tx_bytes=43, 38 mappings
  exacts) ; latences rafale : drain 4,90→**3,04 ms** (cible ≤ 3
  manquée de 0,04 ms, consignée avec cause racine — service TX
  d'écho entrelacé pendant le drain ; finding full-duplex écho &
  option priorité cmd>TX transmis pour arbitrage), 1re arr.→1er
  mapping 21,17 ms OK, dern. arr.→dern. 11,73 ms OK ; stress
  rx_lost=22 identique v2 (passes ISR, hors scope). make test vert
  (158/58/78/238/113), ZEXALL byte-identique, rejouabilité prouvée.
  Preuves : `resultats/z6/` (NOTE-Z6.md, dumps/ 5 vecteurs,
  analyse_dumps_z6.txt, compte_cycles_boucle_z6.txt, zexall-z6.log).

- **Z7 FAIT** (branche `z7`, poussée) : support diagnostic S1b côté
  oracle, **lecture seule stricte MNS** (campagne GHDL live).
  Outillage `scripts/z7/compare_sim_z7.py` (comparaison indépendante
  banc VHDL / oracle, classification PLATEAU > LAG1 > H6B > AUTRE,
  verdict contradiction explicite, ré-exécutable). Run final sur
  **11 vecteurs** : comptes 4801=4801 partout ; **0 PLATEAU**,
  **61 LAG1** (lag 1 sample aux transitions, CONVENTIONS.md §2),
  **11 H6B — 1 par vecteur, signature identique** (sample 3, banc=31
  entre oracle 61→26, skew démarrage mixeur 4 phases §3), **0 AUTRE**.
  **Verdict : PAS DE CONTRADICTION** → condition remplie pour enchaîner
  **Z8** (suite pilote cmd>TX, orientation actée 27/12). D5 :
  env_shape_04 recroisé des deux côtés (6 écarts = 5 LAG1 + 1 H6B,
  queue identique 3168 samples, final 255=255=DAC[31], confirmation
  indépendante preuve NC-1 `ce78848`). Note INBOX déposée à S1b avec
  question d'arbitrage (convention d'échantillonnage à temps égal :
  (a) documenter LAG1 borné — recommandée — ou (b) flag oracle
  capture-après-front). Observation : sidecar sim `generator` stale
  (ModelSim alors que campagne GHDL). Non-régression : make test vert
  (158/58/78/238/113), ZEXALL byte-identique à Z1. Preuves :
  `resultats/z7/` (NOTE-Z7.md §5 résultats, rapport_comparaison_sim.txt).

- **Prochaine session** : à arbitrer avec Jérôme — candidats :
  (a) exécution de la comparaison S2 H2 sur export FPGA réel dès que
  S2a/S2b livre (outil `compare_filt_s2.py` prêt) ; (b) chantier
  ISR/FIFO rév. B côté pilote si le déterminisme rx_lost est exigé ;
  (c) T10 mux (drapeau S3).

- **Z9 FAIT** (branche `z9`, poussée) : contre-vérification oracle du
  diagnostic LAG1 S1b (commit MNS `eba217a`, « oracle flottant
  dérive »). **Cause réelle établie : offset de phase CONSTANT de
  4 ticks (256 cycles CLK = 0,11 échantillon) entre les deux bases de
  temps entières — PAS une dérive flottante** (erreur float mesurée
  1,9e-13 s = 9e-9 échantillon, ~7 ordres de grandeur sous l'écart).
  Preuves : harnais tick-par-tick `scripts/z9/diag_lag1_oracle.c`
  reproduisant le PCM référence **byte-identique** (4801/4801) ;
  pas d'enveloppe oracle aux ticks 2154+2048k parfaitement réguliers ;
  δ=4 ticks constant sur les 3 transitions LAG1 (oracle
  12394/24682/47210 vs DUT 12398/24686/47214). Phase de power-up
  arbitraire des deux côtés (oracle init 0 ; VHDL `env_gen_cnt` non
  initialisé, pas de reset) — aucune phase normative. **Arbitrage
  Jérôme acté : option (a) — LAG1 accepté comme classe documentée
  avec cause corrigée, critère Z7 inchangé (0 plateau), aucun
  changement de code ; option (b) écartée** (base entière ne
  supprimerait pas un offset de phase). Note INBOX déposée à S1b
  (`2026-12-27-info-zotsynth-z9-contre-verif-lag1.md`) avec suggestion
  du test à −256 cycles. Preuves : `resultats/z9/` (NOTE-Z9.md,
  diag_lag1_oracle_env_shape_00.txt, erreur_accumulation_flottant.txt).
- **Z9 clos côté MNS (réponse S1b 27/12 ~21:15)** : contre-vérification
  acceptée, cause infirmée par S1b lui-même (artefact de
  sous-échantillonnage 48 kHz), cause corrigée propagée spec §6ter +
  CONVENTIONS.md §7, test −256 cycles non suivi (arbitrage « aucun
  changement de code »), **point clos**. Chapitre LAG1 clos des deux
  côtés. Note : l'addendum du thread Z7 (19:30) contient encore
  l'attribution « gigue flottante » + note « réouverture oracle temps
  entier sur déclencheur S2 » — supersédés par la réponse Z9 ;
  nettoyage éventuel côté MNS.

- **Z10 FAIT** (branche `z10`, poussée) : support diagnostic S1b —
  recroisement **pleine campagne v1 (27/27)** avec l'outil Z7. Résultats :
  **0 PLATEAU** (critère Z7 tenu), 281 LAG1, 16 H6B, **3 AUTRE initiaux
  → alerte de première importance soumise à arbitrage** (pas de
  reclassification unilatérale). Preuve NC-1 confirmée sur la campagne
  complète (queues identiques, final 255=255=DAC[31] sur les 3 vecteurs
  de transition) ; sim-v2 (3 vecteurs) **byte-identiques à v1**
  (confirmation indépendante « banc v2 sans effet »). Diagnostic des
  3 AUTRE : signature identique (sample 3 démarrage, oracle=26,
  banc=31) sur les 3 vecteurs de transition NC-1 ; stims z3b à
  écriture tardive → free-run de power-up attrapé à un autre stade ;
  convergence dès l'idx 4 ; classe offset de phase power-up (Z9) ;
  artefact du test strict du classifieur ; S1b les classait déjà
  ECART/transition (CONFORME 27/27). **Arbitrage Jérôme acté : classe
  « démarrage » acceptée** ; classifieur Z7 corrigé (classe DEMARRAGE,
  fenêtre i ≤ 8, après PLATEAU/LAG1/H6B) ; re-run : **0 PLATEAU,
  281 LAG1, 16 H6B, 3 DEMARRAGE, 0 AUTRE → PAS DE CONTRADICTION**.
  Note INBOX déposée à S1b (`2026-12-27-info-zotsynth-z10-recroisement-27.md`)
  avec suggestion d'étendre la liste close documentée (CONVENTIONS.md
  §7). Non-régression : make test vert, ZEXALL byte-identique, zéro
  changement cœur C. Preuves : `resultats/z10/` (NOTE-Z10.md,
  rapport_comparaison_sim.txt). **Post-scriptum (réponse S1b 22:15)** :
  recroisement confirmé des deux côtés, classe DEMARRAGE documentée
  MNS (CONVENTIONS.md §7 {H6B, LAG1, DEMARRAGE}, fenêtre i ≤ 8,
  commit `93d129e`), taxonomie compare_pcm.py à aligner additivement,
  **point S1b clos**. Consigné NOTE-Z10 §8.

- **Z11 FAIT** (branche `z11`, poussée) : support **S2 côté oracle**
  (MNS ouvre S2, commit `9b367fa` ; décision Jérôme « Z11 = support
  S2 oracle »). D1 readiness Z2 : 66 contrôles 0 échec → références
  filtrées PRÊTES (fa 1,75 MHz, export 48 kHz, s16le unités mix
  PE=765). D2/D3 gap spec §7 T5 comblé : nouveaux vecteurs
  `spa_res_sweep_lp`/`spa_res_sweep_hp` (RES 0..15, miroir du BP Z2)
  derrière le drapeau SPA existant — **zéro changement cœur C** —
  25 contrôles 0 échec, RMS croissants monotone avec RESONANCE en LP
  et HP (consigné), rejouabilité double run. D4/D5 outil
  `scripts/z11/compare_filt_s2.py` (grille R11 : max abs/RMS LSB,
  seuils ≤2/≤0,5, classes closes {ARRONDI, PHASE-DECIM, CLIP}, AUTRE
  = alerte) + **auto-tests 5/5 OK**. Raffinement de règle consigné :
  PHASE-DECIM bornée par |d| ≤ 2 + (fs/fA)×pente locale (±1 tick AY =
  0,027 échantillon, pas ±1 sample) — corrigé avant toute donnée FPGA
  réelle. D6 : manifestes Z1-Z10 identiques, make test vert, ZEXALL
  byte-identique. Livrables S2 : 10 vecteurs filtrés (couverture
  §7 T5 complète) + outil prêt dès réception d'un export FPGA s16le
  48 kHz. Preuves : `resultats/z11/` (NOTE-Z11.md, readiness_z2.txt,
  analyse_dumps_z11.txt, compare_filt_s2_self_test.txt, dumps/,
  zexall-z11.log), `scripts/z11/` (4 outils). Note INBOX déposée à
  MNS/S2 (`2026-12-27-info-zotsynth-z11-livrables-s2.md`, autorisée
  Jérôme) : livrables + question format d'export FPGA pour H2.
  **Post-scriptum (28/12 ~00:05)** : réponse S2 reçue (addendum
  23:35) — format confirmé aligné nativement, **S2a VALIDÉE 17/17
  bit-exact** (commit MNS `e2ddcdc`), adoption de la règle
  PHASE-DECIM bornée par pente. **Validation RÉELLE de
  `compare_filt_s2.py`** sur l'export FPGA démo `sched600_lp_filt.pcm`
  : **17/17 samples, max 0 LSB, RMS 0, CONFORME** ; **SHA256
  identiques** oracle/export FPGA
  (`606c5e73…f255dc5`, byte-identiques) ; concordance **0 LSB à
  chacun des 300 ticks** du run steps (datapath vs oracle).
  Anomalie du premier démo (9 samples) élucidée : décimation du dump
  **steps** mal étiqueté sched600 — cause MNS (collision fichiers
  temporaires + `$fclose` manquant) corrigée de leur côté. Preuves :
  `resultats/z11/compare_demo_sched600_lp.txt`,
  `oracle_ref_sched600_lp_filt.pcm`,
  `concordance_steps_datapath_vs_oracle.txt`, NOTE-Z11 §8. **Question
  ouverte S2** : vecteur prioritaire pour le 1er rejouage croisé T5 —
  thread Z11 clos (2 échanges), nouveau thread à autoriser.
  **Post-scriptum (28/12 ~00:10)** : nouveau thread INBOX déposé vers S2
  (autorisé Jérôme) — `2026-12-28-info-zotsynth-z11-validation-reelle-s2-vecteur-prioritaire.md`
  : validation réelle (preuves), anomalie démo élucidée, **recommandation
  vecteur prioritaire = sweeps RESONANCE Z11 LP/HP** + sources de
  rejouage, question BP 1er lot. Consigné NOTE-Z11 §9. En attente :
  réponse S2 (2e échange du thread).
  **Réponse S2 reçue (28/12 ~00:20, thread clos)** : validation réelle
  confirmée des deux côtés (« H2 validée sur ce vecteur de démo »),
  **BP accepté d'emblée — 1er lot T5 = LP+BP+HP**
  (`spa_res_sweep_{lp,bp,hp}`) ; build S2b en cours en VM, rejouage
  lancé après build → 3 exports FPGA attendus. Point de phase signalé :
  capture psg_left à l'ancienne valeur au front ce_psg (décalage 1 tick)
  à aligner avec l'oracle — classe PHASE-DECIM borne déjà ±1 tick AY par
  construction. Consigné NOTE-Z11 §10. **Prochain événement : les 3
  exports FPGA RES sweep → comparaison compare_filt_s2.py.**
  **Outil batch prêt (28/12 ~00:30)** : `scripts/z11/batch_compare_t5.py`
  — compare les 3 vecteurs `spa_res_sweep_{lp,bp,hp}` (intégrité SHA256
  oracle vs sidecars + grille R11 par vecteur + verdict global, exit
  0/1/2) ; auto-tests discriminants PASS
  (`resultats/z11/batch_compare_t5_self_test.txt` : 3/3 conforme 0 LSB ;
  perturbation +3 LSB → 5040 AUTRE, alerte). Consigné NOTE-Z11 §11.
  Commande à réception des exports : `python3 scripts/z11/batch_compare_t5.py
  --out resultats/z11/rejouage-t5/batch_compare_t5.txt`
- **Z12 FAIT** (branche `z12`, poussée, dérogation Jérôme 1 h 28/12) :
  support S2 rejouage T5 — dumps du **mix AY par tick à 1,75 MHz**
  (demande INBOX S2 `2026-12-27-demande-stimulus-t5-xin-par-tick.md`).
  Hook `on_tick` fin de `ay_step_tick` + `tick_count` (ay.h/ay.c),
  drapeau `ZOTSYNTH_MIXDUMP` (aydump) → `_xin.pcm` u16le 1 valeur/tick
  (1 837 502 ticks) + sidecar `_xin.json` (conventions de phase,
  `spa_writes` à tick d'effet exact, SHA256). Défaut bit-identique
  prouvé : références 9/9 payloads identiques sans/avec drapeau, ZEXALL
  byte-identique z11, make test vert. Grille PASS
  (`resultats/z12/verification_z12.txt`) ; décimation xin→brut : 5
  écarts/2101 frontières exactes tous expliqués (réf = xin[k-1], ≤1 tick
  AY, PHASE-DECIM). **Correction S2** : 1ʳᵉ colonne .reglog =
  sample_count 48 kHz, pas le tick AY. Livrables `resultats/z12/dumps/`
  + runner `scripts/z12/run_dumps_z12.sh`. Commit code `a604490`.
  Réponse INBOX déposée (dérogation). En attente : exports FPGA T5 de
  S2 → `scripts/z11/batch_compare_t5.py`.
- **Arbitrage Jérôme acté (27/12 18:45, réponse S1b au thread INBOX
  Z7)** : option (a) ACTÉE — conformité = bit-identique sur les
  plateaux + écarts qualifiés bornés aux transitions (propagé spec
  §6ter) ; option (b) REFUSÉE — pas de flag oracle, le banc v2 S1b+
  se calibre sur la convention oracle (capture dernier tick ENA ≤ t_n,
  objectif LAG1 61→~0 ; H6B 11 écarts = skew structurel mixeur 4
  phases, documenté, pas un défaut) ; re-règle de campagne : après
  banc v2, écarts attendus = classe H6B seule, tout écart hors
  {plateau, H6B, LAG1 résiduel} = alerte de première importance.
  **Z8 vert** explicite côté S1b. Consigné NOTE-Z7 §6.

- **Z8 FAIT** (branche `z8`, poussée) : pilote instrument **v4** —
  priorité **cmd > TX en backlog CMDFIFO** (orientation Jérôme 27/12
  actée + vert S1b ; décisions posées avant NOTE : cible T4 ≤ 3 ms
  conservée, ISR hors scope). `scripts/z8/pilote_v4.asm` (634 o) :
  test de backlog sur le chemin TXBUSY=0 après service RX, avant
  tx_try_pop ; backlog → cmds prioritaires (garde 1/4), TX différé.
  **T4 cible ≤ 3 ms ATTEINTE : étalement drain 2,56 ms** (v3 : 3,04
  manquée de 0,04 ; v2 : 4,90) ; 1re arr→1er map 21,23 ms ≤ 24 ;
  dern arr→dern 11,31 ms ≤ 12. Budget : P1 823 ≤ 850 (cible Z8) ;
  P1-P5 = 823/642/606/959/975/**1091** ≤ 1120 (pire cas P5, marge 29
  cycles ; garde 4 justifiée). Finding consigné avant run : chemin
  P5 v3 (1045) non compté en Z6. T3/T5/refs OK (rx_lost=0, 38
  mappings exacts, tx_bytes=43 à 60 ms, conservation TX) ; écho TX
  différé mesuré +2,94 ms (trade-off acté) ; **tx_ovf=0** sur stress
  (H3 non confirmé). **T6 : 1 échec consigné** — rx_lost stress 23
  vs 22 attendu (v3 re-joué : 22 déterministe ; mécanisme : phase des
  passes ISR décalée par les timings de boucle ; cause racine
  inchangée, ISR hors scope acté, vrai fix = FIFO rév. B côté MNS).
  Non-régression : manifestes Z1-Z6 identiques, make test vert
  (158/58/78/238/113), ZEXALL byte-identique. Rejouabilité : double
  run, manifeste stable (37 payloads). Preuves : `resultats/z8/`
  (NOTE-Z8.md §6, dumps/ 5 vecteurs, analyse_dumps_z8.txt 38
  contrôles/1 échec documenté, compte_cycles_boucle_z8.txt,
  zexall-z8.log).

## Prochain jalon (Z7 — candidats, à arbitrer)

- **T10 mux MIDI_OUT** quand le drapeau « $18/$19 touché depuis
  reset » sera acté côté MNS en S3 (différé par arbitrage 27/12) ;
- **Support diagnostic des écarts sim T1-T3 côté MNS** (S1b a
  généré 27 stimulus .vhk + banc VHDL fiabilisé, commit MNS
  `2207035` ; l'oracle fournit traces stim + replay validés Z4) ;
- **Suite pilote v3** (finding Z6) : arbitrage priorité cmd > TX en
  backlog CMDFIFO ; raccourcissement des passes ISR (plafonnement
  de consommation par passe — trade-off documenté NOTE-Z6 §5) ;
  cible T4 étalement drain ré-arbitrée (manquée de 0,04 ms en Z6).

Points transmis à MNS/S2-S3 : finding Z2 « cohérence de phase des 3
canaux TON » (le vecteur T7 oracle utilise l'enveloppe partagée
retriggerée) ; constat Z3 driver polling-echo ; vecteurs T5/T7/T8/T9
oracle prêts pour les comparaisons FPGA.

## Décisions actées (rappel)

- Emplacement `/Volumes/Fichiers 2/ZOTSynth` (racine = fork) ; pilotage
  dans ZOTSynth référençant MNS par chemin absolu.
- Branches : `main` figé amont ; un jalon = une branche empilée
  (`z0`→`z1`→`z2`→…). Push au fil de l'eau sur `fork`
  (fetch SSH `git@github.com:jsavidan/ZOTSynth.git`, pushurl HTTPS —
  clé SSH non enregistrée sur GitHub).
- Horloge AY oracle : **1 750 000 Hz** (ADR-HORLOGE) ; filtre oracle :
  **1 pas TPT par tick AY**, coefficients à fs=fA ; export décimé à
  fs_export paramétrique (défaut 48 kHz), fs_filter/fs_export distincts
  en sidecar.
- Deux autorités (Z1) : analogique → module du core MiST ; fonctionnel →
  spec §6 ; égalité bypass = critère de conformité, pas source de norme.
- Export : u16le mixeur brut + **s16le filtré** (y_int=floor(y×1024),
  scaling x=mix<<20) + sidecar JSON obligatoire + reglog CSV en mode
  SPA ; float64 = artifact interne. Manifestes SHA256 sur les payloads
  (.pcm/.reglog) ; sidecars portent date_utc/command variables.
- Protocole Z80 AY : écriture select $FFFD puis donnée $BFFD ;
  **lecture des données par $FFFD** ($BFFD en lecture = 0xFF, décodage
  core MiST).
- Z3 (27/12/2026) : UART MIDI — 320 µs/octet exact (10 bits/31250) ;
  écriture $18 pendant TXBUSY ignorée (spec : indéfini, choix documenté) ;
  RX gap paramétrique (`rxgap_us`, défaut 320, 0 = burst) ; perte
  silencieuse buffer 1 octet sans flag (rx_lost sidecar) ; UART attaché
  seulement si clés rxfile/txfile présentes ; assembleur custom Python
  (pasmo/sjasmplus indisponibles) ; T10 mux DIFFÉRÉ (arbitrage Jérôme,
  drapeau à définir en S3) ; formats TX = octets bruts + txlog CSV,
  RX = octets bruts + clés script (arbitrage Q2).
- Z2 (27/12/2026) : registres SPA — lectures W ($10-$13) = 0 ; MODE=3→LP ;
  RESONANCE bits 7:4 masqués ; $14 réservé lu=0/écrit ignoré ;
  CUTOFF/VOLUME >127 ignorés ; STATUS bit1=CLIP sticky auto-effacé à la
  lecture ; ID=$89, REV=$01 ; hors carte lu=0/écrit ignoré ; $18/$19
  UART idle en Z2 (transport Z3) ; VOLUME gain v/64 post-filtre ; CLIP
  par checkpoints double vs rails Q2.30 ±4, pas de clamp.
- **Z5 (27/12/2026, arbitrage Jérôme Option B)** : pilote instrument
  v2 = hybride **polling serré** (transport temps critique, budget
  pire cas < 1 120 cycles à 3,5 MHz) + **ISR frame 50 Hz IM 2**
  (fonctionnel lent : running status, mapping Note On/Off) ; contrat
  FIFO RAM à invariants défini avant code (NOTE-Z5 §3) ; fenêtres DI
  courtes explicites autour des transactions bus partagées (latch AY)
  ; l'ISR ne produit pas de TX en v2 ; ei obligatoire avant reti.
- **Arbitrages MNS actés (27/12/2026, réponses INBOX à nos dépôts
  Z4/Z5, commit MNS `8a0d091`)** :
  - **A** : spec §3bis + addendum `ADR-T9-latence-drain.md` —
    **polling serré obligatoire en 0.1** (itération pire cas < 1 120
    cycles à 3,5 MHz) ; **pas de sortie INT** en 0.1 ; frame ULA
    50 Hz réservée au fonctionnel lent. Architecture Z5 validée
    cohérente. Protocole T9 redéfini (T9a-T9e, comportement buffer
    face à latences de drain contrôlées).
  - **B** : rév. B = **FIFO 64 octets SANS sortie INT** (INT déjà
    câblée à l'ULA sur Spectrum ; étude séparée éventuelle hors
    rév. B) — **ne pas implémenter d'INT côté oracle pour l'instant**.
  - **C** : spec §6ter précisée — la claim « bit-identique
    3,5↔56 MHz » porte sur le **replay des mêmes traces temporelles**
    (27/27 Z4) ; la ré-exécution de programmes Z80 overclockés
    produit légitimement des dérives (carte Z4 citée en référence
    normative). Formule Jérôme : « le logiciel n'est pas agnostique
    du CPU, la chaîne si ».
  - Spec amendée : MD5 `0517ba23…` (était `50b590c1…`), consigné
    côté MNS dans AGENTS.md/STATUS.md ; RISQUES.md R-9 réécrit.

## Décisions en attente / arbitrages

- **Précision spec §6 / §3bis / §6ter** : propagée côté MNS le 27/12
  (spec amendée, MD5 `0517ba23f499ae1d9f6cd4c2e5ce461b`, arbitrages
  A/B/C ci-dessus) et **re-consignée côté ZOTSynth en Z6 (G4)** dans
  `resultats/z1/NOTE-Z1.md` §6.
- **S2 (côté MNS)** : grille de tolérance chiffrée (max abs / RMS rel.)
  pour la comparaison filtrée oracle/FPGA — NOTE S2 (R1/R11) avant le
  premier build filtré.
- **INT puce SPA** : étude séparée côté MNS, hors rév. B (arbitrage B) —
  ne rien implémenter côté oracle tant que la spec ne l'acte pas.
- **Orientation Z7 actée (Jérôme, 27/12/2026)** : priorité
  **cmd > TX en backlog CMDFIFO** « acceptable pour un instrument »,
  confiée à ZOTSynth pour Z7 ; ne bloque ni S1b ni S2/S3 côté MNS
  (finding full-duplex écho Z6).
- **Z7** : objet du prochain jalon à arbitrer avec Jérôme (candidats en
  « Prochain jalon » ci-dessus).
- **Finding Z6 — orientation actée par Jérôme (27/12/2026)** :
  full-duplex écho à cadence exacte non soutenable mono-thread à
  3,5 MHz (coût d'itération 777 cycles → visites TXBUSY ~444 µs >
  320 µs) ; la **priorité cmd > TX en backlog CMDFIFO est laissée à
  ZOTSynth pour Z7**, orientation « acceptable pour un instrument » ;
  ne bloque ni S1b ni S2/S3 côté MNS. Cible T4 étalement drain
  (≤ 3 ms) manquée de 0,04 ms en Z6 — à ré-arbitrer en Z7.
- **CoreMIDI** : plus tard ou jamais (Z3 = fichiers seulement).
- **SSH GitHub** : enregistrer une clé pour rétablir le push SSH.

## Repères

- Spec : `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` (rév. 0.1).
- NOTES : `resultats/z1/NOTE-Z1.md` (grille V1-V8 + résultats),
  `resultats/z2/NOTE-Z2.md` (arbitrages Q1-Q5, ADR, grille W1-W10 §7
  + résultats §8).
- Journal : `avancement.md`. Preuves : `resultats/z0/`, `resultats/z1/`,
  `resultats/z2/` (dont `dumps/` 8 vecteurs Z2, `dumps-nonreg/` 24
  replays SPA, `dumps-z1-regen/` 24 dumps Z1 à 1,75 MHz,
  `analyse_dumps_z2.txt` 111/111, `zexall-z2.log`, `expected_filt.h` +
  `gen_expected_filt.py`).
- Build : `make all` (8 binaires), `make test` (4 suites C + test
  assembleur), `./z80_test --zexall`, `bash scripts/run_dumps.sh`,
  `bash scripts/run_dumps_z2.sh`, `bash scripts/run_dumps_z3.sh`,
  `python3 scripts/analyze_dumps.py`, `python3 scripts/analyze_dumps_z2.py`,
  `python3 scripts/analyze_dumps_z3.py`, `python3 scripts/compare_pcm.py`,
  `python3 scripts/test_z80asm.py`, `python3 scripts/z80asm.py`.
- Preuves Z3 : `resultats/z3/` (NOTE-Z3.md, `dumps/` 5 vecteurs UART +
  TX/txlog/reglog/sidecars, `analyse_dumps_z3.txt` 80/80,
  `zexall-z3.log`).
- Preuves z3b : `resultats/z3b/` (NOTE-z3b.md, `dumps/` 3 transitions
  NC-1, `convention-echantillonnage.md`, `analyse_stim_t1t3.txt`
  222/222) + `resultats/z2/dumps-z1-regen/stim/` (24 traces +
  manifeste). Runner : `scripts/run_stim_t1t3.sh`.
- Preuves Z4 : `resultats/z4/` (NOTE-Z4.md grille T1-T9 + amendement
  R11 §6 + résultats §7, `replay/` 27 + `replay-turbo/` 27 +
  `turbo/` 40 vecteurs avec manifestes payload, `analyse_turbo_z4.txt`
  116/116, `zexall-z4.log`). Runners : `scripts/run_turbo_z4.sh`,
  `scripts/gen_replay_scripts_z4.py`, `scripts/analyze_turbo_z4.py`,
  scripts replay générés `scripts/dumps-z4-replay/` (27).
- Preuves Z6 : `resultats/z6/` (NOTE-Z6.md §6 résultats, `dumps/` 5 vecteurs + memdumps, `analyse_dumps_z6.txt` 30/31, `compte_cycles_boucle_z6.txt` 777/959, `zexall-z6.log`). Scripts : `scripts/z6/pilote_v3.asm`, `scripts/gen_dump_scripts_z6.py`, `scripts/run_dumps_z6.sh`, `scripts/analyze_dumps_z6.py`, `scripts/count_loop_cycles_z6.py`, `scripts/dumps-z6/`.
- Preuves Z5 : `resultats/z5/` (NOTE-Z5.md §3 contrat FIFO + §3 bis
  amendement CMDFIFO + §8 résultats, `dumps/` 5 vecteurs + memdumps
  compteurs/RXFIFO/CMDFIFO, `analyse_dumps_z5.txt` 36/36,
  `compte_cycles_boucle.txt` 981 cycles, `zexall-z5.log`). Scripts :
  `scripts/z5/pilote_v2.asm`, `scripts/gen_dump_scripts_z5.py`,
  `scripts/run_dumps_z5.sh`, `scripts/analyze_dumps_z5.py`,
  `scripts/count_loop_cycles_z5.py`, `scripts/dumps-z5/` (5 scripts
  + rx/). Clé aydump `memdump <addr> <len> <fichier>`.
