# NOTE-Z2 — Registres étendus $10-$19 + chaîne filtrée SVF TPT (double)

Jalon Z2, branche `z2` (depuis `z1` HEAD `4f1f456`). Écrite AVANT
implémentation (R1 transposé). Session : 27/12/2026, agent dev.
Arbitrages Jérôme requis : voir §6.

## 1. Objectif (brief Z2)

- Décode étendu de l'index de registre sur **8 bits** : registres
  $10-$19 de la spec SPA-8913 §2-§4 (défauts de reset, lectures hors
  carte = 0, écritures ignorées, CLIP sticky).
- Chaîne en **double** : mix 3 canaux → filtre **SVF TPT** (LP/BP/HP par
  CONFIG) → **VOLUME** post-filtre. Coefficients fc/Q conformes à la spec,
  calculés en double, **sans saturation** (l'oracle voit tout ; un flag
  CLIP remonte si la chaîne FPGA saturerait).
- Export **PCM filtré à côté du PCM brut** pour la comparaison bit à bit.
- Tout derrière drapeau (mode SPA) : sans activation, comportement
  bit-identique à Z1 (et à l'amont).

## 2. Sources normatives lues (preuves)

- Spec SPA-8913 rév. 0.1 §2-§4, §5, §6bis :
  `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` (MD5 `50b590c1…`).
- Spec AT2150A (formules reprises « tels quels » par SPA §6bis) :
  `/Users/jerome/STonSynth/at2150a-spec.md` — §5.2 mapping fc,
  §5.3 mapping Q, §5.5 algorithme SVF TPT, §5.6 arithmétique Q2.30,
  §5.7 conversion d'entrée, §5.8 capture atomique, §4.5 CLIP, §4.10 VOLUME.
- Modèle de référence STonSynth `tools/at2150_model.py` (arithmétique
  « fpga » bit-exacte) et `include/at2150.h` : sémantique d'exécution
  figée, mirror de `machine/audio.c` :
  - mul Q2.30 : produit étendu, division entière par 2^30 (**troncature
    vers zéro**), saturation [-4 ; 4−2^-30] **avec CLIP** ;
  - v3 = sat(x−ic2) ; v1 = sat(mul(a1,ic1)+mul(a2,v3)) ;
    v2 = sat(ic2+mul(a2,ic1)+mul(a3,v3)) ;
    ic1 = sat(2v1−ic1) ; ic2 = sat(2v2−ic2) ;
  - LP→y=v2, BP→y=v1, HP→y=sat(x−mul(k,v1)−v2), **MODE=3 → LP** (défaut
    du switch C) ;
  - y = mul(y, gain), gain_q30 = volume << 24 (v/64 exact) ;
  - sortie : décalage **arithmétique** (floor) + saturation, saturation →
    CLIP ; capture atomique des paramètres à la frontière d'échantillon ;
    changement de mode **ne réinitialise pas** les intégrateurs.

## 2bis. Entrées normatives MNS/S1 (ADR actés 27/12/2026, via INBOX MNS)

Déposées dans `/Volumes/Fichiers 2/MNS/specs/INBOX/2026-12-27-actions-zotsynth-z2.md`
après les ADR actés par Jérôme côté MNS/S1 (audit
`/Volumes/Fichiers 2/MNS/resultats/s1-ref/baseline-audit.md`) :

- **ADR-HORLOGE (ACTÉ)** : fA oracle **1 773 450 → 1 750 000 Hz**
  (ce_psg = clk_sys/64 = 112 MHz/64, mesure S1
  `resultats/s1-ref/clocks-analysis.md`). **Appliqué** : `AY_DEFAULT_FA`
  = 1750000, générateur de scripts et analyse alignés ; **24 dumps Z1
  régénérés** dans `resultats/z2/dumps-z1-regen/` (sidecars à jour,
  manifeste `SHA256SUMS.txt`, analyse 423/423
  `resultats/z2/analyse_dumps_z1_regen.txt`, rejouabilité 24/24).
  Action 3 de l'ADR : **LUT/filtre à fs = 1 750 000 Hz** — voir §4bis.
- **ADR-NC2 (ACTÉ, option B)** : interception dans `zxspectrum.sv` en
  amont du PSG, `YM2149.vhd` inchangé. Oracle : mode SPA à décodage
  **index 8 bits** (`index_mask` 0xFF) avec carte $00-$19 ; mode Z1
  conserved (wrap 4 bits, bit-identique). Appliqué dans la conception
  §3.
- **ADR-NC3 (ACTÉ)** : LFSR `bit0^bit2` conservé — **aucune action**
  (oracle Z1 déjà conforme, vérifié `ay.c`).
- **NC-1** : déjà arbitré Z1/Q1 — **aucune action** (formes 4-7 à 31).
- **NC-4** (init LFSR/tons sans reset) : audit confirme init FPGA
  déterministe à 0 au power-cycle MiST = init oracle (H6c) → pas de
  divergence attendue ; documenté.
- Réponse déposée dans l'INBOX MNS (canal inter-agents prévu par son
  README) avec un **point d'attention fs filtre** (§4bis) soumis à
  confirmation Jérôme.

