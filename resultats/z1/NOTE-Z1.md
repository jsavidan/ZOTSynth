# NOTE-Z1 — AY-3-8912 minimal : hypothèses, attendus, grille de verdict

Jalon Z1, branche `z1`. Écrite AVANT toute implémentation (R1 transposé).
Session : 27/12/2026, agent dev. Arbitrages Jérôme requis : voir §5.

## 1. Objectif (brief Z1)

- AY sur les ports $FFFD (select registre) / $BFFD (donnée), y compris sur
  le modèle 48K (48K+AY ; pas de paging 128K nécessaire pour l'oracle).
- Émulation fidèle à la baseline normative spec §6 : fT, fN, fE, 16 formes
  d'enveloppe, CONT=0 = course unique puis maintien au niveau final.
- Sortie audio : buffer brut mono des 3 canaux mixés, génération
  échantillon par échantillon, export PCM brut.
- Livrable critique : dumps PCM de référence (enveloppes, bruit, balayages
  de tons) horodatés et rejouables, pour les tests T1-T3 du chantier FPGA S1.
- Tout derrière drapeau : sans activation, ZOT bit-identique à l'original.

## 2. Constats préliminaires (preuves)

### 2.1 Le core MiST implémente un YM2149, pas un AY-3-8912 strict

- `spectrum-core/zxspectrum.sv:943-954` : le PSG est instancié via
  `turbosound` (dual AY, AY1 sélectionné après reset) ;
  `turbosound.sv` instancie `YM2149` avec `I_STEREO(1'b0)` (mono) et
  **sans generic map** → `MIXER_VOLTABLE='0'` (défaut) = **mixage linéaire**
  (somme des 3 canaux), `I_SEL_L` non câblée → défaut `'1'`.
- `YM2149.vhd` (717 lignes) : table DAC 32 entrées « measured outputs from
  a real chip for a single isolated channel into a 1K load » (commentaires
  l.47-56) ; enveloppe 5 bits (32 niveaux) ; comment l.50 : « the envelope
  volume is 5 bit ».
- Wikipedia EN (AY-3-8910) : le YM2149F a « a selectable clock divider pin
  and a **double-resolution and double-rate volume envelope table** » vs
  l'AY-3-8910 ; pin 26 (SEL) « could halve the master clock if pulled low »,
  non câblée = tiré au haut en interne. Et : « An unofficial VHDL
  description based on the YM2149 is freely available for use with FPGAs »
  — c'est ce `YM2149.vhd`.
- Horloge : `zxspectrum.sv:256,283` `ce_psg <= !counter[5:0] & ~pause;`
  (counter 6 bits sur clk_sys) ; commentaire « 1.75MHz » → clk_sys = 112 MHz,
  ce_psg = 112/64 = **1,75 MHz**. C'est le rôle que joue la constante
  paramétrique fA de l'oracle (défaut acté : 1 773 450 Hz, réarbitrage
  après MNS/S1).

### 2.2 Timing dérivé du VHDL (SEL=1 → préscalaire /8)

- `p_divider` : `ena_div` à fA/8 ; `ena_div_noise` à fA/16.
- Ton (`p_tone_gens`) : bascule toutes les TP pulses ena_div (TP=0 traité
  comme 1) → **fT = fA/(16·TP)** ✓ formule classique.
- Bruit (`p_noise_gen`) : LFSR 17 bits, feedback `poly17(0)^poly17(2)^zero`,
  décalage toutes les NP pulses ena_div_noise (NP=0 traité comme 1,
  sortie = poly17(0)) → **fN = fA/(16·NP)** ✓ formule classique.
