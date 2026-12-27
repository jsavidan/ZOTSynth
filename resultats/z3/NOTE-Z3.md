# NOTE-Z3 (préalable R1) — UART MIDI simulée $18/$19 + programme de test Z80

- Session : Z3, branche `z3` (empilée sur `z2` @ `ae3cb44`)
- Date : 27/12/2026
- Spec : `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` rév. 0.1,
  §2 (carte), §3bis (UART MIDI), §6ter (T8/T9/T10)
- Statut : NOTE préalable écrite AVANT implémentation (règle R1).

## 1. Objet du jalon (rappel commande)

$18/$19 fonctionnels : RX alimenté par un fichier d'octets MIDI, TX écrit
vers un fichier. Pas de CoreMIDI. Objectif : tester le pilote Z80, pas la
latence réelle. Livrable : programme de test Z80 minimal (lit $19, draine
$18, écrit les registres du filtre) = prototype du futur pilote
instrument.

## 2. Assembleur — DECIDE (arbitrage Jérôme 27/12, session Z3)

« si c'est facile à installer ok, sinon asm custom en python ».
Constat mesuré : pasmo/sjasmplus absents de Homebrew (`brew info` :
« No available formula ») ; récupération des sources pasmo échouée
(404 / page HTML — pas d'accès réseau exploitable). **Décision :
assembleur custom en Python** (`scripts/z80asm.py`), sous-ensemble Z80
suffisant pour le pilote (chargé en 0x8000, DI, boucles, OUT (C),A /
IN A,(C), LD/DJNZ/JR/JP, etc.), avec listing désassemblé commenté dans
les scripts de dump (convention Z1/Z2 conservée : le hex est commité,
rejouabilité indépendante de l'outil).

## 3. Modèle UART oracle (proposition, spec §3bis comme autorité)

Constantes : 31250 bauds, trame 10 bits (start + 8 données + stop) →
**temps d'émission d'un octet = 10/31250 = 320 µs exact**.
Base de temps : ticks AY (1,75 MHz, résolution 0,57 µs) — l'UART évolue
dans `ay_step_tick` en mode SPA, même base que le filtre.

- **TX** : écriture $18 acceptée si TXBUSY=0 → émission démarrée,
  TXBUSY=1 jusqu'à t+320 µs, octet appendu au fichier TX ; `txlog` CSV
  (index tick, octet, t_debut, t_fin) pour vérifier T8 (timing 31250,
  trame 10 bits). TXBUSY relu dans $19 bit1. **Écriture pendant
  TXBUSY** : spec = « comportement indéfini » → choix oracle
  déterministe documenté : **octet ignoré + tracé dans le reglog**
  (jamais de file d'attente cachée ; le logiciel doit poller TXBUSY).
- **RX** : fichier d'octets injecté à la cadence réelle MIDI
  (1 octet / 320 µs, premier octet à `rxdelay_ms` paramétrique, défaut
  0) ; à chaque arrivée : si RXRDY déjà à 1 → **octet perdu
  silencieusement** (buffer 1 octet, pas de flag d'overrun en 0.1,
  spec §3bis) ; sinon RXRDY=1, octet dans $18. Lecture $18 → octet +
  **RXRDY effacé**. Mode `rxburst` (clé de script) : tous les octets
  injectés au même instant → vecteur T9 « perte silencieuse au-delà
  d'un octet ».
- **MSTATUS $19** : bit0=RXRDY, bit1=TXBUSY, bits 7:2=0. Reset : UART
  idle (RXRDY=0, TXBUSY=0), fichiers fermés.
- Hors mode SPA : comportement Z2 strict inchangé ($18 lu=0, $19=$00,
  écriture droppée) — bit-identique préservé.

## 4. Vecteurs prévus (spec §6ter)

- **T8 (TX)** : programme Z80 qui émet une trame MIDI (ex. Note On
  0x90 0x3C 0x40) en pollant TXBUSY entre octets ; preuve = fichier TX
  (octets exacts) + txlog (intervalles ≥ 320 µs, émission = 320 µs).
- **T9 (RX)** : fichier RX de N octets à cadence réelle ; programme qui
  polle $19 bit0, lit $18, et **écho chaque octet vers TX** (boucle
  RX→TX = test full-duplex des deux chemins + effacement RXRDY) ;
  variante `rxburst` : 2 octets au même instant → 1 seul lu, pas de
  flag d'overrun (perte silencieuse).
- **Pilote prototype** : programme qui mappe des Note On/Off reçus sur
  les registres du filtre (ex. note → CUTOFF, vélocité → VOLUME/RESONANCE)
  et écho l'état — prototype du futur pilote instrument.
- **T10 (mux MIDI_OUT)** : VOIR QUESTION Q1 ci-dessous.

## 5. Non-régression exigée

- Hors mode SPA : bit-identique Z2 (ZEXALL log SHA256 `8a3ef15f…a46d`,
  make test vert, dumps Z1/Z2 rejouables identiques).
- En mode SPA sans fichier RX/TX : $18/$19 = comportement UART idle Z2
  (lus 0, écritures droppées) → les 8 vecteurs Z2 et les 24 replays
  doivent rester SHA256-identiques.
- ay_test étendu : tests unitaires UART (RXRDY set/effacé, overrun
  silencieux, TXBUSY timing 320 µs, écriture pendant busy ignorée,
  reset idle).

## 6. Arbitrages Jérôme (27/12/2026, session Z3) — ACTÉS

- **Q1 T10 (mux MIDI_OUT) : DIFFÉRÉ** hors Z3. Z3 = UART $18/$19 +
  pilote Z80 + vecteurs T8/T9. Le mux sera simulé quand le drapeau
  « $18/$19 touché depuis reset » sera défini côté MNS en S3 (spec
  §6bis y renvoie explicitement). Consigné ici pour ne pas le perdre.
- **Q2 Formats fichiers : ACTÉ** — TX = octets MIDI bruts + txlog CSV
  (tick, octet, t_début, t_fin) ; RX = octets bruts + clés de script
  `rxfile` / `rxdelay_ms` / `rxburst`.
- **Assembleur : custom Python** (`scripts/z80asm.py`) — pasmo/
  sjasmplus absents de Homebrew, sources non récupérables (réseau).

## 7. Grille de verdict pré-enregistrée (R11, proposition)

| # | Attendu | Preuve |
|---|---|---|
| X1 | Hors SPA bit-identique Z2 (ZEXALL, make test, dumps) | SHA256 |
| X2 | SPA sans RX/TX : $18/$19 idle Z2, vecteurs Z2 inchangés | SHA256 8+24 |
| X3 | T8 : octets TX exacts, émission 320 µs, TXBUSY pollable | txlog + fichier TX |
| X4 | T9 : RXRDY set/effacé, écho RX→TX exact, overrun silencieux sans flag | reglog + TX |
| X5 | Pilote prototype : Note On reçue → registres filtre écrits (reglog) | reglog |
| X6 | Tests unitaires UART (timing, overrun, busy, reset) | ay_test |
| X7 | Rejouabilité double exécution | manifestes SHA256 |
| X8 | Build clean 0 warning, ZEXALL vert | passes |

## 8. Résultats de la grille X (session Z3, 27/12/2026)

| # | Verdict | Preuve mesurée |
|---|---|---|
| X1 | ✅ | make test vert (158/158, 58, 78/78, 238/238, 100/100 asm) ; log ZEXALL **byte-identique** à Z1 (`8a3ef15f…a46d`, `cmp` OK) ; build clean 0 warning |
| X2 | ✅ | `run_dumps_z3.sh` : manifestes Z2 (8 vecteurs + 24 replays SPA) **identiques à HEAD** après les modifs Z3 — UART non attaché = idle Z2 strict |
| X3 | ✅ | T8 : TX = `90 3C 40` ; txlog = 3 émissions de **320,000 µs exactes** (10 bits/31250), départs espacés de 371,4 µs (≥ 320, poll TXBUSY) |
| X4 | ✅ | T9 echo : TX = démarrage + 6/6 octets écholés dans l'ordre, rx_lost=0, chaque lecture $18 suit une $19 avec RXRDY=1 ; T9 burst : seul 0x11 lu, **rx_lost=2**, MSTATUS jamais au-delà de 0x03 (pas de flag d'overrun) ; T9 rate : 20 octets à 320 µs → **18 écholés, 2 perdus silencieusement** (le driver polling-echo ne tient pas le full-duplex à cadence réelle — illustre spec §3bis « drainer en interruption ou par polling serré ») |
| X5 | ✅ | Pilote : reglog = init (W $10=00, W $11=40, W $12=04, W $13=40) puis **W $11=3C, W $13=40, W $11=40, W $13=60** (note→CUTOFF, vélocité→VOLUME) ; Note Off 0x80 seulement écholé ; TX = démarrage + écho des 9 octets |
| X6 | ✅ | ay_test : 31 tests UART (idle Z2, RXRDY set/effacé, arrivées à 320 µs, overrun burst et cadence, TX 320 µs + TXBUSY + écriture pendant busy ignorée, reset idle + schedule réarmé) — 238/238 au total |
| X7 | ✅ | double exécution `run_dumps_z3.sh` → manifeste payload identique ; analyse **80/80** (`analyse_dumps_z3.txt`) |
| X8 | ✅ | `make clean && make all` 0 warning ; ZEXALL 67/67 EXIT=0 ; assembleur : **100/100 encodages de référence** (`scripts/test_z80asm.py`, intégré à `make test`) |

**Bugs d'assembleur trouvés et corrigés en session** (verrouillés par
`test_z80asm.py`) : (1) PUSH encodé 0xC0|rr<<4 au lieu de **0xC5**|rr<<4 —
`push af` produisait 0xF0 = RET P, dépilant l'adresse de retour du CALL
(octet parasite 0x80 observé dans les premiers vecteurs) ; (2) littéral
caractère `'c'` : prenait le guillemet fermant au lieu du caractère ;
(3) ajout du support de `$` (pc courant) et des références avant
(placeholder 0 en passe 1).

**Choix oracle documentés** (spec laisse indéfini) : écriture $18 pendant
TXBUSY → octet ignoré, accès tracé au reglog ; TX muet si pas de callback
mais TXBUSY simulé ; UART attaché seulement si clés rxfile/txfile
présentes (sinon idle Z2 bit-identique) ; événements UART traités aux
frontières de tick AY (résolution 0,57 µs), départ TX quantifié à la
dernière synchro instruction (≤ ~1 µs).

**T10 (mux MIDI_OUT) différé** (arbitrage Jérôme) : à simuler quand le
drapeau « $18/$19 touché depuis reset » sera défini côté MNS en S3.