## 3. Carte des registres SPA-8913 (spec §2) et conventions proposées

| Reg | Accès spec | Défaut | Proposition oracle (sauf veto §6) |
|---|---|---|---|
| $10 CONFIG | W (bits 7:3, 0 réservés lus 0) | $00 | MODE = bits 2:1 ; écriture pleine, bits réservés ignorés ; **lecture → 0** (colonne W stricte, voir Q4) |
| $11 CUTOFF | W (0..127, >127 ignoré) | 127 | écriture >127 rejetée (registre inchangé) ; lecture → 0 |
| $12 RESONANCE | W (0..15) | 0 | bits 7:4 masqués à l'écriture (ligne AT2150A) ; lecture → 0 |
| $13 VOLUME | W (0..127, gain v/64) | 64 | écriture >127 rejetée ; lecture → 0 |
| $14 réservé | — | — | non câblé : lecture → 0, écriture ignorée |
| $15 STATUS | R | bit0=0 | bit0 = 0 constant ; bit1 = CLIP sticky, **auto-effacé à la lecture (seul ce bit)** |
| $16 ID | R | $89 | lecture = $89 |
| $17 REV | R | $01 | lecture = $01 |
| $18 MDATA | R/W | — | voir Q3 (UART idle en Z2) |
| $19 MSTATUS | R | $00 | voir Q3 |
| hors carte ($1A-$FF) | — | — | lecture → 0, écriture ignorée (spec §3) |

Décode index : mode SPA → index = latch **8 bits** (registres 0-15 = baseline
AY, 16-25 = SPA, au-delà hors carte) ; mode Z1 (non SPA) → wrap 4 bits
in change (`index_mask`, déjà paramétrique). Le VHDL du core a un index
4 bits (`addr(3 downto 0)`) : **finding S1/S3 déjà consigné** (spec §6bis) —
l'oracle SPA modélise la puce cible, pas le core actuel.

## 4. Chaîne filtrée — modèle proposé (double)

- **Cadence** : voir §4bis — filtre à **1 pas TPT par tick AY**
  (fA = 1 750 000 Hz, ADR-HORLOGE action 3 + verdict fs S1), coefficients
  calculés à fs = fA ; export décimé à fs_export paramétrique.
- **Coefficients** (double, recalculés à chaque frontière d'échantillon
  depuis le triplet capturé — capture atomique spec §4/§5.8) :
  - fc(c) = 40 × 300^(c/127) Hz (spec AT2150A §5.2, reprise SPA §6bis) ;
  - Q(r) = 0,5 + 3,5·r/15, k = 1/Q (§5.3) ;
  - g = tan(π·fc/fs), a1 = 1/(1+g(g+k)), a2 = g·a1, a3 = g·a2 (§5.5).
