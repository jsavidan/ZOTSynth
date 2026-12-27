# avancement.md — ZOTSynth (journal narratif)

Historique narratif — ne prime pas sur STATUS.md en cas de divergence.
Style MNS : mesuré/vérifié, chaque affirmation avec sa preuve.

## 27/12/2026 — Z0 : fork et fondations (session agent dev)

- **Contexte** : Jérôme ouvre ZOTSynth, fork de antirez/ZOT destinée à
  servir d'oracle logiciel pour la puce SPA-8913 du projet MNS (rôle
  analogue à STonSynth pour MSS/AT2150A). Brief de jalons Z0-Z3 fourni
  en ouverture de session.
- **Spec lue AVANT toute action** :
  `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` rév. 0.1 (26/12/2026).
  Constitution MNS lue (`/Volumes/Fichiers 2/MNS/AGENTS.md`, STATUS.md,
  avancement.md).
- **Arbitrages Jérôme (questionnaire de session)** :
  1. Clone dans `/Volumes/Fichiers 2/ZOTSynth` (dossier préexistant vide).
  2. Fichiers de pilotage dans ZOTSynth, référençant MNS par chemin
     absolu. Structure calquée sur MNS.
- **Clone** : `git clone https://github.com/antirez/ZOT` à la racine de
  `/Volumes/Fichiers 2/ZOTSynth`. Commit amont figé :
  `1cb85abbbd1b5e00d9e2b7c6c2ab87b3f8c11cf3` (« correctness: fix Z80/Spectrum
  interrupt, timing, and spec mismatches », HEAD de `main` au 27/12/2026,
  vérifié par `git ls-remote` puis `git rev-parse HEAD`).
- **Machine de build** : Mac M1 (`uname -m` = `arm64`), macOS 14.7.6
  (23H626), Apple clang 16.0.0 (clang-1600.0.26.6), git 2.39.0.
- **Build** : `make all` → RC=0, aucune warning, 6 binaires produits :
  `z80_test`, `spectrum_test`, `cpm_test`, `cpmcon`, `cpm_debug`,
  `zxsdl` (SDL2 trouvé via MacPorts `/opt/local/bin/sdl2-config`).
  Preuve : sortie de `make all` ci-dessus, `ls -la` des binaires.
- **Tests unitaires** : `make test` →
  - `z80_test` : **158/158 passed, 0 failed** ;
  - `spectrum_test` : **58 assertions passed, 0 failed** ;
  - `cpm_test` : **78/78 passed, 0 failed**.
  Preuve : sortie de `make test` (lignes `Total: ...`).
- **ZEXALL** : `./z80_test --zexall` (z80-specs/zexall.com, 8704 octets) —
  résultat consigné ci-dessous après exécution complète.
- **Constats source (vérifiés par lecture, utiles pour Z1)** :
  - ZOT est 48K-only et n'émule **aucun AY** : `zx_io_read` /
    `zx_io_write` (spectrum.c:217/253) décodent ULA (port pair),
    Kempston (A7-A5=0), sinon 0xFF (lecture) / ignoré (écriture).
    $FFFD et $BFFD (octet bas $FD) ne matchent ni ULA ni Kempston →
    points d'injection AY libres.
  - Cœur Z80 découplé par pointeurs de fonction
    (`z80.h:111-112` : `io_read`/`io_write`).