- Enveloppe (`p_envelope_freq`+`p_envelope_shape`) : pas toutes les EP
  pulses ena_div (EP=0 traité comme 1) → cadence de pas fA/(8·EP),
  32 pas/cycle → **cycle = 256·EP/fA**, c.-à-d. fE = fA/(256·EP) en
  fréquence de cycle ✓ cohérent avec la datasheet AY-3-8910 (clock/256
  puis /EP, vérifié sur archive.org, texte intégral datasheet) et avec le
  « double-rate » du YM2149 (32 pas deux fois plus rapides que les 16 pas
  de l'8910, même durée de cycle).
- Écriture de R13 → `env_reset` une cycle clk_sys → redémarrage enveloppe
  (appliqué immédiatement dans l'oracle, écart < 1/fA documenté).
- Index de registre : `p_wdata`/`p_rdata` utilisent `addr(3 downto 0)` →
  **4 bits effectifs** (confirme l'anticipation spec §6bis : le latch 8
  bits devra être élargi côté SPA pour Z2/S3).
- Mixage : `chan_mixed = (tone_dis | tone_op) & (noise_dis | noise_op)` ;
  amplitude : vol fixe → `amp = (vol==0 ? 0 : vol*2+1)` (niveau 31 env =
  niveau 15 ton), vol env (bit4=1) → `amp = env_vol` ; `dac_amp = TABLE[amp]`
  (table 32 entrées) ; mono : **mix = dac_amp(A)+dac_amp(B)+dac_amp(C)**,
  0..765 (10 bits), puis sigma-delta DAC vers la broche (le bypass debug
  T1-T3 se situe en amont du sigma-delta).

### 2.3 FINDING — formes d'enveloppe 4-7 (CONT=0, ATTACK=1) du VHDL

Simulation Python de la transcription fidèle de `p_envelope_shape`
(archive : `resultats/z1/env_sim.py`, sortie : `resultats/z1/env_sim_sortie.txt`) : pour les formes 4-7, env_vol
monte 0→31 puis **wrappe à 0 et maintient à 0** (condition d'arrêt
`is_top` au lieu de `is_top_m1` — la branche CONT=1/HOLD=1/ALT=0, forme 13,
utilise correctement `is_top_m1` et maintient à 31).

- Spec §6 (normative projet) : « CONT=0 = course unique puis maintien au
  **niveau final** » → pour une course montante, niveau final = max (31).
- Formes 0-3 (descendantes) : VHDL maintient à 0 = niveau final ✓ conforme.
- Formes 9/11/13/15 : simulation conforme au comportement canonique
  (9 : tient à 0 ; 11 : tient à 31 après saut ; 13 : tient à 31 ;
  15 : saut à 0 puis tient à 0).
- → Écart probable VHDL vs spec sur les formes 4-7 uniquement. À arbitrer
  (§5, Q1) : l'oracle suit la spec (révélant l'écart FPGA en S1) ou
  réplique le VHDL.

### 2.4 Points d'injection dans ZOT (vérifiés en Z0)

- `zx_io_read`/`zx_io_write` (spectrum.c:217/253) : $FFFD/$BFFD tombent
  aujourd'hui dans « port non attaché → 0xFF » / ignoré.
- Cœur Z80 à pointeurs de fonction (`z80.h:111-112`).
- Décodage retenue pour l'oracle : exactement $FFFD (select) / $BFFD
  (data), sous drapeau (brief Z1). Le core utilise un décodage partiel
  (A15=1, A1=0, A0=1, A14 sélectionne select/data) — sous-ensemble
  compatible ; écart documenté.
- Lectures : oracle calé sur le core (lecture $FFFD → données AY selon
  `p_rdata` avec masquages ; lecture $BFFD → 0xFF) ; sémantique fine à
  revérifier en Z2 (registres STATUS/ID de la SPA-8913).

## 3. Hypothèses de modèle (tranché par le contexte, sauf veto)

- H1. fA = 1 773 450 Hz, **constante unique paramétrique** (jamais codée en
  dur dans les formules), défaut acté le 27/12/2026, réarbitrage après S1.
- H2. Machine : 48K+AY, AY unique mono (turbosound dual AY hors scope Z1,
  à réexaminer si besoin S5).
- H3. Ports : $FFFD/$BFFD exactement, AY attaché seulement si drapeau
  activé ; sans drapeau, comportement bit-identique ZOT original.
- H4. Sortie oracle = valeur du mixeur linéaire (somme des 3 dac_amp,
  entiers exacts 0..765) échantillonnée à fs paramétrique (défaut proposé
  48 000 Hz), convention d'échantillonnage documentée (valeur de l'état
  après tous les ticks AY de temps ≤ t_n).
