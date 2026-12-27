# STATUS.md — ZOTSynth (ancre de contexte)

Dernière mise à jour : 27/12/2026 ~15:25 (session Z2, en cours).

## État vrai

- **Z0 FAIT** (branche `z0`, poussée) : fork cloné, build M1 OK, ZEXALL
  67/67. Commit amont figé `1cb85ab`.
- **Z1 FAIT** (branche `z1`, poussée) : AY minimal derrière drapeau,
  24 dumps de référence, ay_test 145/145, analyse 423/423, ZEXALL 67/67
  (log SHA256 identique à Z0). **Archives Z1 à fA = 1 773 450 Hz**
  (historique branche `z1`).
- **Z2 EN COURS** (branche `z2`, poussée) : NOTE-Z2 écrite
  (`resultats/z2/NOTE-Z2.md`), arbitrages Q1-Q5 actés (s16le + scaling
  <<20, CLIP par checkpoints double vs rails, UART idle $18/$19, pack
  conventions registre, vecteurs (a)-(e)+reglog).
- **ADR MNS/S1 appliqués (27/12/2026, via INBOX MNS)** :
  - **ADR-HORLOGE** : fA oracle = **1 750 000 Hz** (acté) — appliqué
    (`AY_DEFAULT_FA`), **24 dumps Z1 régénérés** dans
    `resultats/z2/dumps-z1-regen/` (analyse 423/423, manifeste SHA256,
    rejouabilité 24/24, ay_test 145/145) ;
  - **ADR-NC2** : mode SPA à décodage index 8 bits (`index_mask` 0xFF) —
    dans la conception Z2 ;
  - **ADR-NC3 / NC-1 / NC-4** : aucune action oracle (déjà conformes ;
    NC-4 : init FPGA déterministe à 0 = init oracle).
  - Réponse déposée dans l'INBOX MNS avec **point d'attention fs
    filtre** : cadence filtre oracle proposée = 1 pas TPT par tick AY
    (1,75 MHz, coefficients à fs=fA, ADR-HORLOGE action 3), export
    décimé à fs_export paramétrique (défaut 48 kHz) — en attente de
    confirmation Jérôme.
- Commit amont figé : `1cb85abbbd1b5e00d9e2b7c6c2ab87b3f8c11cf3`
  (branche `main` locale inchangée).

## Prochaine action (Z2)

Registres étendus $10-$19 (spec §2-§4 : CONFIG, CUTOFF, RESONANCE,
VOLUME, réservé $14, STATUS/CLIP sticky, ID=$89, REV=$01, MDATA, MSTATUS ;
défauts de reset, lectures hors carte = 0, écritures ignorées) + chaîne
en double : mix 3 canaux → filtre SVF TPT (LP/BP/HP par CONFIG) → VOLUME
post-filtre, coefficients fc/Q conformes spec calculés en double, flag
CLIP si la chaîne FPGA saturerait. Export PCM filtré à côté du brut
(même convention u16le + sidecar, arbitrage Q4 : point d'export Z2 =
entier, sortie Q2.30 ramenée à la résolution DAC). Brancher `index_mask`
à 8 bits pour les index ≥ 16 (spec §6bis : le latch du core devra être
élargi côté FPGA en S1/S3).

Points d'attention Z2 hérités de Z1 : coefficients SVF TPT repris de
l'AT2150A (spec §6bis, Q2.30 côté FPGA mais **double côté oracle**) ;
LUT paramétriques par fs (fs réelle mesurée en S1) ; capture atomique du
triplet à la frontière d'échantillon (spec §4).

## Décisions actées (rappel)

- Emplacement `/Volumes/Fichiers 2/ZOTSynth` (racine = fork) ; pilotage
  dans ZOTSynth référençant MNS par chemin absolu.
- Branches : `main` figé amont ; un jalon = une branche empilée
  (`z0`→`z1`→…). Push au fil de l'eau sur `fork`
  (fetch SSH `git@github.com:jsavidan/ZOTSynth.git`, pushurl HTTPS —
  clé SSH non enregistrée sur GitHub).
- Horloge AY oracle : **1 750 000 Hz** (ACTÉ ADR-HORLOGE MNS 27/12/2026,
  mesure S1 ce_psg = 112 MHz/64) — constante unique paramétrique
  (`AY_DEFAULT_FA`) ; remplace le défaut Z0 1 773 450 Hz ; dumps Z1
  régénérés (R10) dans `resultats/z2/dumps-z1-regen/`.
- Z1 (27/12/2026) : deux autorités — analogique → module du core ;
  fonctionnel → spec §6 ; égalité bypass = critère de conformité, pas
  source de la norme. Export u16le mixeur + sidecar obligatoire = seule
  convention ; float64 = artifact de calcul interne. Dumps par
  programmes Z80 assemblés à la main.

## Décisions en attente / arbitrages

- **Précision spec §6** (distinction analogique/fonctionnel) annoncée par
  Jérôme : pas encore propagée dans `/Volumes/Fichiers 2/MNS/specs/`
  (MD5 inchangé `50b590c1…`) — re-consigner le MD5 dans
  `resultats/z1/NOTE-Z1.md` §6 quand faite.
- **S1 (côté MNS)** : mesures fs audio, horloge AY effective, latch 8 bits ;
  bypass debug T1-T3 — les dumps Z1 sont les vecteurs de référence ;
  Finding formes 4-7 à y traiter (patch isolé + re-baseline MD5).
- **Z3** : assembleur pour le programme de test Z80 (pasmo / z88dk /
  sjasmplus) — à trancher en ouverture de Z3.
- **Z3** : CoreMIDI plus tard ou jamais (Z3 = fichiers/pipes seulement).
- **SSH GitHub** : enregistrer une clé pour rétablir le push SSH.

## Repères

- Spec : `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` (rév. 0.1).
- NOTE Z1 (constats, arbitrages, grille V1-V8 + résultats) :
  `resultats/z1/NOTE-Z1.md`.
- Journal : `avancement.md`. Preuves : `resultats/z0/`, `resultats/z1/`
  (dont `dumps/` 24 vecteurs + sidecars, `analyse_dumps.txt`,
  `zexall-z1.log`, `env_sim.py`).
- Build : `make all` (8 binaires), `make test` (4 suites), 
  `./z80_test --zexall`, `bash scripts/run_dumps.sh`,
  `python3 scripts/analyze_dumps.py`.
