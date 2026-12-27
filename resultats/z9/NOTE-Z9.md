# NOTE-Z9 — Contre-vérification oracle du diagnostic LAG1 (S1b) + arbitrage (a) acté

- Session : Z9, branche `z9` (empilée sur `z8` @ `3724c69`)
- Date : 27/12/2026
- Contexte : diagnostic MNS/S1b `resultats/s1-nc1/diagnostic-LAG1.md`
  (commit MNS `eba217a`) concluant « piste banc v2 invalide, DUT exact,
  **oracle flottant dérive** » (gigue de quantification flottant), avec
  3 options soumises à arbitrage Jérôme : (a) accepter LAG1 qualifié,
  (b) chantier oracle temps entier, (c) comparaison domaine ticks AY.
- Statut : contre-vérification côté oracle (propriétaire de l'oracle),
  puis arbitrage Jérôme acté : **option (a) — accepter le LAG1 comme
  classe documentée avec la cause CORRIGÉE** ; option (b) écartée ;
  note INBOX déposée à S1b (autorisée par Jérôme).

## 1. Ce qui est confirmé (mesures S1b)

- DUT temporellement exact : espacements 48 et 88 × 16384 cycles
  (comptage entier parfait) ;
- banc v2 (capture dernier tick ENA) sans effet : PCM identiques à v1 ;
- offset de capture 0 déjà optimal dans la plage testée ;
- critère Z7 tenu : 0 écart de plateau.

## 2. Ce qui est infirmé (attribution de cause)

Le diagnostic attribue le LAG1 à une « gigue de quantification
flottant » de l'oracle (« oracle flottant dérive »). **C'est faux**,
démontré par instrumentations directes du code oracle réel (`ay.c`
non modifié) :

1. **Harnais tick-par-tick** (`scripts/z9/diag_lag1_oracle.c`) :
   rejoue le stim `env_shape_00` en avançant tick par tick (même
   ordre d'événements que `ay_advance`), journalise chaque pas
   d'enveloppe avec l'index de tick exact. **Validation : PCM produit
   byte-identique à la référence commitée (4801/4801 échantillons,
   diff=0)** — les observations tick-level sont donc fiables.
   Sortie : `resultats/z9/diag_lag1_oracle_env_shape_00.txt`.
   - Pas d'enveloppe oracle aux ticks **2154 + 2048k, parfaitement
     réguliers et entiers** (2154, 4202, 6250, …, 12394, …, 24682,
     …, 47210, …, 63594) — zéro gigue dans le domaine tick.
2. **Erreur d'accumulation flottante mesurée**
   (`resultats/z9/erreur_accumulation_flottant.txt`) : `next_tick_time`
   accumulé par additions de 1/fa en double → erreur max **1,9e-13 s**
   après 175 000 ticks = 3,3e-7 ticks ≈ **9e-9 échantillon**.
   `next_sample_time` : 6,9e-15 s = 3,3e-10 échantillon. Soit
   **~7 ordres de grandeur sous** l'écart LAG1 observé (0,11
   échantillon).
3. **Offset mesuré oracle vs DUT : δ = 4 ticks CONSTANT** sur les
   3 transitions LAG1 :

   | Transition (mix) | Oracle (tick) | DUT (tick ENA, skew mixer −2 cycles déduit) | δ |
   ||---|---|---|---|
   | 116→99 (échantillon 340) | 12394 | 12398 | **4** |
   | 44→37 (échantillon 677) | 24682 | 24686 | **4** |
   | 7→6 (échantillon 1295) | 47210 | 47214 | **4** |

   Un offset **constant** ne peut pas provenir de la représentation
   flottante (dont l'erreur est ~1e-7 tick et non constante en
   magnitude utile).

## 3. Cause réelle établie

Décalage de phase **constant de 4 ticks (256 cycles CLK = 0,11
échantillon)** entre les deux bases de temps — toutes deux entières et
exactes. Le LAG1 ne se manifeste en écart d'1 échantillon que lorsque
le pas d'enveloppe tombe à moins de ~0,11 échantillon après une
frontière d'échantillonnage (3 transitions sur 29 sur env_shape_00) ;
partout ailleurs les deux sides arrondissent au même échantillon
(accords observés partout ailleurs, cohérent avec le modèle).

La phase absolue des compteurs free-running à la mise sous tension est
**arbitraire des deux côtés** : l'oracle initialise `cnt_div`/`env_cnt`
à 0 (`ay_reset`) ; le VHDL du module laisse `env_gen_cnt` **non
initialisé** et n'a **pas de reset** (le tb le confirme : « reset sans
effet »). Sur silicium réel, l'état de power-up est tout aussi
indéfini — **aucune des deux phases n'est normative**.