- H5. Simulations en double précision (principe oracle) ; la table DAC et
  le mixage sont des entiers exacts, donc représentables sans perte.
- H6. Simplifications documentées vs VHDL : (a) env_reset appliqué
  immédiatement à l'écriture R13 (VHDL : au prochain front clk_sys,
  écart < 1/fA) ; (b) mixage calculé par échantillon depuis l'état
  courant (VHDL : somme multiplexée par phases cnt_div, skew de quelques
  ticks fA entre canaux — invisible à fs ≪ fA/4) ; (c) init LFSR bruit et
  bascules ton à 0 (le VHDL n'a pas de reset sur ces registres — point à
  vérifier en S1).

## 4. Attendus / grille de verdict (pré-enregistrée, R11)

| # | Attendu | Preuve exigee | Si KO |
|---|---|---|---|
| V1 | Sans drapeau AY : ZOT bit-identique (ZEXALL 67/67, make test vert, sorties identiques) | `git diff main` limité aux fichiers ajoutés + passes rejouées | Bloquant jalon |
| V2 | fT mesuré sur dump = fA/(16·TP) à ±1 sample près | dump balayage de tons + mesure | Revoir time base |
| V3 | 16 formes d'enveloppe conformes à la norme arbitrée (Q1) | dumps des 16 formes + comparaison séquence env_vol attendue | Revoir transcription |
| V4 | CONT=0 : course unique puis maintien (niveau final selon Q1) | dump forme 0 et forme 4 | idem |
| V5 | Bruit : LFSR 17 bits, période fA/(16·NP) | dump bruit + autocorrélation/période mesurée | Revoir LFSR |
| V6 | Dumps rejouables : même script → même PCM (SHA256 identique) | double exécution comparée | Bloquant livrable |
| V7 | ZEXALL toujours vert après intégration | passe `./z80_test --zexall` | Bloquant (principe non négociable) |
| V8 | Build `make` trivial, libc seule pour le cœur, mode headless fonctionnel | `make clean && make` | Bloquant |

Discriminants pré-enregistrés : Q1 (norme formes 4-7) détermine si T1-T3
révéleront ou masqueront l'écart VHDL en S1 ; Q2 (modèle YM2149 vs 8912)
détermine la table DAC et la résolution d'enveloppe des vecteurs ; Q3
détermine la chaîne de génération des dumps (et donc ce qui est validé
de bout en bout) ; Q4 détermine le contrat de comparaison bit à bit avec
le bypass FPGA.

## 5. Arbitrages Jérôme (27/12/2026, session Z1) — ACTÉS

