# NOTE-Z10 (préalable R1) — Support diagnostic S1b : recroisement pleine campagne v1 (27/27) vs liste close des écarts

- Session : Z10, branche `z10` (empilée sur `z9` @ `7d4af05`)
- Date : 27/12/2026
- Contexte : campagne S1b v1 **terminée 27/27** (commit MNS `82a7df2`,
  « 0 PLATEAU partout, 1 CONFORME silence bit-identique ») ; verdict
  S1b CONFORME, baseline s1-nc1 figée pour S2 (addendum thread Z7) ;
  chapitre LAG1 clos avec cause corrigée (Z9, commit MNS `60d00ae`) :
  offset de phase constant 4 ticks, classe acceptée (arbitrage Jérôme
  option a). `sim-v2/` partiel abandonné (banc v2 sans effet).
- Objet : recroisement indépendant oracle de la **campagne complète**
  avec l'outillage Z7 (`scripts/z7/compare_sim_z7.py`, lecture seule
  stricte MNS), verdict contre la **liste close des écarts autorisés**
  actée : classes autorisées {H6B, LAG1} ; PLATEAU = contradiction ;
  AUTRE = alerte de première importance (re-règle de campagne, spec
  §6ter).
- Statut : NOTE préalable écrite AVANT exécution (règle R1).

## Grille de verdict pré-enregistrée (R11)

| # | Critère | Preuve |
|---|---|---|
| D1 | Recroisement des **27 vecteurs v1** (24 T1-T3 + 3 transitions NC-1) avec `compare_sim_z7.py` | `resultats/z10/rapport_comparaison_sim.txt` |
| D2 | Verdict contre la liste close : **0 PLATEAU** (sinon contradiction), **0 AUTRE** (sinon alerte de première importance) ; seuls {LAG1, H6B} présents, quantifiés | rapport + NOTE résultats |
| D3 | Cohérence des LAG1 avec la cause corrigée (Z9) : écarts uniquement aux transitions, pattern compatible avec un offset de phase constant (pas de dérive) — Vérification du modèle δ=4 ticks sur env_shape_00 (déjà établi Z9) et contrôle de regularité sur les autres vecteurs | analyse dédiée |
| D4 | Vérification indépendante « banc v2 sans effet » : PCMs de `sim-v2/` (partiel, 3 vecteurs) **byte-identiques** à `sim/` v1 | `cmp` |
| D5 | Focus transitions NC-1 (preuve du patch) : env_retrigger_course / env_retrigger_hold / env_cont1_vs_cont0 — plateaux identiques, maintien final conforme spec §6 | rapport |
| D6 | Non-régression ZOTSynth : aucun changement du cœur C (outillage seul) ; make test + ZEXALL re-vérifiés pour le record | logs |
| D7 | Rapports (NOTE-Z10 résultats, avancement, STATUS) + commit/push `z10` ; proposition de note INBOX à S1b soumise à Jérôme | fichiers |

## Hors scope Z10

- Toute modification côté MNS (lecture seule stricte).
- Relance de la campagne v2 (abandonnée côté MNS, banc v2 sans effet).
- Chantier alignement de phase (piste ouverte seulement si le
  bit-identique aux transitions devient requis — arbitrage futur).
- Tout changement de code ZOTSynth.

## Résultats (27/12/2026) — exécution de la grille

Run : `python3 scripts/z7/compare_sim_z7.py --out resultats/z10/rapport_comparaison_sim.txt`
(campagne v1 complète, 27 vecteurs, lecture seule MNS).

- **D1 OK** : 27/27 vecteurs comparés, références trouvées partout
  (24 dans `dumps-z1-regen/`, 3 transitions NC-1 dans `z3b/dumps/`) ;
  comptes de samples identiques partout ; 1 vecteur bit-identique
  (silence).