Remarque sur le balayage d'offset S1b : les pas testés
(−2333, −1166, +1166, +2333 cycles = ±0,5/±1 échantillon) étaient trop
grossiers pour détecter un décalage de 256 cycles (0,11 échantillon) ;
un test à −256 cycles (origine ou capture) n'a pas été fait.

## 4. Arbitrage Jérôme acté (27/12/2026)

- **Option (a) ACTÉE** : le LAG1 est accepté comme classe d'écart
  documentée, **avec la cause corrigée** (offset de phase constant de
  4 ticks entre bases de temps entières, phase de power-up arbitraire
  des deux côtés — PAS une dérive flottante). Critère de conformité Z7
  inchangé : bit-identique sur les plateaux + écarts qualifiés et
  bornés aux transitions. **Aucun changement de code.**
- **Option (b) écartée** : une base de temps entier côté oracle ne
  supprimerait pas le LAG1 (l'oracle est déjà entier-exact dans le
  domaine tick ; la cause est un offset de phase, pas la
  représentation). Coût certain (refonte `ay_advance` /
  `next_tick_time` / `next_sample_time` + régénération et
  re-baseline SHA256 des 24 dumps), gain nul attendu.
- **Option (c)** non retenue à ce stade (vue diagnostic en domaine
  ticks afficherait l'offset de 4 ticks directement ; dumps ×36).
- Piste restante si le bit-identique aux transitions est un jour
  requis : **alignement de phase** — identifier l'origine des
  256 cycles (phase ENA / init des compteurs du tb côté S1b, ou phase
  compteurs oracle) et arbitrer quelle convention de phase retenir.
  À arbitrer à ce moment-là, pas maintenant.

## 5. Actions menées

- Preuves sauvegardées : `scripts/z9/diag_lag1_oracle.c`,
  `resultats/z9/diag_lag1_oracle_env_shape_00.txt`,
  `resultats/z9/erreur_accumulation_flottant.txt`.
- Note INBOX déposée à S1b (nouveau thread) :
  `2026-12-27-info-zotsynth-z9-contre-verif-lag1.md` — contre-vérification
  chiffrée, correction de l'attribution de cause, suggestion du test
  à −256 cycles, arbitrage (a) acté communiqué.
- Rapports : présente NOTE, `avancement.md`, `STATUS.md`.
- Non-régression : aucun changement du cœur C (harnais externe
  uniquement) ; make test / ZEXALL inchangés par construction (aucun
  fichier du cœur touché).

## 6. Post-scriptum — réponse MNS/S1b (27/12/2026 ~21:15), point clos

Réponse déposée dans le thread INBOX
`2026-12-27-info-zotsynth-z9-contre-verif-lag1.md` (2 échanges, thread
clos) :

1. **Contre-vérification Z9 reçue et acceptée** — l'instrumentation
   directe « tranche proprement » ; mesures S1b confirmées au cycle près
   (cycles DUT = ticks ENA oracle + skew mixer 2 cycles).
2. **Attribution de cause infirmée par S1b lui-même**, erreur
   méthodologique documentée (addendum R7 au diagnostic, sans réécrire
   l'initial) : la « dérive oracle » était déduite des espacements
   d'indices d'échantillons PCM (56/57 → 7,9753 périodes), artefact du
   sous-échantillonnage 48 kHz, pas une mesure de la base de temps.
   Leçon retenue côté MNS : mesurer la base de temps dans le domaine
   tick, jamais la déduire d'échantillons sous-échantillonnés.
3. **Cause corrigée propagée** : spec §6ter + CONVENTIONS.md §7 mis à
   jour (offset de phase constant 4 ticks, power-up arbitraire des deux
   côtés, aucune phase normative). Arbitrage Jérôme repris tel quel
   (option a cause corrigée, option b écartée — gain nul attendu).
4. **Test −256 cycles non suivi pour l'instant** : l'arbitrage acté est
   « aucun changement de code » ; l'origine des 256 cycles n'a d'intérêt
   que si le bit-identique aux transitions devient requis (piste
   alignement de phase, à arbitrer à ce moment-là — le test −256 cycles
   en sera le premier geste).
5. **Point clos côté MNS.** À noter : l'addendum du thread Z7 (19:30,
   antérieur à la contre-vérification) contient encore l'attribution
   « gigue flottante » et une note « réouverture oracle temps entier sur
   déclencheur S2 » — supersédés par la réponse Z9 (21:15) ; nettoyage
   éventuel côté MNS (frontière lecture seule pour ZOTSynth).

Chapitre LAG1 clos des deux côtés : classe documentée avec cause
corrigée, critère Z7 (0 plateau) tenu, aucun changement de code.
