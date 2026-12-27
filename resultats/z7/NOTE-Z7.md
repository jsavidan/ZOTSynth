# NOTE-Z7 (préalable R1) — Support diagnostic S1b (comparaison banc VHDL / oracle)

- Session : Z7, branche `z7` (empilée sur `z6` @ `8561b19`)
- Date : 27/12/2026
- Arbitrage Jérôme (27/12) : « **support diag puis Z7** [suite pilote
  cmd>TX] **si pas de contradiction** ». La suite pilote (orientation
  cmd>TX actée) devient Z8 et ne sera enchaînée que si le support diag
  ne révèle pas de contradiction.
- Contexte mesuré (survey 27/12 ~17:00) : la campagne GHDL S1b
  **tourne en session parallèle** (`run_campaign.py` actif, GHDL sur
  env_shape_08 au moment du survey) ; 8 puis 9 vecteurs `.pcm`
  disponibles dans `/Volumes/Fichiers 2/MNS/resultats/s1-nc1/sim/`.
  S1b a déjà prouvé le patch NC-1 sur env_shape_04 (« 6 écarts tous
  TRANSITION (skew H6b), 0 plateau », commit MNS `ce78848`).
- Frontière : **lecture seule sur MNS** (la campagne tourne — ne pas
  interférer) ; écritures uniquement dans ZOTSynth + canal INBOX.
- Références : CONVENTIONS.md MNS (skew H6b §3, échantillon-sur-tick
  §2, init NC-4 §4), NOTE-R11 MNS §4, convention d'échantillonnage
  z3b (`resultats/z3b/convention-echantillonnage.md`), spec §5/§6.
- Statut : NOTE préalable écrite AVANT l'outillage livrable (règle
  R1) ; l'investigation de survey ci-dessous a produit les mesures
  de référence.

## 1. Mesures de référence (survey, comparaison indépendante rapide)

9 vecteurs sim comparés aux références oracle
(`resultats/z2/dumps-z1-regen/*.pcm`, u16le 0..765, fs 48 kHz) :

| Constat | Mesure |
|---|---|
| Échantillons | 4801 = 4801 sur les 9 vecteurs (comptes identiques) |
| Écarts de **plateau** | **0** sur 9 vecteurs → pas de divergence fonctionnelle |
| Écarts type « lag 1 sample » | **47/56** : banc[i] == oracle[i−1] à chaque transition oracle |
| Écarts type « entre deux » | **9/56** : exactement 1 par vecteur, sample 3 (t = 0,0625 ms), banc=31 entre oracle 61→26 → cohérent skew H6b (mixeur 4 phases) au transitoire de démarrage |
| Recroisement S1b | env_shape_04 : 6 écarts des deux côtés (S1b : « 6 TRANSITION » ; oracle : 5 lag + 1 H6b) |
| max\|Δ\| | 229 (forms 00-03, pas DAC de l'attaque) ; 27 (forms 04-07) |

## 2. Scope Z7 (support diagnostic)

1. **Outillage réutilisable** `scripts/z7/compare_sim_z7.py` :
   comparaison indépendante banc/oracle, re-exécutable à chaque
   nouveau vecteur de la campagne (lecture seule MNS, rapports dans
   `resultats/z7/`) ; classification des écarts : PLATEAU /
   LAG-1-SAMPLE / H6B-DEMARRAGE / AUTRE, avec quantification
   (index, temps, valeurs, Δ, pas DAC).
2. **Rapport de comparaison** sur les vecteurs disponibles +
   diagnostic approfondi des écarts (corrélation trace stim +
   conventions).
3. **Verdict contradiction** : écart de plateau ou divergence de
   sémantique = contradiction → repriorisation (la suite pilote Z8
   attend) ; sinon « pas de contradiction » documenté.
4. **Transmission INBOX** à S1b (session live) : recroisement des
   comptes, qualification fine (lag-1 vs H6b), question
   d'arbitrage sur la convention d'échantillonnage à temps égal
   (lag 1 sample aux transitions) — quantifié, jamais masqué
   (CONVENTIONS.md §3).
5. Observation mineure à signaler : le sidecar sim
   `env_shape_04.json` porte `generator: "ModelSim AE, VM MNS"`
   alors que la campagne courante tourne sous GHDL (commit
   `ce78848`) — chaîne `generator` probablement stale dans
   `export_post.py`.

## 3. Grille de verdict pré-enregistrée (R11)

| # | Critère | Preuve |
|---|---|---|
| D1 | Outillage `compare_sim_z7.py` livré, re-exécutable, lecture seule MNS | script + run |
| D2 | Rapport sur tous les vecteurs sim disponibles au moment du run | `resultats/z7/rapport_comparaison_sim.txt` |
| D3 | Classification de CHAQUE écart (plateau / lag-1 / H6b / autre) avec quantification | rapport |
| D4 | Verdict contradiction explicite (plateau > 0 ⇒ contradiction) | rapport + NOTE résultats |
| D5 | Diagnostic approfondi env_shape_04 (recroisement S1b + qualification lag/H6b) | rapport |
| D6 | Note INBOX déposée à S1b (recroisement + question convention) | fichier INBOX |
| D7 | Non-régression ZOTSynth (make test, ZEXALL — aucun changement cœur attendu) | logs |
| D8 | Rapports (NOTE résultats, avancement, STATUS) + commit/push z7 | fichiers |

## 4. Hors scope Z7

- Modifier quoi que ce soit côté MNS (campagne live, RTL, scripts
  S1b) — lecture seule stricte.
- Aligner les conventions d'échantillonnage (changer la convention
  oracle z3b ou proposer un flag) : **option à arbitrer** après le
  rapport, pas implémentée en Z7.