- **D2 — ALERTE** : **0 PLATEAU** (critère Z7 tenu) ; 281 LAG1 ;
  16 H6B ; **3 AUTRE** → hors liste close {H6B, LAG1} = alerte de
  première importance selon la re-règle actée. Verdict outil :
  CONTRADICTION (exit 1) — soumis à arbitrage Jérôme (§ ci-dessous),
  pas reclassé unilatéralement.
- **D3** : les 281 LAG1 sont tous `banc[i]==oracle[i-1]` à une
  transition oracle (par construction du classifieur) ; modèle δ=4
  ticks vérifié en Z9 sur env_shape_00.
- **D4 OK** : les 3 PCMs partiels de `sim-v2/` (env_shape_00/01/02)
  sont **byte-identiques** à v1 (`cmp`) — confirmation indépendante
  « banc v2 sans effet ».
- **D5 OK** : transitions NC-1 — queues identiques (3355 / 2435 /
  2247 samples après le dernier écart) et final **255 = 255 = DAC[31]**
  sur les 3 vecteurs → preuve du patch NC-1 confirmée sur la campagne
  complète.
- **D6 OK** : make test vert (158/58/78/238/113), ZEXALL
  byte-identique à Z1 ; aucun changement du cœur C en Z10.

## Diagnostic des 3 AUTRE (soumis à arbitrage)

Les 3 AUTRE ont une **signature identique** : sample 3
(t = 0,0625 ms, démarrage), oracle = 26, banc = 31, Δ = +5,
oracle[i-1] = 0 — sur les 3 vecteurs de transition NC-1
(env_cont1_vs_cont0, env_retrigger_course, env_retrigger_hold),
première comparaison de ces vecteurs par l'outil Z7 (la campagne
tournait pendant Z7).

Faits établis :
1. **Même valeur banc (31) et même valeur oracle (26) à l'idx 3** que
   l'écart de démarrage accepté (classe H6B) sur les 24 vecteurs
   T1-T3 ; seule la trajectoire pré-démarrage diffère
   (oracle[idx2] = 0 au lieu de 61), donc le test strict du
   classifieur (« banc strictement entre oracle[i-1] et oracle[i] »)
   ne se déclenche pas → AUTRE. **Artefact de classifieur possible.**
