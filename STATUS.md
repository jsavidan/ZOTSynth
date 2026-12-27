# STATUS.md — ZOTSynth (ancre de contexte)

Dernière mise à jour : 27/12/2026 ~17:45 (session Z2, terminée).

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

## Prochaine action (Z3)

UART MIDI simulée $18/$19 : RX alimenté par fichier/pipe d'octets MIDI,
TX écrit vers fichier/pipe (pas de CoreMIDI en Z3) ; MSTATUS/RXRDY/
TXBUSY sémantiques spec §3 ; programme de test Z80 minimal (lit $19,
draine $18, écrit les registres du filtre) — prototype du futur pilote
instrument. **Assembleur à arbitrer avec Jérôme en ouverture de session**
(pasmo / z88dk / sjasmplus).

Points transmis à MNS/S2-S3 : finding Z2 « cohérence de phase des 3
canaux TON » (compteurs libres + parité tone_op non contrôlée →
fondamentale annulable ; le vecteur T7 oracle utilise l'enveloppe
partagée retriggée, cohérente par construction) ; vecteurs T5/T7
oracle prêts pour la comparaison filtrée S2.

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
- Z2 (27/12/2026) : registres SPA — lectures W ($10-$13) = 0 ; MODE=3→LP ;
  RESONANCE bits 7:4 masqués ; $14 réservé lu=0/écrit ignoré ;
  CUTOFF/VOLUME >127 ignorés ; STATUS bit1=CLIP sticky auto-effacé à la
  lecture ; ID=$89, REV=$01 ; hors carte lu=0/écrit ignoré ; $18/$19
  UART idle en Z2 (transport Z3) ; VOLUME gain v/64 post-filtre ; CLIP
  par checkpoints double vs rails Q2.30 ±4, pas de clamp.

## Décisions en attente / arbitrages

- **Précision spec §6** (distinction analogique/fonctionnel) annoncée par
  Jérôme : pas encore propagée dans `/Volumes/Fichiers 2/MNS/specs/`
  (MD5 inchangé `50b590c1…`) — re-consigner le MD5 dans
  `resultats/z1/NOTE-Z1.md` §6 quand faite.
- **S2 (côté MNS)** : grille de tolérance chiffrée (max abs / RMS rel.)
  pour la comparaison filtrée oracle/FPGA — NOTE S2 (R1/R11) avant le
  premier build filtré.
- **Z3** : assembleur pour le programme de test Z80 (pasmo / z88dk /
  sjasmplus) — à trancher en ouverture de Z3.
- **Z3** : CoreMIDI plus tard ou jamais (Z3 = fichiers/pipes seulement).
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
- Build : `make all` (8 binaires), `make test` (4 suites),
  `./z80_test --zexall`, `bash scripts/run_dumps.sh`,
  `bash scripts/run_dumps_z2.sh`, `python3 scripts/analyze_dumps.py`,
  `python3 scripts/analyze_dumps_z2.py`, `python3 scripts/compare_pcm.py`.