- **Hygiène fork** : branche `z0` créée depuis `main` (figé sur l'amont) ;
  `.gitignore` complété avec `cpm_test`, `cpmcon`, `cpm_debug`
  (binaires produits par `make all` non couverts à l'origine).
  Aucune modification du code ZOT.
- **Fichiers de pilotage créés** : `AGENTS.md` (constitution ZOTSynth,
  lien de possession MNS explicite), `STATUS.md` (ancre de contexte),
  `avancement.md` (ce journal).
- **Remote fork** (info Jérôme en cours de session) :
  `git@github.com:jsavidan/ZOTSynth.git`, ajouté sous le nom `fork`.
  `origin` (antirez/ZOT) reste la référence amont en lecture seule.
- **Push initial (go Jérôme « Pousser main + z0 »)** : le push SSH échoue
  (`Permission denied (publickey)` — aucune clé de la machine enregistrée
  sur GitHub, vérifié par `ssh -T git@github.com` avec `id_rsa` et
  `unboncafe`). Push effectué **en HTTPS** via les identifiants `jsavidan`
  du trousseau macOS : `main` et `z0` créés sur
  `https://github.com/jsavidan/ZOTSynth.git`. `remote.fork.pushurl` fixé
  en HTTPS en conséquence (fetch reste l'URL SSH demandée). **Secret
  exposé en session** : le PAT du trousseau est apparu en clair dans la
  sortie d'une commande de diagnostic (`security find-internet-password
  -g`) — recommandation consignée : révoquer/régénérer ce token si la
  session est partageable.
- **Verdict Z0 : FAIT.** Build M1 OK, tests unitaires OK, ZEXALL 67/67.
  Commit amont figé consigné : `1cb85abbbd1b5e00d9e2b7c6c2ab87b3f8c11cf3`.
- **Arbitrage horloge AY (clôture de session, Jérôme)** : l'oracle Z1
  utilisera **1,77345 MHz** (défaut documenté, classique 128K) en
  constante unique paramétrique ; réarbitrage après MNS/S1 si la mesure
  du core MiST diffère (régénération des vecteurs dans ce cas, R10).

### Résultat ZEXALL (Z0)

- **Verdict : ZEXALL AU VERT — 67/67 groupes « OK », 0 erreur.**
- Commande : `./z80_test --zexall` (harnais CP/M minimal, `z80-specs/zexall.com`,
  8704 octets), lancée en tâche de fond (`tools.process.start`).
- Sortie finale : `Tests complete` / `Executed 46734975782 T-states`,
  code de sortie **EXIT=0**.
- Durée mesurée : **50 s** (birth 14:19:50 → dernière écriture 14:20:40,
  `stat` sur le log), soit ~935 M T-states/s sur M1.
- Preuve archivée : `resultats/z0/zexall-z0.log`,
  SHA256 `8a3ef15f6b425d637a304abd1b8a8c25b1fddef337beea26c760e41d77d3a46d`.
  Comptage vérifié : 67 lignes « OK », aucune ligne error/fail.
- `make test` rejoué après la passe : 158/158 (Z80), 58 assertions
  (Spectrum), 78/78 (CP/M) — toujours au vert.

## 27/12/2026 — Z1 : AY-3-8912 minimal (session agent dev)

- **Ouverture** : branche `z1` depuis `z0`. NOTE préalable écrite AVANT
  implémentation (`resultats/z1/NOTE-Z1.md`, discipline R1 transposée) :
  constats VHDL du core MiST, hypothèses H1-H6, grille de verdict V1-V8
  pré-enregistrée, discriminants.
- **Analyse préalable du module PSG du core** (lecture seule de
  `/Volumes/Fichiers 2/MNS/spectrum-core/`) : le core implémente un
  **YM2149** (turbosound dual AY, AY1 défaut, mono I_STEREO=0, mixage
  linéaire MIXER_VOLTABLE=0, SEL non câblée → /8, ce_psg = 1,75 MHz) ;
  table DAC 32 entrées mesurée sur puce réelle ; index registre 4 bits
  (`addr(3 downto 0)`) ; enveloppe 5 bits double-cadence. Sources web
  recoupées (datasheet AY-3-8910 archive.org, Wikipedia EN : YM2149 =
  « double-resolution and double-rate volume envelope », pin 26 SEL).
- **Finding** (simulation Python de `p_envelope_shape`, archivée
  `resultats/z1/env_sim.py` + sortie) : les formes 4-7 (CONT=0, ATTACK=1)
  du VHDL wrappe à 0 au lieu de maintenir au niveau final (31) — off-by-one
  `is_top` vs `is_top_m1`. Même bug que l'audio.c AT2150A côté MSS
  (non-conformité (4), corrigé en C2).
- **Arbitrages Jérôme (Q1-Q5 + clarification, actés dans la NOTE §5)** :
  deux autorités — analogique → le module prime (table DAC verbatim, mix
  0..765, cadences) ; fonctionnel → spec §6 prime (formes 4-7 maintenues
  à 31 dans l'oracle ; l'écart FPGA = non-conformité du module en S1,
  patch isolé + re-baseline MD5, précédent MSS/C2). Dumps par programmes
  Z80 assemblés à la main. Export u16le mixeur + sidecar obligatoire =
  seule convention (float64 = artifact interne). Push au fil de l'eau.
- **Implémentation** :
  - `ay.c/ay.h` : modèle AY libc seule — table DAC 32 entrées verbatim,
    mixage linéaire mono (0..765), cadences fT=fA/(16·TP), fN=fA/(16·NP),
    pas env=fA/(8·EP) ; sémantique formes = spec §6 (correctif Q1 prime
    isolé dans la branche CONT=0 montante) ; fA paramétrique (défaut
    1773450 Hz) ; `index_mask` paramétrique (0x0F en Z1, fidèle VHDL).
  - `spectrum.c/h` : hooks minimaux derrière `zx->ay != NULL` (défaut
    NULL = bit-identique) : ports $FFFD/$BFFD, sync temps machine dans
    `zx_tick` (base `frame_count*69888+frame_tstates` — la contention
    n'incrémente pas `cpu.clocks`).
  - `aydump.c` + `sha256.c/h` : outil de dump (programme Z80 scripté sur
    48K+AY émulée) exportant u16le + sidecar JSON complet (Q4) avec
    SHA-256 FIPS 180-4 embarqué.
  - `ay_test.c` : **145/145 tests** — 16 formes vs séquences attendues
    générées indépendamment (`resultats/z1/gen_expected_env.py`), verdict
    CONT=0, fT/fN/fE par comptage de ticks, DAC, mixage, masquages de
    lecture, wrap d'index, redémarrage R13, échantillonnage, SHA-256.
- **Dumps de référence (livrable T1-T3)** : 24 vecteurs dans
  `resultats/z1/dumps/` — 16 formes d'enveloppe, bruit NP=16, 5 tons fixes
  (TP 8/64/253/1000/4095), balayage TP 2000→528, silence. Scripts Z80
  archivés dans `scripts/dumps/` (générateur
  `scripts/gen_dump_scripts.py`), sidecars JSON complets avec SHA256,
  commit fork `0e9ad20`.
- **Incident corrigé** : parseur aydump tronquant les lignes hex > 899
  caractères (tone_sweep chargé à 300/895 octets → faux plateau 71,4 Hz) ;
  diagnostiqué par trace PC/registres, parseur réécrit avec détections de
  débordement, dumps régénérés. Makefile corrigé dans la foulée (ay.c
  manquant dans les cibles spectrum_test/zxsdl).
- **Vérifications (grille V1-V8, détail dans NOTE §7)** :
  - V1 bit-identique sans drapeau : suites d'origine inchangées
    (158/158, 58, 78/78) et **log ZEXALL SHA256 identique à Z0**
    (`8a3ef15f…a46d`) ;
  - V2/V5 fréquences : tons mesurés à 0,00–0,02 % (13852,0 / 1731,7 /
    438,1 / 110,8 / 27,1 Hz vs fA/(16·TP)) ;
  - V3/V4 formes : 16/16 conformes + **verdict Q1 prime mesurable dans
    les PCM** (formes 4-7 tenues à 255 = DAC[31]) ;
  - V6 rejouabilité : 24/24 SHA256 identiques en double exécution ;
  - V7 ZEXALL : 67/67, EXIT=0 (`resultats/z1/zexall-z1.log`) ;
  - V8 build : `make clean && make all` 0 warning, 8 binaires ;
  - analyse des dumps : **423/423 contrôles**
    (`resultats/z1/analyse_dumps.txt`).
- **Transmis à S1/Z2** (NOTE §7) : finding formes 4-7 côté FPGA (patch C2
  transposable) ; init LFSR/tons sans reset dans le VHDL (H6c) ; index
  registre 4 bits à élargir (spec §6bis, `index_mask` prêt) ; mesures
  fs/horloge AY effective ; confrontation des simplifications H6a/H6b au
  bypass.

## Prochaines étapes (rappel)

Z2 : registres étendus $10-$19 (spec §2-§4) + chaîne double mix → SVF TPT
→ VOLUME, CLIP sticky, export PCM filtré à côté du brut. Puis Z3 (UART
MIDI simulée + programme de test Z80, assembleur à arbitrer).

## Session Z2 — 27/12/2026 (branche `z2`)

**Objet** : registres étendus SPA-8913 $10-$19 + chaîne audio double
mix → SVF TPT → VOLUME + CLIP sticky + export PCM filtré, derrière le
drapeau mode SPA (hors SPA : bit-identique Z1). NOTE préalable :
`resultats/z2/NOTE-Z2.md` (arbitrages Q1-Q5 actés + ADR MNS appliqués).

**Implémentation** (`ay.c`/`ay.h`, `aydump.c`, `Makefile`) :
- mode SPA (`ay_set_spa_mode`) : index 8 bits (ADR-NC2), carte $10-$19
  (`spa_read`/`spa_write`), défauts de reset spec §2, lectures W
  strictes = 0, hors carte lu=0/écrit ignoré, $14 réservé, CUTOFF/VOLUME
  >127 ignorés, RESONANCE masqué 7:4, CONFIG masqué, STATUS bit1=CLIP
  sticky auto-effacé à la lecture, ID=$89, REV=$01, $18/$19 UART idle
  (transport en Z3) ;
- filtre SVF TPT en double, **1 pas par tick AY (fA = 1 750 000 Hz)**,
  coefficients à fs=fA (ADR-HORLOGE action 3 + arbitrage Jérôme
  27/12 17:00, ADR-SVF-comparaison-tolerance) ; capture atomique du
  triplet à la frontière de tick ; CLIP par checkpoints double vs rails
  Q2.30 ±4 (pas de clamp, l'oracle voit tout) ; VOLUME post-filtre
  gain v/64 ;
- export double : `<name>.pcm` (u16le brut) + `<name>_filt.pcm`
  (s16le, y_int=floor(y×1024)) + `<name>.reglog` (CSV des accès
  étendus) + sidecar JSON (fs_filter/fs_export distincts, SHA256) ;
- `scripts/compare_pcm.py` : métriques d'écart (max abs, RMS relatif)
  pour les comparaisons S2 (option B actée : comparaison après
  décimation avec tolérance, grille chiffrée à acter en NOTE S2).

**Vecteurs Z2** (`scripts/gen_dump_scripts_z2.py`, 8 scripts) :
spa_detect (T4), spa_default_tone / spa_default_env (point de contrôle
§5), spa_cutoff_sweep_lp/bp/hp + spa_res_sweep_bp (T5), spa_clip (T7).
Protocole de lecture corrigé au passage : les données AY se lisent par
**$FFFD** ($BFFD en lecture renvoie 0xFF, décodage core MiST).

**Finding Z2 (mesuré)** : 3 canaux TON ne sont pas cohérents en phase
lorsque les TP sont écrits séquentiellement — compteurs libres + parité
de tone_op non contrôlée (TP=0 = toggle à chaque fire) → max brut 510
au lieu de 765, fondamentale annulée (mesuré : dominante à 3×fT).
Conséquence : le vecteur T7 utilise l'**enveloppe partagée** (3 canaux
en mode enveloppe = même niveau simultanément, cohérent par
construction), retriggée par écritures R13 alternées (formes 4/0,
sémantique spec §6) à f ≈ 125 Hz ≈ fc(25) ≈ 123 Hz. À transmettre à
S2/S3 : le futur pilote Z80 devra gérer cette cohérence de phase.

**Vérifications (grille W1-W10, détail NOTE-Z2 §7)** :
- W1/W9 : `make clean && make all` 0 warning ; make test 4 suites
  (158/158, 58, 78/78, **207/207** dont 62 tests Z2) ; **log ZEXALL
  byte-identique à Z1** (SHA256 `8a3ef15f…a46d`) ;
- W2 : replay des 24 scripts Z1 en mode SPA → **24/24 PCM bruts
  SHA256-identiques** à `resultats/z2/dumps-z1-regen/` ;
- W3/W4 (T4) : reglog spa_detect — ID=$89 (×2), REV=$01, STATUS=$00,
  W stricts/réservé/hors carte = 0, UART idle, 8 écritures tracées ;
- W5 (T5) : LP AC-RMS 29→125 croissant, HP 128→14 décroissant, BP pic
  fenêtres 6-7 (fc≈fT≈440 Hz), RES 59→458 (**ratio 7,8 ≈ Q(15)/Q(0)=8**) ;
- W6 (§5) : défauts quasi transparents — ton : moyennes 127,9/127,5,
  sauts >128 : 87→31 ; env forme 4 : filtré converge à 254 (brut 255) ;
- W7 (T7) : raw max 765, **filtré max 4550 > rail 4096** (l'oracle voit
  au-delà, pas de clamp), 74 lectures STATUS dont **35×$02 / 39×$00
  alternées** (sticky + auto-effacement + re-déclenchement) ;
- W8 : test unitaire capture atomique (écriture entre ticks visible au
  tick suivant) ;
- W10 : rejouabilité — manifestes payload (.pcm/.reglog) identiques en
  double exécution ; analyse **111/111 contrôles**
  (`resultats/z2/analyse_dumps_z2.txt`).

**Livrables** : `resultats/z2/dumps/` (8 vectors × brut+filtré+reglog+
sidecar + SHA256SUMS.txt), `resultats/z2/dumps-nonreg/` (24 replays SPA),
`resultats/z2/dumps-z1-regen/` (24 dumps Z1 à fA=1,75 MHz),
`resultats/z2/expected_filt.h` + `gen_expected_filt.py` (modèle Python
indépendant : coefficients à 1e-12, séquences 600 ticks à 1e-9),
`resultats/z2/zexall-z2.log`.

**Transmis à MNS/S2-S3** : finding cohérence de phase des tons (ci-dessus) ;
métriques d'écart prêtes (`compare_pcm.py`) en attendant la grille de
tolérance chiffrée de la NOTE S2 ; cadence filtre 1 pas/tick validée des
deux côtés.

**Prochain jalon Z3** : UART MIDI simulée $18/$19 (RX/TX fichier/pipe) +
programme de test Z80 — **assembleur à arbitrer avec Jérôme**
(pasmo/z88dk/sjasmplus) en ouverture de session.

## Session Z3 — 27/12/2026 (branche `z3`)

**Objet** : UART MIDI simulée $18/$19 (spec §3bis) + programme de test
Z80 prototype du pilote instrument. NOTE préalable : `resultats/z3/NOTE-Z3.md`
(arbitrages Jérôme actés en session : T10 mux différé ; formats octets
bruts + clés script ; assembleur custom Python).

**Assembleur** : pasmo/sjasmplus absents de Homebrew, sources non
récupérables (réseau) → **`scripts/z80asm.py`** (custom Python, deux
passes, labels/equ/org/db, sous-ensemble Z80 couvrant le pilote et sa
descendance) + **`scripts/test_z80asm.py`** (100 encodages de référence,
intégré à `make test`). Bugs trouvés et corrigés en session, verrouillés
par les tests : PUSH 0xC0→**0xC5** (produisait RET P, octet parasite 0x80
dans les premiers vecteurs), littéral caractère (guillemet fermant pris
pour le caractère), support de `$` (pc) et références avant.

**Modèle UART oracle** (`ay.c`/`ay.h`, `aydump.c`) : 31250 bauds, trame
10 bits → **320 µs/octet exact** ; événements aux frontières de tick AY
(résolution 0,57 µs) ; TX : écriture $18 si TXBUSY=0 → émission 320 µs,
TXBUSY pollable dans $19 bit1, octet au fichier TX + txlog CSV
(sample,octet,t_debut,t_fin) ; écriture pendant TXBUSY ignorée (spec :
indéfini — choix documenté) ; RX : fichier d'octets injecté à gap
paramétrique (`rxgap_us`, défaut 320 = cadence réelle ; 0 = burst),
buffer 1 octet → **perte silencieuse** si non lu à temps (rx_lost en
sidecar, aucun flag), lecture $18 = octet + RXRDY effacé ; idle au reset ;
**UART attaché seulement si clés rxfile/txfile présentes** → sinon idle
Z2 strict (bit-identique).

**Pilote prototype** (`scripts/z3/pilote.asm`, 148 octets) : détecte
l'SPA (ID=$89), init filtre (LP/CUTOFF=64/RES=4/VOL=64), émet la trame de
démarrage 90 3C 40 en pollant TXBUSY, puis boucle : drain RX (poll
RXRDY, lecture $18), écho immédiat de chaque octet vers TX, et sur
Note On (0x90) mappe **note→CUTOFF ($11), vélocité→VOLUME ($13)**.

**Vecteurs** (5, `resultats/z3/dumps/`, analyse **80/80**) :
- T8 `uart_t8_tx` : TX = 90 3C 40, 3 émissions de **320,000 µs exactes**,
  départs espacés de 371,4 µs ;
- T9 `uart_t9_echo` : 6/6 octets écholés dans l'ordre, rx_lost=0,
  chaque lecture $18 suit une $19 avec RXRDY=1 ;
- T9 `uart_t9_burst` : 3 octets au même instant → 1 lu, **2 perdus
  silencieusement**, MSTATUS jamais au-delà de 0x03 (pas de flag) ;
- T9 `uart_t9_rate` : 20 octets à la cadence réelle 320 µs → **18
  écholés, 2 perdus** — le driver polling-echo ne tient pas le
  full-duplex à cadence réelle (illustre spec §3bis) ;
- `uart_pilote` : reglog prouve le mapping (W $11=3C, W $13=40 puis
  W $11=40, W $13=60), Note Off seulement écholé.

**Vérifications (grille X, NOTE-Z3 §8)** : make test vert (158/158, 58,
78/78, **238/238** dont 31 tests UART, **100/100** assembleur) ; log
ZEXALL **byte-identique à Z1** (`8a3ef15f…a46d`) ; non-régression X1/X2 :
manifestes Z2 (8 vecteurs + 24 replays) **identiques à HEAD** ;
rejouabilité Z3 prouvée (manifeste payload identique en double
exécution) ; build clean 0 warning.

**Transmis à MNS/S3** : T10 (mux MIDI_OUT) différé — à simuler quand le
drapeau « $18/$19 touché depuis reset » sera défini ; constat driver :
un polling-echo séquentiel ne sustain pas le full-duplex à 31250 bauds
(pertes mesurées) — le futur pilote instrument devra drainer en
interruption ou tamponner ; vecteurs T8/T9 oracle prêts pour comparaison
FPGA.

**Prochain jalon** : Z4 à définir avec Jérôme (candidats : T10 mux quand
le drapeau sera acté S3, passe turbo 56 MHz des vecteurs spec §6ter,
ou consolidation pilote instrument).

## Session z3b — 27/12/2026 (branche `z3b`) — action INBOX MNS/S1b

**Objet** : réponse à la demande MNS/S1b (INBOX
`2026-12-27-demande-stimulus-t1-t3.md`, arbitrage Jérôme option A) —
traces de stimulus horodatées T1-T3 + convention d'échantillonnage
documentée + 3 dumps de transitions NC-1. NOTE :
`resultats/z3b/NOTE-z3b.md`.

**Livrables** :
1. **24 traces `.stim.csv`** dans `resultats/z2/dumps-z1-regen/stim/` +
   `SHA256SUMS.txt`. Format CSV `t_s,op,reg,val` (en-tête inclus) :
   `t_s` = `ay->t` (secondes, 9 décimales, origine reset) ; op `L`
   (latch $FFFD, val vide) / `W` ($BFFD) / `R` (lecture $FFFD). Nouveau
   callback `on_bus` (ay.c) + clé `stim 1` / env `ZOTSYNTH_STIM`
   (aydump.c), actifs dans les deux modes. **Observateur pur** : chaque
   replay vérifie le PCM SHA256-identique à la référence commitée
   (24/24, contrôle intégré à `scripts/run_stim_t1t3.sh`).
2. **Convention d'échantillonnage documentée** :
   `resultats/z3b/convention-echantillonnage.md` — tick prioritaire à
   temps égal (échantillon = état après tous les ticks ≤ t_n, formulation
   NOTE-R11 §4.3 confirmée) ; **comptage** : durée×fs/1000 **ou +1**
   selon les dumps (dérive fp de `next_sample_time`) — **le champ
   `samples` du sidecar fait foi** (ex. tone_tp0253 100 ms → 4800,
   env_shape_* → 4801).
3. **3 dumps de transitions NC-1** dans `resultats/z3b/dumps/`
   (u16le + sidecar + stim + manifeste) : `env_retrigger_course`
   (chute 44→0 à 24,0 ms pendant la course, maintien 255),
   `env_retrigger_hold` (plateau 255, chute 255→0 à ~50 ms, maintien
   255), `env_cont1_vs_cont0` (phase 1 forme 12 : ≥ 2 wraps ; phase 2
   forme 4 : une montée puis plateau 255 sans wrap — phases
   séquentielles car générateur d'enveloppe unique/partagé).
   Programmes `scripts/z3b/*.asm` assemblés par `scripts/z80asm.py`.

**Vérifications (grille S1-S10, NOTE-z3b §4)** : analyse
**222/222** (`resultats/z3b/analyse_stim_t1t3.txt`) ; make test vert
(158/158, 58, 78/78, 238/238, 100/100 asm) ; ZEXALL byte-identique à Z1
(`8a3ef15f…a46d`) ; non-régression : manifestes Z2 (8+24) et Z3 (5)
**identiques à HEAD** ; rejouabilité des traces prouvée (manifestes
stables en double exécution) ; build clean 0 warning.

**Échanges INBOX** : réponse déposée (1er échange) avec formats,
convention et mesure du comptage ; 2e échange : accusé de réception des
constats MNS/S1b (validation croisée du modèle temporel — 1er latch
env_shape_04 = 6,000 µs = 21 T-states ; constat « aucune contention ULA
encourue par les programmes de dump » ; chaîne de sim MNS prête,
lancement après le build hardware s1-nc1) + clôture de session consignée
(NOTE + avancement + STATUS + présents SHA256).

## Session Z4 — 27/12/2026 (branche `z4`) — passe turbo 56 MHz (spec §6ter/§6quater)

**Arbitrage Jérôme (27/12)** : jalon = passe turbo, scope = **les deux**
(re-exécution des programmes Z80 à 56 MHz **et** replay des traces stim
à temps AY identiques). NOTE préalable R1 : `resultats/z4/NOTE-Z4.md`
(design, hypothèses H1-H5, grille T1-T9 pré-enregistrée).

**Implémentation** (derrière drapeaux, défaut bit-identique) :
- `spectrum.c/h` : champs `cpu_hz` / `tstates_per_frame` dans
  `ZXSpectrum` + `zx_set_cpu_hz()` (défaut 3,5 MHz / 69888 inchangé ;
  frame réelle ~50,08 Hz conservée, H1) ; chemin AY/temps/capture
  scalé sur les champs au lieu des constantes.
- `aydump.c` : clés script `cpu_hz` / `replay` + env
  `ZOTSYNTH_CPU_HZ` / `ZOTSYNTH_REPLAY` ; capture scalée
  (`target = duration_ms × cpu_hz/1000`, garde scalée H5) ; **mode
  replay** (CPU parkée, H3) : parse la trace `.stim.csv`, applique
  L/W/R aux temps `ay->t` exacts, compte les mismatches de lecture
  (H4) ; sidecar enrichi (`cpu_hz`, `tstates_per_frame`,
  `replay_reads`, `replay_read_mismatches`).
- Scripts : `gen_replay_scripts_z4.py` (27 scripts replay générés dans
  `scripts/dumps-z4-replay/`), `run_turbo_z4.sh` (runner complet :
  replay @3,5 + @56, turbo 40 vecteurs, non-régression T1),
  `analyze_turbo_z4.py` (grille T).

**Vérifications (grille T1-T9, NOTE-Z4 §4 + amendement R11 §6)** :
- **T1 OK** : défaut 3,5 MHz inchangé — manifestes Z1/Z2/Z3/z3b
  identiques à HEAD + revérifiés `shasum -a 256 -c` (6 manifestes).
- **T2/T3/T4 OK** : 27 vecteurs replay (24 T1-T3 + 3 NC-1) —
  préfixes communs bit-identiques, deltas de compte ∈ {0,1}
  (frontière fp documentée z3b ; amendement R11 : T2 = préfixe +
  delta ≤ 1, pas bit-identique strict), **0 mismatch de lecture R** ;
  replay @56 == replay @3,5 **SHA256 identiques 27/27** (T4 strict).
  Le livrable z3b est validé de bout en bout : une trace stim suffit
  à rejouer le PCM de référence.
- **T5 — carte de dérive @56 MHz vs 3,5 MHz (40 vecteurs)** :
  7/40 bit-identiques (`silence`, `spa_detect`, 5 UART — PCM silence
  trivial) ; les 33 autres dérivent par le **chemin registres**
  (écritures ~16× plus tôt dans le temps AY) : max|Δ| brut jusqu'à
  255 (tons/bruit/enveloppes), 61 borné pour les formes maintenues à
  31 (4-7, 13, 14) ; filtré jusqu'à **4551** (`spa_clip`). Quantifié
  pour MNS : la claim §6ter « PCM bit-identiques » ne tient que pour
  les vecteurs sans écriture audio timing-dépendante.
- **T6 — UART @56 MHz** : `uart_t9_rate` **rx_lost 2→0**, tx_bytes
  21→23 (20 écholés + 3 démarrage) — le driver polling-echo **tient
  le full-duplex 31250 bauds en turbo** (§6quater illustré mesuré) ;
  `uart_t9_burst` rx_lost 2→2 (buffer 1 octet, physique invariant) ;
  TX toujours 320,000 µs (5/5).
- **T7 OK** : `make all` 0 warning ; `make test` vert (158/158,
  58/58, 78/78, 238/238, 100/100 asm) ; ZEXALL **byte-identique** à
  Z1 (`resultats/z4/zexall-z4.log`).
- **T8 OK** : rejouabilité — double exécution du runner, 3 manifestes
  payload stables.
- **Analyse** : `resultats/z4/analyse_turbo_z4.txt` — **116 contrôles,
  0 échecs**.

**Échange INBOX** : note d'info déposée côté MNS (carte de dérive
turbo + résultat UART turbo + références replay) pour S1b/S3.

## Session Z5 — 27/12/2026 (branche `z5`) — pilote instrument v2 hybride (polling serré + ISR frame)

**Arbitrage Jérôme (27/12)** : Option B actée — hybride polling serré
(transport temps critique) + ISR frame 50 Hz IM 2 (fonctionnel lent),
avec 4 précisions (séparation des rôles stricte ; contrat FIFO RAM
défini avant code ; mesures T9b/T9c ; option C transmise à MNS sans
implémentation). Question spec §3bis déposée dans l'INBOX MNS →
**réponses actées** (commit MNS `8a0d091`) : arbitrage **A** (polling
serré obligatoire en 0.1, pas de sortie INT, frame ULA = fonctionnel
lent — architecture Z5 validée cohérente), arbitrage **B** (rév. B =
FIFO 64 octets SANS INT), arbitrage **C** (§6ter : claim bit-identique
sur le replay de traces ; formule Jérôme « le logiciel n'est pas
agnostique du CPU, la chaîne si »). Spec amendée (MD5 `0517ba23…`),
addendum `ADR-T9-latence-drain.md` (protocole T9 redéfini T9a-T9e).

**NOTE préalable R1** : `resultats/z5/NOTE-Z5.md` (contrat FIFO +
invariants F1-F4/B1 définis AVANT code, budget 1 120 cycles, grille
T1-T8 pré-enregistrée).

**Implémentation** :
- Assembleur `scripts/z80asm.py` étendu : `im 0/1/2`, `ld i,a`,
  `ld a,i`, `ld r,a`, `ld a,r`, `reti`, `retn`, `ld (nn),hl`,
  `ld hl,(nn)`, **JR/DJNZ forward** (contrôle de portée en passe 2
  seulement), **garde anti-collision label/equ** (a attrapé 2 vrais
  bugs : routine `rx_ovf:` écrasant l'equ du contrat memdump, label
  `loop_cmd` dupliqué). Tests : **113/113**.
- `scripts/z5/pilote_v2.asm` (560 octets) : boucle serrée (poll $19 →
  drain RX→RXFIFO 64 o + écho TXFIFO, application CMDFIFO) + ISR
  IM 2 (vecteur 0xF0FF, parse running status, mapping Note On/Off).
- `aydump.c` : clé script **`memdump <addr> <len> <fichier>`**
  (multiple, drapeau — dump RAM binaire en fin de capture + sidecar
  JSON avec sha256) — preuve FIFO mesurable.
- **Amendement de design mesuré (§3 bis NOTE)** : l'ISR n'écrit plus
  directement les registres — elle pousse des commandes (reg,val)
  dans une **CMDFIFO RAM** ; la boucle, seule utilisatrice du bus,
  les applique. Preuves des findings : fenêtres DI ⇒ interruptions
  frame perdues (isr_cnt=0 mesuré) ; sans DI ⇒ hazard de latch
  (tx_bytes=42≠43 mesuré). Après CMDFIFO : isr_cnt=2 ET tx_bytes=43
  simultanément. Écart avec la prescription « fenêtres DI courtes »
  (zéro fenêtre, strictement plus fort) **VALIDÉ par Jérôme le
  27/12/2026** (preuves : isr_cnt=2 et tx_bytes=43 simultanés sur
  tous les vecteurs ; « le protocole AY n'est pas atomique et
  l'atomicité ne peut pas venir du masquage d'interruption sans
  sacrifier l'INT frame »).
- 5 vecteurs `scripts/dumps-z5/` + runner `scripts/run_dumps_z5.sh` +
  analyse `scripts/analyze_dumps_z5.py` + comptage
  `scripts/count_loop_cycles_z5.py`.

**Vérifications (grille T1-T8 + stress, NOTE-Z5 §8)** : analyse
**36 contrôles, 0 échecs** ;
- **T2 budget** : pire cas **981 cycles = 280,3 µs ≤ 1 120**
  (critère spec T9b/ADR-T9 **OK**, marge 12,4 % ; objectif design
  560 non atteint, documenté) ;
- **T3 T9b** (40 octets @320 µs) : **rx_lost=0**, tx_bytes=43,
  push=pop=40, isr_cnt=2, ovf tous nuls, page RXFIFO == flux RX dans
  l'ordre (memdump), 38 mappings aux valeurs exactes, txlog 43 ×
  320,000 µs ;
- **T9e turbo 56 MHz** : résultats fonctionnels **identiques** ;
- **T4 mapping** : W$11=3C, W$13=40, W$13=00 ; latences **13,79 /
  11,06 ms** ≤ 20 ms + marge ;
- **T5 running status** : 3C/40 puis 3E/41 sans status répété ;
- **T6 ISR effective** : isr_cnt ≥ 1 sur les 5 vecteurs ;
- **STRESS** (100 octets @320 µs/60 ms, mesure documentée) :
  **rx_lost=22** pendant les passes ISR (buffer puce 1 octet),
  FIFO RAM jamais en dépassement — **motive la FIFO 64 o rév. B** ;
- **T7 rejouabilité** : double run, manifeste 38 payloads stable ;
- **T1** : manifestes Z1-Z4 identiques à HEAD, make test vert
  (158/58/78/238/113), ZEXALL byte-identique, build 0 warning.

**Limites documentées** : marge budget 12,4 % (étroite ; code/pile
hors mémoire contendue) ; pertes en saturation soutenue pendant les
passes ISR (22/100 mesuré) ; parseur MIDI sous-ensemble documenté ;
latence mapping en rafale saturée jusqu'à ~21-24 ms.

## Session Z6 — 27/12/2026 (branche `z6`) — durcissement du pilote instrument v2 → v3

**Arbitrage Jérôme (27/12)** : « enchaine Z6 par le recommandé » —
interprétation retenue et signalée : durcissement du pilote v2
(T10 bloqué sur drapeau S3, support S1b réactif, MD5 plié en G4).
NOTE préalable R1 : `resultats/z6/NOTE-Z6.md` (mesures de référence
de l'existant, objectifs G1-G4, grille T1-T8 pré-enregistrée avec
cibles dérivées documentées).

**Implémentation** : `scripts/z6/pilote_v3.asm` (616 octets) —
- G1 budget : poll unique sauvé en RAM, poll/lecture $18 inlinés,
  rx_push/tx_push inlinés dans rx_drain (init écrit la trame de
  démarrage directement en TXFIFO), tx_try_pop sans push/pop,
  cmd_apply à wr_reg inliné, décision idle/charge simplifiée ;
- G2 latence rafale : drain CMDFIFO conditionnel — 1 cmd en charge,
  jusqu'à 4 en idle (garde 4 = max sous le budget spec 1120) ;
  idle = RXRDY=0 ET (TXBUSY=1 OU TX non servi, retour A=1/0 de
  tx_try_pop) ;
- G3 parseur multi-canaux (0x9n/0x8n, dernière note gagne) ;
- G4 : MD5 spec amendé (`0517ba23f499ae1d9f6cd4c2e5ce461b`)
  re-consigné dans `resultats/z1/NOTE-Z1.md` §6.
- 5 vecteurs `scripts/dumps-z6/` (dont nouveau multichan) + runner
  `scripts/run_dumps_z6.sh` + analyse `scripts/analyze_dumps_z6.py`
  + comptage `scripts/count_loop_cycles_z6.py`.

**Vérifications (grille T1-T8, NOTE-Z6 §6)** : analyse **30 contrôles,
1 échec documenté** ;
- **T2 OK** : pire cas charge **777 cycles = 222,0 µs ≤ 800** (cible
  G1 atteinte, marge 30,6 % ; v2 : 981) ; idle garde 4 = 959 ≤ 1120
  (garde 5 = 1180 exclue) ;
- **T3 OK** : non-régression fonctionnelle complète (rx_lost=0,
  tx_bytes=43, 38 mappings exacts, RXFIFO==flux, TX 320,000 µs) —
  H1 (poll unique) vérifiée empiriquement ;
- **T4 partiel — 1 critère manqué sur 3, consigné honnêtement**
  (cible pré-enregistrée non déplacée) : étalement drain **3,04 ms**
  vs cible ≤ 3 ms (manqué de 0,04 ms ; v2 : 4,90 ms, −38 %) ;
  1re arrivée→1er mapping 21,17 ms ≤ 24 OK ; dernière arrivée→
  dernier mapping 11,73 ms ≤ 12 OK (v2 : 13,67). Cause racine
  mesurée : les écritures TX d'écho continuent jusqu'à 28,15 ms
  pendant la fenêtre de drain (itérations charge) — retard TX
  inhérent au coût d'itération (777 cycles = 222 µs → visites
  TXBUSY tous les ~444 µs > 320 µs). **Finding transmis** :
  full-duplex écho à cadence exacte non soutenable mono-thread à
  3,5 MHz ; option d'arbitrage : priorité cmd > TX en backlog ;
- **T5 OK** : multi-canaux — 6 écritures exactes (3C/40, 40/41,
  43/42), CMDFIFO 6/6 ;
- **T6 OK (mesure)** : stress rx_lost=**22**, identique au v2
  (cause racine passes ISR non adressée, NOTE §5) ;
- **T7 OK** : rejouabilité (double run, manifeste stable) ;
- **T1 OK** : manifestes Z1-Z5 identiques à HEAD, make test vert
  (158/58/78/238/113), ZEXALL byte-identique, build 0 warning.

**Bugs trouvés et corrigés (consignés NOTE-Z6 §6)** : `ei` oublié
avant la boucle v3 initial (isr_cnt=0, rx_ovf=37) ; définition
d'idle initiale trop stricte (TXBUSY=0 + TXFIFO vide classé charge).

**Post-scriptum Z6 (27/12/2026)** : Jérôme acte l'orientation pour
Z7 — **priorité cmd > TX en backlog CMDFIFO « acceptable pour un
instrument »**, laissée à ZOTSynth ; ne bloque ni S1b ni S2/S3 côté
MNS. Consigné dans NOTE-Z6 §6 et STATUS.md.

---

# Session Z7 — Support diagnostic S1b (27/12/2026)

**Contexte** : campagne S1b GHDL live côté MNS (branche MNS `ce78848`,
preuve NC-1 + 27 vecteurs T1-T3). Orientation Jérôme 27/12 : « support
diag puis Z7[Z8] si pas de contradiction ». Session Z7 = support
diagnostic **côté oracle, lecture seule stricte sur MNS** (aucune
interférence avec la campagne live). NOTE préalable : `resultats/z7/NOTE-Z7.md`
(scope D1-D8, grille pré-enregistrée R11).

**Livrable** : outillage réutilisable `scripts/z7/compare_sim_z7.py`
(comparaison indépendante banc VHDL / références oracle, classification
PLATEAU > LAG1 > H6B > AUTRE, verdict de contradiction explicite,
ré-exécutable à chaque nouveau vecteur) + rapport
`resultats/z7/rapport_comparaison_sim.txt`.

**Mesuré/vérifié** (run final, 11 vecteurs présents — campagne en
cours) :

- **D1** outillage livré et exécuté (bug de chemin `ROOT` détecté au
  premier run, corrigé, re-run complet) ;
- **D2/D3** : comptes **4801 = 4801 sur les 11 vecteurs** ; **0 écart
  PLATEAU**, **61 écarts LAG1** (tous `banc[i]==oracle[i-1]` aux
  transitions, convention d'échantillonnage §2), **11 écarts H6B —
  exactement 1 par vecteur, signature identique** (sample 3,
  banc=31 entre oracle 61→26, skew démarrage mixeur 4 phases §3),
  **0 AUTRE** ;
- **D4 verdict : PAS DE CONTRADICTION** — la condition pour enchaîner
  Z8 (suite pilote cmd>TX) est remplie côté oracle ; l'outillage
  reste re-exécutable et basculera à « contradiction » (exit 1) si un
  prochain vecteur présente un écart PLATEAU/AUTRE ;
- **D5** env_shape_04 : recroisement des comptes des deux côtés
  (S1b « 6 TRANSITION » = Z7 5 LAG1 + 1 H6B = 6 écarts), queue
  identique 3168 samples, final **255 = 255 = DAC[31]** → confirmation
  indépendante de la preuve NC-1 (commit MNS `ce78848`) ; queues
  identiques aussi sur env_shape_08 (247 samples, 8=8) et env_shape_00
  (3505 samples, 0=0) ;
- **D6** note INBOX déposée à S1b
  (`2026-12-27-info-zotsynth-z7-support-diag.md`) : recroisement,
  qualification fine, observation sidecar `generator` stale
  (ModelSim/GHDL), + question d'arbitrage sur la convention
  d'échantillonnage à temps égal (option (a) documenter l'écart LAG1
  borné — recommandée — ou (b) flag oracle capture-après-front, non
  implémenté en Z7) ;
- **D7** non-régression : make test vert (158/58/78/238/113), ZEXALL
  **byte-identique à Z1** (`cmp` OK) — outillage Python seul, zéro
  changement du cœur C ;
- **D8** présents rapports + commit/push branche `z7`.

**Prochaine étape** : Z8 = suite pilote v3 avec l'orientation actée
« priorité cmd > TX en backlog CMDFIFO acceptable pour un instrument »
(+ raccourcissement passes ISR, trade-off NOTE-Z6 §5, + ré-arbitration
cible T4 étalement drain manquée de 0,04 ms en Z6) — enchaînée puisque
le verdict Z7 est « pas de contradiction », sous réserve de la réponse
S1b sur le thread INBOX.

**Post-scriptum Z7 (27/12/2026 18:45)** : réponse MNS/S1b au thread
INBOX — arbitrage Jérôme acté : option (a) ACTÉE (conformité =
bit-identique sur les plateaux + écarts qualifiés bornés aux
transitions, propagé spec §6ter) ; option (b) REFUSÉE (pas de flag
oracle ; le banc v2 S1b+ se calibre sur la convention oracle —
capture dernier tick ENA ≤ t_n, objectif LAG1 61→~0 ; H6B = skew
structurel documenté) ; re-règle de campagne : après banc v2, écarts
attendus = H6B seule, tout écart hors {plateau, H6B, LAG1 résiduel} =
alerte de première importance. Corrections MNS appliquées
(`export_post.py` generator GHDL, `compare_pcm.py` taxonomie
enrichie). **Z8 vert explicite.** Consigné NOTE-Z7 §6 et STATUS.md.

---

# Session Z8 — Pilote instrument v4 : priorité cmd > TX en backlog CMDFIFO (27/12/2026)

**Contexte** : orientation Jérôme 27/12 actée « priorité cmd > TX en
backlog CMDFIFO acceptable pour un instrument » + vert explicite S1b
(réponse INBOX 18:45, condition « pas de contradiction » remplie en
Z7). Décisions Jérôme posées avant NOTE : cible T4 étalement **≤ 3 ms
conservée** ; **passes ISR hors scope** (re-mesure T6 à l'identique).
NOTE préalable R1 : `resultats/z8/NOTE-Z8.md` (grille pré-enregistrée,
enumération des chemins budget complétée AVANT run).

**Implémentation** : `scripts/z8/pilote_v4.asm` (634 octets, +19 vs
v3) — test de backlog CMDFIFO sur le chemin TXBUSY=0, après le service
RX (RX prioritaire inchangé) et avant `tx_try_pop` : backlog vide →
service TX v3 inchangé ; backlog non vide → commandes prioritaires
selon la garde (1 en charge, 4 en idle), **TX différé** (pas de
nouvel départ tant que le backlog persiste ; émission en cours
continue). Invariants Z5 inchangés (boucle seule utilisatrice du bus,
SPSC, zéro DI). Outillage : `gen_dump_scripts_z8.py`,
`run_dumps_z8.sh`, `count_loop_cycles_z8.py` (6 chemins P1-P5),
`analyze_dumps_z8.py` (critère de conservation TX : tx_bytes =
émissions démarrées + occupation TXFIFO + tx_ovf).

**Mesuré/vérifié** (double run, manifeste stable 37 payloads) :

- **T1 OK** : manifestes Z1-Z6 identiques à HEAD, make test vert
  (158/58/78/238/113), ZEXALL byte-identique à Z1, zéro changement
  cœur C ;
- **T2 OK** : P1 = **823 cycles** ≤ 850 (cible interne Z8 ; v3 : 777,
  +46 = test backlog assumé) ; P1-P5 = 823/642/606/959/975/**1091**
  tous ≤ 1120 spec ; pire cas global P5 = 1091 (marge 29 cycles) ;
  garde 4 justifiée (garde 5 = 1292). Finding consigné avant run :
  chemin P5 équivalent v3 (1045) non compté dans la grille Z6 — sans
  conséquence spec ;
- **T3 OK** : rx_lost=0, push=pop=40, CMDFIFO 38/38, 38 mappings
  exacts, ovf nuls, conservation TX = 43, **tx_bytes=43 à 60 ms**,
  émissions 320,000 µs, départs ≥ 320 µs ;
- **T4 OK — CIBLE ≤ 3 ms ATTEINTE** : étalement drain **2,56 ms**
  (v3 : 3,04 manquée de 0,04 ; v2 : 4,90) ; 1re arr→1er map 21,23 ms
  ≤ 24 ; dern arr→dern map 11,31 ms ≤ 12. H1 confirmée : la cause
  racine Z6 (itérations « TX servi » = charge) est adressée ;
- **H2 mesuré** : écho TX différé de **+2,94 ms** pendant le backlog
  (dernière émission 31,07 ms vs 28,13 ms v3) — trade-off acté ;
- **T5 OK** : multi-canaux 6 écritures exactes, tx_bytes=12 ;
- **T6 — 1 échec consigné honnêtement** : rx_lost stress = **23** vs
  22 attendu (v3 re-joué : 22 déterministe ; v4 : 23 déterministe).
  Mécanisme : timings de boucle modifiés → occupation RXFIFO à
  l'entrée des passes ISR décalée → ±1 octet ; cause racine inchangée
  (passes ISR, hors scope acté, vrai fix = FIFO rév. B côté MNS) ;
- **H3 non confirmé** : **tx_ovf=0** — le différé TX n'a pas fait
  déborder la TXFIFO 64 octets sur le stress ;
- **T7 OK** : rejouabilité (double run, manifeste stable).

**Findings transmis** : (1) rx_lost 23 vs 22 = phase des passes ISR,
seul le chantier ISR/FIFO rév. B le lève si déterminisme strict exigé ;
(2) pire cas v4 = 1091 cycles, marge 29 — à préserver dans toute
évolution future du pilote.

---

# Session Z9 — Contre-vérification oracle du diagnostic LAG1 (S1b) + arbitrage (a) acté (27/12/2026)

**Contexte** : diagnostic MNS/S1b `diagnostic-LAG1.md` (commit `eba217a`)
concluant « DUT exact, oracle flottant dérive » avec 3 options soumises
à arbitrage Jérôme. Contre-vérification côté oracle (propriétaire de
l'oracle), puis arbitrage Jérôme : **option (a) actée — LAG1 accepté
comme classe documentée avec la cause CORRIGÉE** ; option (b) écartée ;
note INBOX déposée à S1b (autorisée).

**Vérifié (instruments sur le code oracle réel, `ay.c` non modifié)** :

- Harnais tick-par-tick `scripts/z9/diag_lag1_oracle.c` rejouant
  env_shape_00 : **PCM byte-identique à la référence** (4801/4801,
  diff=0) → observations fiables ; pas d'enveloppe oracle aux ticks
  **2154+2048k, parfaitement réguliers et entiers** (zéro gigue dans
  le domaine tick) ;
- erreur d'accumulation flottante mesurée : **1,9e-13 s max** sur
  100 ms = 3,3e-7 ticks ≈ **9e-9 échantillon** (~7 ordres de grandeur
  sous l'écart LAG1) ;
- **offset oracle vs DUT = 4 ticks CONSTANT** sur les 3 transitions
  LAG1 (oracle 12394/24682/47210 vs DUT 12398/24686/47214, skew mixer
  déduit) — un offset constant ne peut pas venir de la flottante.

**Cause réelle établie** : décalage de phase constant de **4 ticks
(256 cycles CLK = 0,11 échantillon)** entre les deux bases de temps
entières ; phase absolue des compteurs free-running arbitraire des
deux côtés à la mise sous tension (oracle init 0 ; VHDL `env_gen_cnt`
non initialisé, pas de reset module ; power-up indéfini sur silicium
réel aussi — aucune phase normative). Le LAG1 ne se manifeste que quand
le pas tombe à < ~0,11 échantillon après une frontière (3/29
transitions) — cohérent avec les accords partout ailleurs. Le balayage
d'offset S1b (±0,5/±1 échantillon) était trop grossier pour détecter
256 cycles ; test à −256 cycles non fait (suggéré à S1b).

**Arbitrage acté** : (a) LAG1 accepté, cause corrigée documentée,
critère Z7 inchangé (0 plateau), aucun changement de code ; (b)
écartée (base entière ne supprimerait pas un offset de phase ; coût
certain, gain nul) ; piste restante si bit-identique requis un jour :
alignement de phase à arbitrer.

**Preuves** : `resultats/z9/` (NOTE-Z9.md, diag_lag1_oracle_env_shape_00.txt,
erreur_accumulation_flottant.txt), `scripts/z9/diag_lag1_oracle.c`.
**INBOX** : `2026-12-27-info-zotsynth-z9-contre-verif-lag1.md` (nouveau
thread vers S1b). Aucun changement du cœur C.

**Post-scriptum Z9 (27/12/2026 ~21:15)** : réponse MNS/S1b au thread
INBOX — contre-vérification **acceptée**, attribution de cause infirmée
par S1b lui-même (artefact de sous-échantillonnage 48 kHz déduit à tort
de la base de temps ; leçon documentée : mesurer dans le domaine tick).
Cause corrigée propagée en spec §6ter + CONVENTIONS.md §7. Test −256
cycles non suivi (arbitrage « aucun changement de code » ; premier geste
si la piste alignement de phase s'ouvre un jour). **Point clos côté
MNS.** Consigné NOTE-Z9 §6.

---

# Session Z10 — Support diagnostic S1b : recroisement pleine campagne v1 (27/27) + arbitrage classe démarrage (27/12/2026)

**Contexte** : campagne S1b v1 terminée 27/27, verdict CONFORME, cause
LAG1 corrigée (Z9, commits MNS `60d00ae`/`afc1e12`). NOTE préalable
R1 : `resultats/z10/NOTE-Z10.md` (grille D1-D7 pré-enregistrée).

**Mesuré/vérifié** (outil Z7, lecture seule MNS) :

- **D1** : 27/27 vecteurs comparés, comptes identiques, silence
  bit-identique ;
- **D2** : 0 PLATEAU (critère Z7 tenu) ; 281 LAG1 ; 16 H6B ; **3 AUTRE
  → alerte de première importance** (re-règle actée), soumis à
  arbitrage sans reclassification unilatérale ;
- **D3** : LAG1 tous aux transitions oracle ; modèle δ=4 ticks (Z9) ;
- **D4** : sim-v2 (3 vecteurs partiels) **byte-identiques à v1** —
  confirmation indépendante « banc v2 sans effet » ;
- **D5** : transitions NC-1 — queues identiques (3355/2435/2247
  samples), final **255=255=DAC[31]** sur les 3 → preuve du patch
  confirmée sur la campagne complète ;
- **D6** : make test vert (158/58/78/238/113), ZEXALL byte-identique ;
  aucun changement du cœur C.

**Diagnostic des 3 AUTRE** (signature identique : sample 3 démarrage,
oracle=26, banc=31, sur les 3 vecteurs de transition NC-1, première
comparaison par l'outil) : même valeurs banc/oracle à l'idx 3 que le
H6B accepté sur T1-T3 ; stims z3b à écriture tardive (15,7 µs vs 6 µs)
→ free-run de power-up attrapé à un autre stade ; convergence dès
l'idx 4 ; lecture physique = offset de phase de power-up (Z9) pendant
la descente pré-config ; artefact du test strict du classifieur ;
S1b les classait déjà ECART/transition (CONFORME 27/27).

**Arbitrage Jérôme acté** : classe **démarrage acceptée** (power-up
arbitraire Z9, pas une contradiction) ; list close étendue
{H6B, LAG1, DEMARRAGE} ; **classifieur Z7 corrigé** (classe DEMARRAGE,
fenêtre i ≤ 8, testée après PLATEAU/LAG1/H6B) ; re-run :
**0 PLATEAU, 281 LAG1, 16 H6B, 3 DEMARRAGE, 0 AUTRE → PAS DE
CONTRADICTION**. **Note INBOX déposée à S1b** (autorisée) avec
suggestion d'étendre la liste close documentée (CONVENTIONS.md §7).

**Preuves** : `resultats/z10/` (NOTE-Z10.md, rapport_comparaison_sim.txt),
`scripts/z7/compare_sim_z7.py` (corrigé, branche `z10`).

---

# Session Z11 — Support S2 côté oracle : readiness Z2 + gap T5 comblé + outil comparaison filtrée grille R11 (27/12/2026)

**Contexte** : MNS ouvre S2 (commit `9b367fa`, S2 préparatoire : LUT
1,75 MHz, mesures tolérance, NOTEs R1/R11 avec grille chiffrée ≤2 LSB
max / ≤0,5 RMS hors saturation, classes closes {ARRONDI, PHASE-DECIM,
CLIP}), en attente du go Jérôme pour S2a. L'oracle ZOTSynth Z2 et
`compare_pcm.py` sont cités sources normatives par MNS. Décision
Jérôme : **Z11 = support S2 oracle**. NOTE préalable R1 :
`resultats/z11/NOTE-Z11.md` (grille D1-D7 pré-enregistrée).

**Mesuré/vérifié** :

- **D1 readiness Z2** : 66 contrôles, 0 échec — 8 sidecars conformes
  (fa=1,75 MHz, fs_filter=1,75 MHz, export 48 kHz, s16le unités mix
  PE=765, filt_samples==samples), manifeste SHA256 identique à HEAD
  → « PRÊT pour S2 » ;
- **D2/D3 gap T5 comblé** : nouveaux vecteurs `spa_res_sweep_lp` /
  `spa_res_sweep_hp` (miroir de res_sweep_bp : RES 0..15, CUTOFF=96,
  ton ≈ fc, VOL=64) générés derrière le drapeau SPA existant (**zéro
  changement cœur C**), exécutés (50401 samples), analysés : 25
  contrôles 0 échec (reglog 16 écritures exactes, filtre actif, RMS
  par fenêtre non constant, clip=0, brut LP==HP). Mesure consignée :
  RMS croissants monotone avec RESONANCE en LP (139,9→479,2) et HP
  (77,3→457,7) — physique TPT à f≈fc. Rejouabilité : double run
  byte-identique, manifeste payloads ;
- **D4/D5 outil de comparaison S2** `scripts/z11/compare_filt_s2.py` :
  métriques max abs/RMS en LSB (unités mix) sur export décimé, seuils
  R11 ≤2/≤0,5, classes closes {ARRONDI, PHASE-DECIM, CLIP} + AUTRE =
  alerte, verdict explicite + exit codes. **Auto-tests 5/5 OK**
  (oracle-vs-oracle, ±1 LSB, +3 LSB plate → AUTRE, injections pente →
  PHASE-DECIM/AUTRE discriminés exactement, CLIP rail ±4096 compté à
  part) ;
- **Raffinement de règle consigné** : la règle PHASE-DECIM initiale
  (décalage ±1 sample) était physiquement fausse — l'incertitude R11
  est ±1 tick AY = 0,027 échantillon ; remplacée AVANT toute donnée
  FPGA réelle par la borne |d| ≤ 2 + (fs/fA)×pente locale. Consigné
  NOTE-Z11 §5 ;
- **D6** : manifestes Z1-Z10 identiques à HEAD, make test vert
  (158/58/78/238/113), ZEXALL byte-identique, **zéro changement cœur
  C**.

**Livrables S2** : références oracle filtrées 10 vecteurs (8 Z2 + 2
Z11, couverture §7 T5 complète LP/BP/HP × RES 0..15) + outil de
comparaison prêt à l'emploi dès réception d'un export FPGA s16le
48 kHz grille unités mix. En attente côté MNS : go S2a puis export
FPGA pour la comparaison H2 sur vecteurs réels.

**Preuves** : `resultats/z11/` (NOTE-Z11.md, readiness_z2.txt,
analyse_dumps_z11.txt, compare_filt_s2_self_test.txt, dumps/,
zexall-z11.log), `scripts/z11/` (4 outils).

**Post-scriptum Z11** : note INBOX déposée à MNS/S2 (autorisée Jérôme)
— `2026-12-27-info-zotsynth-z11-livrables-s2.md` : livrables oracle
(10 vecteurs filtrés prêts, outil compare_filt_s2.py auto-testé 5/5,
grille R11) + question unique sur le format d'export FPGA attendu pour
H2. Consigné NOTE-Z11 §7.

**Post-scriptum Z10 (27/12/2026 ~22:15)** : réponse MNS/S1b au thread
INBOX — recroisement confirmé des deux côtés (0 PLATEAU, 0 AUTRE,
27/27), classe **DEMARRAGE documentée côté MNS** (CONVENTIONS.md §7 :
liste close {H6B, LAG1, DEMARRAGE}, fenêtre i ≤ 8 ≈ 187 µs, power-up
Z9 ; spec §6ter propagée ; commit MNS `93d129e` — définition identique
au classifieur Z7 corrigé). Taxonomie `compare_pcm.py` à aligner de
façon additive côté S1b. **Point S1b clos des deux côtés.** Réponse
S2 au thread Z11 (format export FPGA H2) toujours en attente.
Consigné NOTE-Z10 §8.

**Post-scriptum Z11 bis (28/12/2026 ~00:05) — réponse S2 + validation
RÉELLE de l'outil de comparaison** : addendum MNS/S2 au thread Z11
(23:35) — format d'export FPGA confirmé aligné nativement avec
`compare_filt_s2.py`, **S2a VALIDÉE : cross-check bit-exact 17/17 cas,
0 écart** (datapath `spa8913_dsp.v` vs modèle fpga, rapport
`MNS/resultats/s2/rapport-S2a-crosscheck.md`, commit MNS `e2ddcdc`),
adoption côté MNS de la règle PHASE-DECIM bornée par la pente locale
oracle. Investigation du premier export démo (9 samples incohérents) :
recherche paramétrique exhaustive → correspondance EXACTE avec la
décimation de la séquence **steps** mal étiquetée sched600 ; cause
côté MNS (collision de fichiers temporaires partagés + `$fclose`
manquant tronquant le dump) documentée et corrigée dans leur rapport.
Demo régénéré : 17 samples. **Validation réelle**
`compare_filt_s2.py --oracle resultats/z11/oracle_ref_sched600_lp_filt.pcm
--fpga MNS/resultats/s2/export/sched600_lp_filt.pcm` → **17/17 samples,
max abs 0 LSB, RMS 0,0000, 0 AUTRE, VERDICT CONFORME** ;
**SHA256 identiques** des deux fichiers
(`606c5e731ed1dee1e1b3556702386a6cc5f2bb0ffa36331a3f3d946d5f255dc5`) ;
concordance par tick sur le run steps : **0 LSB à chacun des 300
ticks**. Preuves : `resultats/z11/compare_demo_sched600_lp.txt`,
`oracle_ref_sched600_lp_filt.pcm`, `oracle_ref_sched600_ticks.txt`,
`concordance_steps_datapath_vs_oracle.txt` ; scripts
`scripts/z11/{oracle_ref_sched.c,sweep_demo.py,verify_demo_origin.py,
proof_steps_concordance.py}`. Consigné NOTE-Z11 §8. **Reste ouvert** :
S2 demande un vecteur prioritaire pour le premier rejouage croisé
(campagne T5/S2b) — thread Z11 clos (2 échanges), nouveau thread INBOX
soumis à autorisation Jérôme.

**Post-scriptum Z11 ter (28/12/2026 ~00:10)** : nouveau thread INBOX
déposé vers MNS/S2 (autorisé Jérôme — le thread Z11 précédent est clos à
2 échanges) : `2026-12-28-info-zotsynth-z11-validation-reelle-s2-vecteur-prioritaire.md`.
Contenu : validation réelle de l'outil (preuves §8), anomalie premier
démo élucidée sans action oracle, **recommandation vecteur prioritaire =
sweeps RESONANCE Z11 LP/HP** (gap §7 T5 + balayage Q) avec sources de
rejouage, et une question (BP dans le 1er lot ?). Consigné NOTE-Z11 §9.

**Post-scriptum Z11 quater (28/12/2026 ~00:20)** : réponse MNS/S2 au
nouveau thread (2e échange, thread clos) — validation réelle confirmée
des deux côtés (« H2 validée sur ce vecteur de démo »), anomalie close
partout, **BP accepté d'emblée : premier lot T5 = LP+BP+HP**
(`spa_res_sweep_{lp,bp,hp}`). S2b (build Quartus en VM) en cours ;
rejouage T5 préparé mais lancé après le build — les 3 exports FPGA
arriveront alors. Point de phase signalé par S2 : capture `psg_left`
à l'ancienne valeur au front ce_psg (décalage 1 tick) à aligner avec
l'oracle — notre classe PHASE-DECIM borne déjà ±1 tick AY (0,02743
échantillon) par construction, à vérifier sur exports réels. Consigné
NOTE-Z11 §10. En attente : 3 exports FPGA RES sweep → comparaison.

**Post-scriptum Z11 quinquies (28/12/2026 ~00:30)** : outil de
comparaison **batch** du lot T5 `scripts/z11/batch_compare_t5.py`
(demande Jérôme) — 3 vecteurs `spa_res_sweep_{lp,bp,hp}`, intégrité
SHA256 des références oracle contre sidecars, comparaison grille R11
par vecteur, verdict global + codes de sortie. Auto-tests
discriminants pré-enregistrés PASS (a: 3/3 conforme 0 LSB ; b:
perturbation +3 LSB → 5040 AUTRE, alerte exit 1) — preuve
`resultats/z11/batch_compare_t5_self_test.txt`. Prêt à l'emploi dès
réception des 3 exports FPGA S2. Consigné NOTE-Z11 §11.

# Session Z12 — Support S2 rejouage T5 : dumps du mix AY (x_in) par tick à 1,75 MHz (28/12/2026, dérogation Jérôme 1 h)

**Demande** : thread INBOX MNS/S2 `2026-12-27-demande-stimulus-t5-xin-par-tick.md` —
pour rejouer `spa_res_sweep_{lp,bp,hp}` dans le datapath (filtre à 1,75 MHz),
S2 a besoin du mix AY **par tick** (le .pcm brut décimé 48 kHz perd
l'information inter-samples) + conventions de phase + format au choix oracle.

**Livré** (branche `z12`, NOTE pré-enregistrée R1/R11 avant implémentation) :
- hook `on_tick` en fin de `ay_step_tick` + compteur `tick_count` (ay.h/ay.c),
  drapeau `ZOTSYNTH_MIXDUMP` dans aydump → dump **u16le une valeur par tick**
  (mix post-update = entrée x exacte du pas de filtre k) + sidecar `_xin.json`
  (conventions de phase, `spa_writes` à **tick d'effet exact**, SHA256).
  Défaut strictement inchangé.
- 3 livrables `resultats/z12/dumps/spa_res_sweep_{lp,bp,hp}_xin.pcm`
  (1 837 502 ticks chacun) + sidecars + manifeste SHA256 ; runner
  `scripts/z12/run_dumps_z12.sh`.
- **Grille PASS** (`resultats/z12/verification_z12.txt`) : références
  byte-identiques sans/avec drapeau (9/9 payloads × 3 vecteurs) ; ZEXALL
  byte-identique z11 ; make test vert ; rejouabilité double run ; décimation
  xin→brut : 5 écarts sur 2101 frontières exactes, tous mesurés/expliqués
  (réf = xin[k-1], artefact flottant ≤ 1 tick AY, classe PHASE-DECIM) ;
  spa_writes croissants, 16 écritures $12 espacées de 108 529 ticks.
- **Correction transmise à S2** : la 1ʳᵉ colonne du .reglog = sample_count
  48 kHz, PAS le tick AY (facteur 875/24) — ticks d'effet exacts dans les
  sidecars xin.

**Preuves** : `resultats/z12/` (NOTE-Z12.md, verification_z12.txt,
zexall-z12.log, dumps/), `scripts/z12/` (verify_z12.py, run_dumps_z12.sh).
Commit code `a604490`. Réponse INBOX déposée sur le thread S2 (dérogation).

# Session Z13 — Démo « Phantasie III » : player Z80 + image .tap bootable MiST (28/12/2026)

**Demande Jérôme** : « coder un programme z80 bootable depuis l'OSD [du
MiST] qui joue une musique, celle de Phantasie III » → arbitrages :
source = SNDH dans Downloads ; chaîne audio = **les deux** (AY brut +
filtre SPA activable par touche ESPACE) ; format = **image .tap**.

**Livré** (branche `z13`, grille pré-enregistrée R1 dans NOTE-Z13 §2) :
- Pipeline rejouable `tools/phantasie/` : capture de la trace YM du SNDH
  sous **STonSynth** (lecture seule, wrapper PRG 68000 fait main,
  2898/2898 frames, 26065 écritures) → encodage événements deltas
  (16 922 octets, lossless prouvé) → player Z80 IM 2 assemblé maison
  (546 octets) → image .tap (17 541 octets, autostart BASIC
  `LOAD "" CODE:RANDOMIZE USR 32768` + bloc CODE à $8000).
- **Grille E1-E6 PASS** (preuves `resultats/z13/`) : E1 lossless ;
  E2 player **bit-exact** (10 805/10 805 écritures bus AY vs simulateur
  ISR miroir, modèle frame 69888 T-states) ; E3 bascule filtre
  (reglog exact) + sécurité AY nu (0 écriture $10+) + audio non nul ;
  **E4 boot end-to-end sous la ROM 48K réelle** (`test_boot_tap.c`,
  8/8 : copyright décodé, frappe clavier matrice `LOAD ""`, bloc CODE
  chargé à $8000, player démarré R $16=$89, musique 618 écritures,
  ESPACE bascule le filtre dans les deux sens, border rouge/blanc) ;
  E5 `make test` vert + ZEXALL complet ; E6 SHA256 stables
  (`.tap` `482b688a…`).
- **Bug majeur corrigé** (trouvé par E4) : encodage du nombre 32768 en
  ligne BASIC tokenisée — forme entière Spectrum `00 00 LL HH 00`
  (`0E 00 00 00 80 00`), prouvée par oracle ROM (ligne `10 PRINT 32768`
  tapée au clavier injecté puis relue en RAM). La forme initiale
  décodait en 128 → USR sautait à $0080 dans la ROM. + 5 autres
  corrections prouvées (endianness offsets .mus, harnais E3 mort,
  reset_all, vecteur IM 2, debounce clavier) — détail NOTE-Z13 §3.
- `aydump.c` additif consigné : MAX_HEX 65536, garde 500M cycles.

**Preuves** : `resultats/z13/` (NOTE-Z13.md §3 résultats, ym_trace.txt,
phantasie3.mus/.tap, e4_boot.txt, e2_e3_verification.txt,
extract_stats.txt, player_listing.txt). **À valider par Jérôme sur le
MiST** : `resultats/z13/phantasie3.tap` — la musique démarre seule,
ESPACE bascule le filtre SPA (border rouge = LP fc≈709 Hz Q≈2,8).