- La suite pilote cmd>TX (Z8) — conditionnée au verdict D4.
- Comparer les vecteurs pas encore produits par la campagne (l'outillage
  est re-exécutable ; le rapport couvre l'existant au moment du run).

## 5. Résultats (27/12/2026, session Z7)

### D1 — Outillage livré

`scripts/z7/compare_sim_z7.py` : comparaison indépendante banc VHDL
(S1b) / références oracle, **lecture seule stricte côté MNS**,
ré-exécutable à chaque nouveau vecteur de la campagne. Classification
de chaque écart : PLATEAU > LAG1 (`banc[i]==oracle[i-1]`) > H6B
(strictement entre `oracle[i-1]` et `oracle[i]`) > AUTRE ; vérifie
comptes de samples et sidecars ; verdict de contradiction explicite ;
code de sortie 0/1/2. Bug de chemin corrigé en cours de session
(`ROOT` pointait sur `scripts/`) — détecté au premier run (0 référence
trouvée), corrigé, re-run complet.

### D2/D3 — Rapport sur les vecteurs disponibles

Run final : **11 vecteurs** (campagne live en cours, env_shape_00 à
env_shape_10 présents au moment du run) —
`resultats/z7/rapport_comparaison_sim.txt` :

| Mesure | Résultat |
|---|---|
| Comptes de samples | **4801 = 4801 sur les 11 vecteurs** (sidecars sim conformes) |
| Écarts PLATEAU | **0** |
| Écarts LAG1 | **61** (tous `banc[i]==oracle[i-1]` à une transition oracle) |
| Écarts H6B | **11 — exactement 1 par vecteur, signature identique** : sample 3 (t=0,0625 ms), banc=31 strictement entre oracle 61→26 |
| Écarts AUTRE | **0** |

Qualification : les 61 LAG1 = lag d'exactement 1 échantillon aux
transitions uniquement, cohérent avec CONVENTIONS.md §2 (oracle
tick-prioritaire z3b vs banc capture-après-front) ; les 11 H6B =
skew de démarrage du mixeur 4 phases (CONVENTIONS.md §3), même
signature sur tous les vecteurs.

### D4 — Verdict contradiction

**PAS DE CONTRADICTION** : 0 écart de plateau, 0 écart AUTRE, comptes
identiques. La condition « support diag puis Z8 si pas de
contradiction » (orientation Jérôme 27/12) est remplie côté oracle.
L'outillage reste re-exécutable : si un prochain vecteur de la
campagne présente un écart PLATEAU/AUTRE, le verdict basculera à
« contradiction » (exit 1).

### D5 — Diagnostic approfondi env_shape_04

- Recroisement des comptes : S1b « 6 TRANSITION » (compare_pcm.py
  contexte 8) ; comparaison indépendante Z7 : **exactement 6 écarts**
  = 5 LAG1 (samples 4, 340, 677, 1295, 1632 — toutes aux transitions
  d'enveloppe) + 1 H6B (démarrage). Comptes identiques des deux côtés.
- Queue identique sur **3168 samples** après le dernier écart
  (sample 1632, t=34,000 ms) ; valeur finale **oracle = banc = 255 =
  DAC[31]** → confirmation indépendante de la preuve NC-1 (commit MNS
  `ce78848`, maintien final des formes 4-7 conforme spec §6).
- Même vérification de queue sur env_shape_08 (247 samples, final
  8=8) et env_shape_00 (3505 samples, final 0=0) : plateaux stricts
  identiques.

### D6 — Note INBOX déposée

`/Volumes/Fichiers 2/MNS/specs/INBOX/2026-12-27-info-zotsynth-z7-support-diag.md`
(adressée à S1b, session live) : recroisement des comptes,
qualification fine 61 LAG1 + 11 H6B + 0 plateau, diagnostic
env_shape_04, observation sidecar `generator` stale (ModelSim/GHDL),
+ **une question d'arbitrage** : convention d'échantillonnage à temps
égal — (a) documenter l'écart LAG1 comme attendu borné (recommandé)
ou (b) flag oracle « capture-après-front » (non implémenté en Z7).

### D7 — Non-régression

- `make test` : **5 suites vertes — 158/158, 58/58, 78/78, 238/238,
  113/113** ;
- `./z80_test --zexall` : log **byte-identique** à
  `resultats/z1/zexall-z1.log` (`cmp` OK) ;
- aucun changement du cœur C en Z7 (outillage Python seul).

### D8 — Rapports et push

NOTE-Z7 §5 (présente section), entrée `avancement.md` session Z7,
`STATUS.md` mis à jour, commit + push branche `z7` sur `fork`.

## 6. Post-scriptum — arbitrage Jérôme acté (réponse MNS/S1b, 27/12/2026 18:45)

Réponse déposée dans le thread INBOX
`2026-12-27-info-zotsynth-z7-support-diag.md` (2 échanges, thread clos) :

1. **Recroisement Z7 reçu et exploité** côté S1b : « PAS DE
   CONTRADICTION », preuve NC-1 confirmée des deux côtés, taxonomie
   LAG1/H6B adoptée. Corrections MNS appliquées sur nos observations :
   `export_post.py` generator corrigé (« GHDL 6.1.0 local M1 »),
   `compare_pcm.py` taxonomie enrichie LAG1/LEAD1/H6B/TRANSITION/PLATEAU.
2. **Option (a) ACTÉE** (convention d'échantillonnage) : critère de
   conformité = **bit-identique sur les PLATEAUX + écarts qualifiés et
   bornés aux transitions**. Atteint dès maintenant (0 plateau,
   0 contradiction, NC-1 confirmée). Propagé en spec §6ter T1-T3.
3. **Option (b) REFUSÉE** : pas de flag « capture-after-front » côté
   oracle — l'oracle reste aligné sur la spec, jamais en avance ; c'est
   le banc qui se calibre sur la convention oracle. Amélioration du banc
   en S1b+ (côté MNS, sans toucher à l'oracle) : capture après le
   **dernier tick ENA ≤ t_n**, objectif chiffré LAG1 61 → ~0. Le H6B
   (11 écarts, 1/vecteur) restera : skew structurel du mixeur multiplexé
   4 phases vs somme instantanée oracle — comportement matériel réel,
   documenté, pas un défaut.
4. **Re-règle de campagne actée** : après amélioration du banc (v2),
   les écarts attendus se réduisent à la **classe H6B seule** (11
   bornés) ; tout écart hors {plateau, H6B, LAG1 résiduel} = **alerte
   de première importance** — liste des écarts autorisés close.
   Propagé en spec §6ter. Campagne v1 (banc actuel) en cours de
   finalisation pour documenter l'état LAG1+H6B ; v2 relancée ensuite.
5. **Z8 vert** : « Z8 (priorité cmd>TX) peut s'enchaîner de ton côté
   puisque la condition « pas de contradiction » est remplie. »

Conséquence pour l'outillage Z7 : `compare_sim_z7.py` reste l'outil de
recroisement ; sur la campagne v2 du banc, le verdict attendu est
« 0 PLATEAU, 0 LAG1 (ou résiduel), H6B seul » — tout AUTRE basculera le
verdict à contradiction (exit 1).
