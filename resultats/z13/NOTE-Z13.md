# NOTE-Z13 — Démo musicale « Phantasie III » : player Z80 + image .tap (R1 pré-enregistré)

Session Z13, branche `z13` (depuis `z12` @ `1a765b8`). Demande Jérôme
(28/12) : « coder un programme z80 bootable depuis l'OSD [du MiST] qui
joue une musique, celle de Phantasie III » → arbitrages Jérôme : source =
le SNDH dans Downloads ; chaîne audio = **les deux** (AY brut + filtre
SPA-8913 activable par touche) ; format = **image .tap**.

## 1. Faits cadrés (survey)

- Source musicale : `~/Downloads/Unknown Composer - Phantasie III The
  Wrath of Nikademus.sndh` (4798 octets, rip Grazey, YEAR 1987, TC50,
  FRMS=2898 frames ≈ 58 s à 50 Hz). Format SNDH = code 68000 + 3 points
  d'entrée (init / play VBL / play timer) + tags.
- Outil d'extraction : **STonSynth** (`~/STonSynth`, émulateur ST de
  MSS — utilisation en lecture seule/exécution, aucune modification ;
  frontière MSS respectée, traces redirigées vers /tmp) : `loadprg`
  charge un binaire à 0x10000 et démarre le 68000 ; variable
  `STONSYNTH_YM_TRACE` journalise chaque écriture $FF8802 (« W sel val »)
  et chaque écriture MMIO AT2150 $FF8900+ (« M off val »).
- Wrapper validé : stub 68000 assemblé main (init une fois puis entrée
  play offset 8 appelée FRMS fois, marqueur de frame par écriture
  $FF8900) + SNDH appended ; header `60 1A` + textlen attendu par
  `boss_cmd_loadprg`. **Résultat mesuré : 2898/2898 frames exécutées,
  26065 écritures YM capturées, aucun crash** (trace
  `resultats/z13/ym_trace.txt`).
- Structure musicale mesurée : 3 canaux ton (périodes recalculées
  **chaque frame** — vibrato cycle de 4 frames + tremolo période 14
  frames), volumes 0-15, mixer écrit 5 fois, **pas de bruit ni
  enveloppe matérielle** (regs 6, 11-13 jamais écrits). Canal C entre
  à la frame 449. Horloge YM du ST = 2 MHz (table de périodes du SNDH
  cohérente) ; cible ZOTSynth/MNS fA = 1,75 MHz → **facteur de mise
  à l'échelle des périodes × 0,875** (hauteurs préservées).