2. Les stims z3b écrivent plus tard (1re écriture bus 15,7 µs vs 6 µs ;
   mode enveloppe W08 à 48,6 µs vs 30,9 µs) → le free-run de power-up
   (EP=0, descente rapide depuis l'état de power-up arbitraire) est
   attrapé à un autre stade. Trajectoires : oracle
   (0,0,0,26,13,7,0,…), banc (0,0,0,31,13,7,7,0,…) — convergence dès
   l'idx 4 (13=13, 7=7), idx 7+ identiques ; l'idx 6 est un LAG1
   (banc une étape en retard).
3. Lecture physique : pendant la descente rapide pré-configuration,
   le DUT affiche une étape d'enveloppe de retard à l'idx 3
   (mix 31 = vol 18 vs oracle 26 = vol 17) — **même classe d'offset
   de phase de power-up établie en Z9** (LAG1 = offset constant
   4 ticks, phase arbitraire des deux côtés), manifestée dans le
   transitoire de démarrage.
4. Côté S1b, ces vecteurs sont classés ECART (classe transition,
   0 PLATEAU) dans `conformite-T1-T3.md`, verdict CONFORME 27/27 —
   leur outillage ne les alerte pas.

Recommandation ZOTSynth : ces 3 AUTRE relèvent de la classe
**démarrage / power-up** (offset de phase arbitraire, Z9) et non
d'un défaut fonctionnel — proposer d'étendre la documentation de la
liste close avec une classe « démarrage » explicite (ou d'élargir la
définition H6B qui mentionne déjà « ~1 écart/vecteur au démarrage »)
et de corriger le classifieur Z7 pour reconnaître les deux signatures
de démarrage. **Soumis à arbitrage Jérôme** (re-règle : AUTRE =
alerte de première importance, pas de reclassification unilatérale).

## Arbitrage Jérôme acté (27/12/2026) et verdict final

- **Classe « démarrage » ACCEPTÉE** (Jérôme) : les 3 AUTRE relèvent du
  transitoire de power-up (offset de phase arbitraire des deux côtés,
  Z9), pas d'une contradiction. Liste close étendue côté oracle :
  {H6B, LAG1, DEMARRAGE} ; PLATEAU = contradiction ; AUTRE = alerte de
  première importance hors fenêtre de démarrage.
- **Classifieur Z7 corrigé** (`scripts/z7/compare_sim_z7.py`, branche
  `z10`) : nouvelle classe DEMARRAGE (fenêtre i ≤ 8 échantillons =
  187 µs, transitoire pré-configuration) testée APRÈS PLATEAU/LAG1/H6B
  pour préserver les classes historiques ; AUTRE conservé comme alerte
  hors fenêtre.
- **Re-run pleine campagne après correctif** :
  **0 PLATEAU, 281 LAG1, 16 H6B, 3 DEMARRAGE, 0 AUTRE →
  VERDICT : PAS DE CONTRADICTION** (exit 0). Les 3 anciens AUTRE sont
  exactement les 3 écarts de démarrage des vecteurs z3b ; les comptes
  LAG1/H6B historiques sont inchangés.
- **Note INBOX déposée à S1b** (autorisée par Jérôme) :
  `2026-12-27-info-zotsynth-z10-recroisement-27.md` — recroisement
  27/27, preuve NC-1, banc v2 sans effet confirmé, diagnostic des
  3 écarts démarrage, arbitrage acté, suggestion d'étendre la liste
  close documentée dans CONVENTIONS.md §7.
- D7 : présents rapports (NOTE-Z10, avancement.md, STATUS.md) +
  commit/push `z10`.

## 8. Post-scriptum — réponse MNS/S1b (27/12/2026 ~22:15), point S1b clos

Réponse déposée dans le thread INBOX
`2026-12-27-info-zotsynth-z10-recroisement-27.md` (2 échanges, thread
clos) :

1. **Recroisement Z10 reçu et confirmé des deux côtés** : 0 PLATEAU,
   0 AUTRE sur 27/27 ; verdict S1b CONFORME confirmé indépendamment ;
   preuve NC-1 confirmée sur la campagne complète ; banc v2 sans
   effet confirmé indépendamment (byte-identique).
2. **Classe DEMARRAGE documentée côté MNS** (suggestion §3 appliquée) :
   `CONVENTIONS.md` §7 — liste close étendue à **{H6B, LAG1,
   DEMARRAGE}** avec la fenêtre de démarrage (i ≤ 8 échantillons ≈
   187 µs), rattachement au transitoire de power-up (offset de phase
   arbitraire Z9) et convergence post-configuration ; propagé en spec
   §6ter T1-T3 avec référence Z10. Commit MNS `93d129e`. La
   définition MNS correspond exactement à la fenêtre du classifieur
   Z7 corrigé (branche `z10`).
3. **Note sur les comptes** : les classifieurs ne regroupent pas à
   l'identique (ZOTSynth : 281 LAG1 / 16 H6B / 3 DEMARRAGE ;
   `compare_pcm.py` MNS groupe différemment) — convergent : 0 PLATEAU
   et 0 AUTRE des deux côtés. S1b alignera la taxonomie de
   `compare_pcm.py` avec la classe DEMARRAGE de façon **additive**
   (sans casser les preuves déjà produites).
4. **Point S1b clos des deux côtés.** À noter : commit MNS `93d129e`
   mentionne aussi l'avancement S2a (blocage simulateur résolu :
   iverilog dans la VM) — la réponse S2 au thread Z11 (format
   d'export FPGA pour H2) reste en attente.