- **Q1 + clarification (décisif)** : **la spec §6 est normative sur la
  SÉMANTIQUE FONCTIONNELLE.** L'oracle maintient les formes 4-7 à 31
  (course unique puis maintien au niveau final). Les dumps T1-T3 révéleront
  l'écart du bypass FPGA en S1, traité comme **NON-CONFORMITÉ DU MODULE**,
  corrigée par patch isolé (et re-baseline MD5), jamais comme comportement
  de référence. La règle « égalité avec le bypass » ne s'applique qu'au
  **MODÈLE ANALOGIQUE** (table DAC mesurée, mixage 0..765, cadences) :
  « ne réinvente pas l'analogique, copie le module » ; elle ne dit pas
  « toute implémentation, même buguée, devient la norme ». L'égalité
  oracle/FPGA redevient vraie sur TOUT après le correctif S1.
  **Précédent décisif** : bug exact de l'AT2150A côté MSS — non-conformité
  (4) d'audio.c, « formes CONT=0/ATT=1 (0x4..0x7) incorrectes, doivent
  monter puis rester au max », identifié en revue, corrigé en C2. Le module
  PSG du core Spectrum hérite vraisemblablement de la même descendance
  erronée ; le correctif C2 se transposera presque tel quel.
  **Deux autorités** : (1) analogique (DAC, mixage) → le module prime
  (mesures de puce réelle, substrat FPGA) ; (2) fonctionnel (formes,
  CONT=0) → la spec prime (comportement défini, arbitré, déjà bataillé sur
  l'AT2150A). L'égalité avec le bypass est le **critère de conformité**,
  jamais la source de la norme.
- **Q2** : l'oracle réplique le module PSG du core Gyurco **tel quel** pour
  l'analogique : enveloppe 32 niveaux double-cadence (YM2149), table DAC
  32 entrées **copiée verbatim** du source du module (pas re-mesurée, pas
  remplacée par une formule), mixage linéaire mono somme des 3 canaux
  0..765 exactement comme le chemin de sortie du core, fT/fN/fE selon les
  formules de la spec avec les constantes câblées dans le module.
  « AY-3-8912 » reste le nom canonique uchronique ; le comportement de
  référence est le module du core (pour l'analogique).
- **Q3** : dumps générés par **programmes Z80** (octets assemblés à la
  main, documentés) exécutés sur la 48K+AY émulée, PCM capturé échantillon
  par échantillon ; script archivé à côté du PCM pour rejouabilité FPGA.
  Pas d'assembleur requis en Z1 (décision assembleur reportée à Z3).
- **Q4** : **u16le mixeur + sidecar metadata = SEULE convention d'export**
  du projet. (1) Point de comparaison T1-T3 = mixeur brut (entiers
  0..765), export sans normalisation → contrat trivial octet à octet.
  (2) Le float64 est un **artifact de calcul**, jamais un format d'export :
  en Z2 la chaîne filtre consomme les mêmes entiers u16le (convertis en
  double en mémoire) et le point d'export Z2 est de nouveau entier (sortie
  Q2.30 ramenée à la résolution DAC, u16le + sidecar propre). On compare
  toujours des entiers à des entiers aux frontières. (3) Sidecar
  **obligatoire**, champs minimaux : fA, fs, SHA256 du .pcm, commande ou
  script exact, date, commit du fork — un vecteur sans sidecar complet est
  **non conforme**. (4) Aucune normalisation [-1,1] nulle part ; un WAV
  normalisé serait une DÉRIVATION à la demande, jamais le master.
  fs défaut 48 000 Hz, paramétrique (fs réelle du core mesurée en S1).
- **Q5** : **push au fil de l'eau** sur jsavidan/ZOTSynth (branche z1).

## 6. Suivi spec

- ~~La copie MNS de la spec est inchangée à ce jour (MD5
  `50b590c176bcb2b5060ca8cb233de90a`)~~ — **MIS À JOUR le 27/12/2026
  (action G4 de la session Z6)** : la spec a été amendée côté MNS
  (précision §6 analogique/fonctionnel, §3bis polling serré
  obligatoire + arbitrages A/B, §6ter claim sur le replay —
  arbitrages A/B/C actés par Jérôme, commit MNS `8a0d091`).
  **Nouveau MD5 : `0517ba23f499ae1d9f6cd4c2e5ce461b`**
  (était `50b590c176bcb2b5060ca8cb233de90a`). Addendum associé :
  `/Volumes/Fichiers 2/MNS/specs/ADR-T9-latence-drain.md`
  (protocole T9 redéfini T9a-T9e). Les arbitrages de session
  ci-dessus restent consignés dans cette NOTE pour l'historique.

## 7. Résultats d'exécution (27/12/2026, session Z1) — grille V1-V8

| # | Attendu | Résultat mesuré | Preuve |
|---|---|---|---|
| V1 | Sans drapeau : bit-identique | **OK** — hooks tous derrière `zx->ay != NULL` (défaut NULL) ; suites d'origine inchangées ; log ZEXALL **SHA256 identique à Z0** | `make test` : 158/158, 58, 78/78 (identiques Z0) ; `resultats/z1/zexall-z1.log` SHA256 `8a3ef15f…a46d` = `resultats/z0/zexall-z0.log` |
| V2 | fT = fA/(16·TP) | **OK** — 5 tons mesurés à 0,00–0,02 % d'erreur (13852,0 / 1731,7 / 438,1 / 110,8 / 27,1 Hz) + test unitaire comptage de ticks | `resultats/z1/analyse_dumps.txt` section D ; `ay_test` 145/145 |
| V3 | 16 formes conformes | **OK** — séquences exactes vs générateur indépendant (`gen_expected_env.py`) + contrôles PCM (extrêmes, tenue, sens de course) | `ay_test` ; `analyse_dumps.txt` section C |
| V4 | CONT=0 maintien niveau final | **OK** — formes 0-3 tenues à 0, **formes 4-7 tenues à 255 (DAC[31])** dans les PCM : verdict Q1 prime mesurable dans les vecteurs | `analyse_dumps.txt` section C ; dumps `env_shape_04..07` |
| V5 | fN, fE | **OK** — comptage de ticks : 1 décalage LFSR / 16·NP ticks, 1 pas env / 8·EP ticks ; bruit PCM : 312 transitions pour ~691 décalages attendus (bornes statistiques) | `ay_test` ; `analyse_dumps.txt` section E |
| V6 | Dumps rejouables | **OK** — double exécution : 24/24 SHA256 PCM identiques | vérification scriptée (run_dumps.sh rejoué dans /tmp) |
| V7 | ZEXALL vert | **OK** — 67/67 groupes, EXIT=0, 46 734 975 782 T-states, 52 s | `resultats/z1/zexall-z1.log` |
| V8 | Build trivial, libc seule | **OK** — `make clean && make all` : 0 warning, 8 binaires ; cœur AY = ay.c (libc seule) | sortie `make all` |

**Incident de session (corrigé, consigné)** : le parseur d'aydump tronquait
les lignes hex > 899 caractères (`sscanf %899[^\n]`) — tone_sweep chargé à
300/895 octets, PC dérivant dans les NOP puis le ROM (faux plateau 71,4 Hz).
Diagnostiqué par trace PC/registres, corrigé (parseur réécrit, détections
dեբordement), dumps régénérés, analyse 423/423. Leçon : valider la taille
chargée vs taille script (détection ajoutée).

**Conformité sidecars (Q4)** : 24/24 sidecars complets (champs requis,
SHA256 recalculé identique, samples cohérents) — 360 contrôles section A.

**Points ouverts transmis à S1/Z2** :
- Finding formes 4-7 du module (VHDL) : non-conformité attendue côté FPGA
  en S1, correctif C2 MSS transposable (patch isolé + re-baseline MD5).
- Init LFSR/tons sans reset dans le VHDL (H6c) : à mesurer en S1 (peut
  faire diverger les transitoires de setup des dumps).
- Index registre 4 bits dans le VHDL : élargissement requis pour Z2/S3
  (spec §6bis) — l'oracle a `index_mask` paramétrique (0x0F en Z1).
- fs réelle du chemin audio du core et horloge AY effective : mesures S1 ;
  constantes paramétriques de l'oracle (fA défaut 1773450 Hz, fs 48000 Hz).
- Simplifications H6a/H6b (env_reset immédiat, mix par échantillon) :
 écarts < 1/fA et skew de quelques ticks — à confronter au bypass en S1.