- Contrainte cible : 48K (ZOTSynth = 48K+AY ; .tap Spectrum standard
  pour l'OSD MiST). Log brut inexploitable (~37 Ko) → **encodage par
  événements avec deltas de période signés ≈ 16,9 Ko** (mesuré).
- SPA-8913 (spec rév. 0.1) : registres $10 CONFIG / $11 CUTOFF /
  $12 RESONANCE / $13 VOLUME / $15 STATUS / **$16 ID = $89 (R)** /
  $17 REV = $01. Filtre SVF **toujours actif** matériellement ;
  défauts reset : CONFIG=0 (LP), CUTOFF=127, RES=0, VOL=64 (quasi
  transparent). Détection de puce sûre : hors SPA l'index est masqué
  à 4 bits (lecture =$06 bruit, jamais $89) → pas d'écriture $10+ sur
  un AY nu.
- Cœur Z80 (z80.c) : IM 0/1/2, DI/EI supportés ; spectrum.c tire une
  INT masquable **à chaque frame** (50 Hz, bus = 0xFF) → player
  **IM 2** standard Spectrum testable sous aydump. Assembleur maison
  `scripts/z80asm.py` supporte `im`, `ld i,a`, `in a,(...)`, `out (c),r`.

## 2. Livrables et grille de verdict pré-enregistrée

**Livrables** (branche `z13`) :
1. `tools/phantasie/` : pipeline d'extraction rejouable
   (`build_wrap.py`, `run_capture.py`, `extract_events.py`,
   `make_tap.py`) — chemins absolus, aucune écriture hors repo et /tmp.
2. `src/phantasie3.asm` : player Z80 IM 2 (50 Hz), 3 canaux, replay
   du flux d'événements ; touche **ESPACE** = bascule filtre SPA-8913
   (détection ID $16=$89 préalable ; bord d'écran change de couleur) ;
   boucle de tune en fin de flux.
3. `resultats/z13/phantasie3.tap` : image .tap (bloc BASIC autostart
   `CLEAR` + `LOAD "" CODE` + `RANDOMIZE USR` + bloc CODE player+données
   à $8000) — bootable depuis l'OSD du MiST.
4. Preuves : trace brute STonSynth, vérif lossless de l'encodage,
   vérif des écritures du player Z80 sous aydump (trace bus stim),
   parse du .tap par tzx.c.

**Grille** :
- **E1 extraction lossless** : décodage Python du flux d'événements →
  états registres par frame **identiques** à la trace STonSynth
  (périodes mises à l'échelle ×0,875 arrondies, volumes/mixer
  identiques), 2898 frames.
- **E2 player Z80** : assemblage sans erreur ; exécution sous aydump
  (script hex, `spa 1`, `stim 1`) → la séquence d'écritures bus AY
  (reg,val) extraite du .stim.csv est **identique** à la séquence
  attendue du flux d'événements (ordre + valeurs, périodes scalées).
- **E3 audio non nul** : le .pcm brut produit sous aydump n'est pas
  silencieux (mix > 0 sur une fraction mesurée de frames) et le
  reglog SPA montre les écritures $10-$12 quand le filtre est activé
  (scénario de test dédié avec touche simulée — ou test unitaire de
  la routine de bascule).
- **E4 .tap valide** : `tzx_load` (tzx.c) parse l'image sans erreur ;
  structure = 2 blocs BASIC (header+data) + 2 blocs CODE (header+data),
  checksums XOR corrects, adresse de chargement $8000, autostart.
- **E5 non-régression** : `make test` vert, ZEXALL byte-identique,
  aucun changement des outils existants (z80asm.py inchangé si
  possible — sinon extension additive documentée).
- **E6 rejouabilité** : double exécution du pipeline → SHA256
  identiques (trace, .mus, .tap).

**Hors scope** : modification de STonSynth/MSS, émulation 68000
générique, extraction d'autres tunes, player 128K,CoreMIDI.

---

# §3 RÉSULTATS (session Z13, 28/12/2026)

## Verdict grille : E1-E6 PASS (détail ci-dessous)

### E1 extraction lossless — PASS
`extract_events.py` : trace STonSynth (2898 frames, 26065 écritures YM)
→ `phantasie3.mus` (16 922 octets). Décodage Python du flux → 2899 frames
reconstruites **identiques** à la trace (périodes ×7/8, volumes, mixer) ;
boucle de tune reconstruite identique. Statistiques :
`resultats/z13/extract_stats.txt`. Événements : canal 0 {abs 3, delta
1687, vol 283, mixer 1}, canal 1 {abs 90, delta 1642, vol 311}, canal 2
{abs 8, delta 1378, vol 190, wait 1}.

### E2 player Z80 bit-exact — PASS
(Sortie : `resultats/z13/e2_e3_verification.txt`, verdict PASS.)
`verify_player.py` (simulateur ISR miroir + aydump réel) : **10 805 /
10 805 écritures bus AY identiques** (ordre + valeurs) sur 3054 frames
(61 s). Le modèle de frames a dû être corrigé en cours de route : la
frame ULA fait **69888 T-states (50,08 Hz)** et non 20 ms pile —
`N_FRAMES = int(61000 × 3 500 000 / 69 888 / 1000) = 3054` ; avec ce
modèle la séquence simulée est **égale au stim réel à l'octet près**
(preuve que le player Z80 rejoue le flux exactement, boucles incluses).

### E3 bascule filtre + sécurité AY nu + audio — PASS
- **E3a** reglog SPA (harnais `src/phantasie3_test.asm`, entrée court-
  circuitée sur le harnais) : `[R $16 $89, W $10 $00, W $11 $40,
  W $12 $0A, W $10 $00, W $11 $7F, W $12 $00]` — exactement la séquence
  attendue (activation filtre démo LP fc≈709 Hz Q≈2,8 puis retour
  défauts reset).
- **E3b** mode spa 0 (AY nu) : 14 écritures (bloc d'init), **0 écriture
  reg ≥ $10** — la détection ID protège bien un AY nu.
- **E3c** PCM non silencieux : 2 478 647 / 2 928 001 samples non nuls,
  max 280.

### E4 boot end-to-end du .tap sous la ROM 48K réelle — PASS (8/8)
`test_boot_tap.c` (headless, ROM embedded `rom.h`, clavier matrice
injecté, bande alimentée par `tzx.c`, AY attaché en mode SPA) :
- **E4a** boot ROM : copyright « 1982 Sinclair Research Ltd » décodé à
  l'écran (font ROM $3D00) après 86 frames ;
- **E4b** frappe clavier réelle : J (mot-clé LOAD en mode K) + SYM-P ×2
  → `LOAD ""` à l'écran (table mode K cartographiée empiriquement :
  P=PRINT, L=LET, T=RANDOMIZE, J=LOAD…) ;
- **E4c** bloc CODE (17 468 octets) chargé à $8000 : 16 divergences RAM/
  .tap, **toutes dans la zone de données mutables du player**
  ($820B-$8221, compteurs de canaux/flags — exclues de la comparaison) ;
- **E4d** player démarré : reglog `R $16 = $89` (init_all exécuté → USR
  a sauté à $8000) ;
- **E4e** musique : 618 écritures bus AY regs 0-13, +116 en 50 frames ;
- **E4f** PC = $80A3 (dans le player) ;
- **E4g** ESPACE → bascule filtre dans les deux sens (W $11=$40 puis
  W $11=$7F au reglog) ;
- **E4h** border rouge (2) en filtré, blanc (7) en brut.
Sortie complète : `resultats/z13/e4_boot.txt` (régénérable par
`./test_boot_tap` ; verdict rc=0).

**Bug majeur trouvé et corrigé par E4** : l'encodage du nombre 32768
dans la ligne BASIC tokenisée. La forme initiale `0E 00 00 80 00 00`
se décodait en **entier 128** → USR sautait à $0080 dans la ROM →
retour immédiat à BASIC (rapport écran « 0 OK, 10:2 », aucun PC RAM
exécuté — mesuré). La **forme entière Spectrum** est `00 00 LL HH 00`
(octet faible d'abord) : `0E 00 00 00 80 00` pour 32768. Preuve par
oracle : la ROM elle-même, à qui on a fait taper `10 PRINT 32768` au
clavier injecté, stocke `F5 33 32 37 36 38 0E 00 00 00 80 00 0D` en
RAM (relue dans la zone programme). Le runtime utilise bien la forme
binaire (pas l'ASCII) — corrige `make_tap.py`.

Autres corrections de session (toutes prouvées par mesures) :
1. **Endianness des offsets de flux** : les 3 words d'en-tête du .mus
   étaient écrits big-endian alors que `ld hl,(nn)` lit little-endian
   → pointeurs de flux dans le ROM, compteurs aléatoires (première
   écriture ISR observée à t=5,03 s). Corrigé dans extract_events /
   make_tap / verify_player.
2. **Harnais E3 mort** : assemblé à la suite du player, il n'était
   jamais atteint (`main_loop` boucle sur lui-même) → entrée court-
   circuitée par `jp harness` dans `assemble_combined`.
3. **reset_all** : le pointeur de flux doit viser l'octet APRÈS le
   delta initial.
4. **Vecteur IM 2** lu au mot {$FEFF,$FF00} (adresse impaire) → table
   remplie avec le motif [hi,lo].
5. **Temporisations clavier** : le debounce ROM exige ~6 frames
   enfoncé / 6 relâché (4/3 perd des frappes).
6. **aydump.c** (additif, consigné) : `MAX_HEX` 8192→65536 et garde
   200M→500M cycles (tune de 58 s) ; défaut inchangé pour les scripts
   existants.

### E5 non-régression — PASS
`make test` : z80_test 158/158, spectrum_test 58, cpm_test 78/78,
ay_test 238/238, z80asm 113/113. `make fulltest` : ZEXDOC et ZEXALL
« Tests complete » (46 734 975 782 T-states, tous OK).

### E6 rejouabilité — PASS
Double exécution du pipeline (extract_events + make_tap) → SHA256
identiques :
- `phantasie3.mus` : `ade15ce99de09a4c2b4903b1ad466cc10912ff341450fbfb4cd3a52cf24a3106`
- `phantasie3.tap` : `482b688a837b8d10092b79d3c595f417f1b78db7620a1a6cd9e2fbf40fb09d92`

## Livrables finaux
- `resultats/z13/phantasie3.tap` (17 541 octets) — **à tester sur le
  MiST par Jérôme** : booter depuis l'OSD, la musique démarre seule
  (autostart), ESPACE bascule le filtre SPA-8913 (border rouge = filtré
  LP fc≈709 Hz Q≈2,8 ; blanc = défauts reset quasi transparent).
  Paramètres démo modifiables en equ dans `src/phantasie3.asm`
  (FILT_CUTOFF=$40, FILT_RES=$0A).
- `src/phantasie3.asm` (player IM 2, 546 octets), `src/phantasie3_test.asm`
  (harnais E3), `test_boot_tap.c` (E4, cible Makefile `test_boot_tap`).
- `tools/phantasie/` : `build_wrap.py`, `run_capture.py` (capture
  STonSynth, lecture seule), `extract_events.py`, `make_tap.py`,
  `verify_player.py` (E2/E3).
- Preuves : `resultats/z13/` (ym_trace.txt 203 Ko, phantasie3.mus,
  phantasie3.tap, player.bin, player_listing.txt, extract_stats.txt,
  work/ non commité).

## Limites connues
- Le player tourne sur 48K+AY (convention projet) ; sur un 48K nu sans
  AY ni SPA, la détection ID échoue proprement (aucune écriture $10+,
  musique muette car pas de AY).
- La musique boucle en fin de flux (reset_all + reprise) — comportement
  volontaire pour une démo.
- Le filtre démo n'utilise pas VOLUME $13 (défaut 64) ; CLIP non
  sollicité par cette tune (volumes max 13/15).