- **Normalisation entrée/sortie — dérivation** (domaine SPA = mix 0..765,
  rail Q2.30 ±4 ; propriétés de calibration AT2150A à préserver :
  (i) pas de saturation permanente à résonance max seule (FS×4 < 4) ;
  (ii) CLIP nominal à résonance max + volume max (FS×4×127/64 > 4)) :
  **<<20 est l'UNIQUE décalage entier satisfaisant (i) et (ii)**
  (FS = 765/1024 = 0,747, headroom 5,35× ; <<19 échoue (ii), <<21 échoue
  (i)) — dérivation chiffrée consignée en session.
  - entrée : **x_q30 = mix << 20** (x_réel = mix/1024) ;
  - sortie : **y_int = y_q30 >> 20** (décalage arithmétique = floor,
    ligne AT2150A « out = y >> 14 arithmétique »), saturé à la plage
    d'export. Gain unitaire → y_int = mix : **la grille d'export est
    identique aux unités DAC/mix des dumps bruts Z1** (pleine échelle
    3 canaux = 765), avec excursion bipolaire (BP/HP, ringing) jusqu'aux
    rails representée en s16.
- **Pas de saturation dans le calcul double** (l'oracle voit tout) ;
  le flag CLIP est calculé par checkpoints contre les rails Q2.30 — voir Q2.
- **Filtre toujours actif** en mode SPA (pas de bit EN, spec §4) ;
  intégrateurs remis à zéro au reset puce uniquement ; changement de MODE
  ne réinitialise pas les intégrateurs (ligne AT2150A §5.8).
- **Double export par dump** : `<name>.pcm` = mix brut pré-filtre
  (u16le, **= port de bypass debug de la spec §5** — « port de simulation
  routant le DAC AY brut ») ; `<name>_filt.pcm` = sortie chaîne filtrée
  (format voir Q1) + sidecars. En mode SPA, le PCM brut d'un même script
  doit être **bit-identique au dump Z1** correspondant (preuve
  oracle-interne de la non-régression baseline, spec §5).

## 4bis. Cadence du filtre oracle (conséquence ADR-HORLOGE action 3)

`clocks-analysis.md` (S1) verdict : **AUDIO_FS_HZ = 1 750 000 Hz** — le
signal PSG (psg_left/right) est mis à jour à ce_psg ; « la fs pertinente
pour le filtre SVF de la SPA-8913 est 1,75 MHz », recommandation filtrer
à 1,75 MHz en amont du mixeur audio. ADR-HORLOGE action 3 (actée) :
LUT Q2.30 à fs = 1 750 000 Hz.

Conséquence pour l'oracle Z2 (**arbitrage Jérôme acté 27/12/2026 17:00**,
INBOX `2026-12-27-reponse-cadence-svf.md`, ADR
`MNS/specs/ADR-SVF-comparaison-tolerance.md` — cadence validée, point de
comparaison = **option B : après décimation, avec tolérance**) :
- **Filtre à 1 pas TPT par tick AY** (cadence = fA = 1 750 000 Hz),
  coefficients g/a1/a2/a3/k calculés à **fs = fA** ;
- entrée du filtre à chaque tick : x = mix courant << 20 (sample-and-hold,
  scaling Q1 inchangé — les propriétés de calibration sont indépendantes
  de fs) ;
- **export décimé** à fs_export paramétrique (défaut 48 000 Hz) : le
  sidecar documente fs_filter (1 750 000) et fs_export distincts + phase
  de décimation (valeur tenue au dernier pas ≤ t_k, même convention que
  l'échantillonnage Z1) ;
- **point de comparaison acté (option B)** : comparaison des exports PCM
  à fs_export **après décimation, avec tolérance** (pas d'alignement au
  sample près oracle/FPGA) ; métriques = erreur absolue max par échantillon
  (±N LSB) et/ou RMS relatif par vecteur, tolérance chiffrée à acter dans
  la NOTE S2 (R1/R11) avant le premier build filtré, possiblement plus
  large aux fréquences de coupure élevées (arrondi Q2.30 vs double) ;
- l'oracle produit les métriques d'écart via `scripts/compare_pcm.py`
  (max abs + RMS relatif entre deux exports PCM s16le) ;
- **bit-identique T1-T3 préservé** (bypass debug, DAC brut) — sans rapport
  avec la décimation du filtre.


## 5. Hypothèses (tranché par le contexte, sauf veto)

- H1. Défauts reset SPA (spec §2) : CONFIG=$00 (LP), CUTOFF=127,
  RESONANCE=0, VOLUME=64, STATUS bit1=0, intégrateurs vides, CLIP=0.
  (Diffèrent de l'AT2150A — CUTOFF défaut 80 — la spec SPA prime.)
- H2. VOLUME appliqué en double : y × (v/64), capture atomique avec le
  triplet ; pas de saturation dans le calcul, CLIP par checkpoints (Q2).
- H3. Le mode SPA est activé par drapeau (construction/outil) ; hors mode
  SPA, ay.c reste le modèle Z1 strict (wrap 4 bits, pas de filtre).
- H4. aydump Z2 : double export (brut + filtré) + **reglog** (trace des
  lectures/écritures de registres étendus avec index d'échantillon) dans
  le sidecar ou fichier `<name>.reglog` — nécessaire pour vérifier T4
  (détection ID/REV/hors-carte) et T7 (CLIP sticky + auto-effacement).
- H5. Vecteurs Z2 proposés (voir Q5) : non-régression raw (24 scripts Z1
  rejoués en mode SPA), point de contrôle spec §5 (CUTOFF=127/RES=0/
  VOL=64/LP), balayages CUTOFF × LP/BP/HP et RESONANCE (T5), dump CLIP
  (T7), dump détection (T4).

## 6. Arbitrages Jérôme (27/12/2026, session Z2) — ACTÉS

- **Q1** : export filtré **s16le signé** + scaling **x = mix << 20 /
  y = y >> 20** (décalage arithmétique). Grille = unités DAC/mix
  (pleine échelle 3 canaux = 765, mêmes nombres que les dumps bruts) ;
  sidecar champ « format » documenté.
- **Q2** : détection CLIP par **checkpoints double contre les rails
  Q2.30** [-4 ; 4−2^-30] aux points figés (produits, v3/v1/v2, ic1/ic2,
  HP, gain, conversion de sortie) ; convention de bord : strictement
  au-delà du rail → CLIP, cas à ±1 LSB documentés comme ambigus.
- **Q3** : **$18/$19 câblés en Z2 avec sémantique UART idle** (MSTATUS
  lu = $00, MDATA lu = 0, écriture MDATA acceptée et droppée,
  « transport en Z3 » documenté).
- **Q4** : pack conventions **acté** — (a) lectures registres W
  ($10-$13) → 0 ; (b) MODE=3 → LP ; (c) RESONANCE bits 7:4 masqués à
  l'écriture ; (d) $14 réservé : lecture 0, écriture ignorée.
- **Q5** : ensemble de vecteurs **(a)-(e) + reglog** acté (non-régression
  raw 24 scripts, point de contrôle §5, balayages T5, CLIP T7, détection
  T4).

## 7. Grille de verdict pré-enregistrée (R11)

| # | Attendu | Preuve exigée |
|---|---|---|
| W1 | Hors mode SPA : bit-identique Z1 (ZEXALL log SHA256 identique, make test vert, dumps Z1 rejouables identiques) | passes rejouées + SHA256 |
| W2 | En mode SPA, PCM brut d'un script Z1 = bit-identique au dump Z1 (non-régression baseline, spec §5) | comparaison SHA256 24/24 |
| W3 | Détection : ID=$89, REV=$01, lectures hors carte = 0, écritures ignorées (T4) | reglog du dump détection |
| W4 | Défauts de reset conformes spec §2 | reglog + tests unitaires |
| W5 | Filtre : réponse LP/BP/HP cohérente (ton à fc atténué en LP au-delà, BP centré, HP symétrique) ; balayage CUTOFF monotone en frequency response | analyse des dumps T5 |
| W6 | Point de contrôle spec §5 (CUTOFF=127/RES=0/VOL=64/LP) : écart brut/filtré mesuré et documenté (« audiblement transparent », pas nécessairement bit-identique) | analyse comparative |
| W7 | CLIP : se positionne à forte résonance+volume (T7), sticky, auto-effacé à la lecture de STATUS (seul ce bit) | reglog + tests unitaires |
| W8 | Capture atomique : aucun état transitoire observable entre échantillons (écriture en milieu d'échantillon visible au plus tard à l'échantillon suivant) | test unitaire dédié |
| W9 | ZEXALL toujours vert ; build from clean 0 warning | passes |
| W10 | Rejouabilité : double exécution → SHA256 identiques (brut ET filtré) | vérification scriptée |

Discriminants pré-enregistrés : Q1 détermine le contrat de comparaison
bit-à-bit Z2 (grille et signe) ; Q2 détermine la sémantique CLIP de
l'oracle (et donc les vecteurs T7) ; Q3/Q4 figent la carte registres ;
Q5 fige le livrable de dumps.

## 8. Résultats de la grille W1-W10 (session Z2, 27/12/2026)

| # | Verdict | Preuve mesurée |
|---|---|---|
| W1 | ✅ | make test 4 suites vertes (158/158, 58, 78/78, 207/207) ; log ZEXALL **byte-identique** à Z1 (SHA256 `8a3ef15f…a46d`, `cmp` OK) |
| W2 | ✅ | 24/24 PCM bruts du replay SPA SHA256-identiques à `dumps-z1-regen/` (script + analyse) |
| W3 | ✅ | reglog `spa_detect` : ID=$89 (×2), REV=$01, STATUS=$00, $14/$1A/$FF=$00, W stricts $10-$13=$00, $18=$00/$19=$00 ; 8 écritures tracées |
| W4 | ✅ | tests unitaires `test_spa_registers` (défauts, bornes, masques, auto-effacement) + reglog |
| W5 | ✅ | T5 mesuré : LP AC-RMS 29→125 (croissant, ≤2 inversions), HP 128→14 (décroissant), BP pic fenêtres 6-7 (CUTOFF 51/59, fc≈fT≈440 Hz), RES 59→458 ratio **7,8 ≈ 8** = Q(15)/Q(0) |
| W6 | ✅ | §5 défauts : ton moyennes 127,9 (brut) / 127,5 (filtré), sauts >128 : 87→31, max filtré 254 ≤ 255 ; env forme 4 : filtré converge à 254 (brut tenu 255) — « audiblement transparent » mesuré |
| W7 | ✅ | T7 : raw max 765 ; filtré max **4550 > rail 4096** (pas de clamp) ; 74 lectures STATUS : 35×$02 / 39×$00 alternées (sticky, auto-effacement, re-déclenchement) ; tests unitaires CLIP +/- |
| W8 | ✅ | `test_filt_atomic` : écriture CUTOFF entre deux ticks visible au tick suivant, pas avant |
| W9 | ✅ | `make clean && make all` 0 warning ; ZEXALL 67/67 EXIT=0 |
| W10 | ✅ | double exécution `run_dumps_z2.sh` → manifestes payload (.pcm/.reglog) identiques ; analyse **111/111** (`analyse_dumps_z2.txt`) |

Validations croisées oracle interne : coefficients du filtre C comparés à
un modèle Python **indépendant** (spec §5.5) à 1e-12 ; 5 séquences de
600 ticks reproduites à 1e-9 (`expected_filt.h`, `ay_test`).

**Finding Z2 (nouveau, mesuré)** : l'excitation T7 par 3 canaux TON
écrits séquentiellement n'est pas cohérente en phase (compteurs libres +
parité de tone_op non contrôlée ; TP=0 = toggle à chaque fire) — mesuré :
max brut 510 au lieu de 765, fondamentale annulée (dominante à 3×fT ≈
8873 Hz). Le vecteur T7 utilise donc l'enveloppe partagée retriggée
(cohérente par construction). À transmettre à MNS/S2-S3 pour le pilote
Z80 et les vecteurs FPGA T7.

**Arbitrage Jérôme 27/12 17:00 acté** (INBOX
`2026-12-27-reponse-cadence-svf.md`, ADR-SVF-comparaison-tolerance) :
cadence 1 pas TPT/tick AY validée ; comparaison oracle/FPGA **après
décimation avec tolérance** (option B), métriques max abs + RMS relatif
fournies par `scripts/compare_pcm.py`, grille chiffrée à acter en NOTE
S2 ; bit-identique T1-T3 préservé.
