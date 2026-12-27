# STATUS.md — ZOTSynth (ancre de contexte)

Dernière mise à jour : 27/12/2026 (ouverture Z1).

## État vrai

- **Z0 FAIT** (branche `z0`, poussée) : fork cloné, build M1 OK, tests
  unitaires OK, ZEXALL 67/67. Commit amont figé `1cb85ab`.
- **Z1 EN COURS** (branche `z1`, créée depuis `z0`) : AY-3-8912 minimal.
  NOTE préalable écrite AVANT implémentation : `resultats/z1/NOTE-Z1.md`
  (hypothèses H1-H6, grille de verdict V1-V8, discriminants).
  **Finding en arbitrage** : formes d'enveloppe 4-7 du VHDL du core
  (maintien à 0 après wrap au lieu du niveau final 31 prévu par spec §6) —
  preuve : `resultats/z1/env_sim.py` + `env_sim_sortie.txt`.
  **En attente des arbitrages Jérôme Q1-Q5** (voir NOTE §5) avant
  implémentation.
- **Aucune modification du code ZOT à ce jour.**
- **Remotes** : `origin` = antirez/ZOT (amont, lecture seule de fait) ;
  `fork` = `git@github.com:jsavidan/ZOTSynth.git` en fetch, **pushurl =
  `https://github.com/jsavidan/ZOTSynth.git`** (la clé SSH de la machine
  n'est pas enregistrée sur GitHub : `ssh -T git@github.com` →
  `Permission denied (publickey)` ; le push initial a été fait en HTTPS
  avec les identifiants `jsavidan` du trousseau macOS). **Poussé le
  27/12/2026 avec go Jérôme : branches `main` + `z0`.** Pour revenir au
  tout-SSH : enregistrer une clé sur GitHub puis
  `git config --unset remote.fork.pushurl`.

## Prochaine action (Z1)

AY-3-8912 minimal sur les ports $FFFD (select) / $BFFD (data), y compris
en 48K, derrière drapeau. Baseline normative spec §6 (fT, fN, fE, 16 formes
d'enveloppe, CONT=0). Export PCM brut mono 3 canaux mixés, échantillon par
échantillon. Livrable : dumps PCM de référence horodatés/rejouables pour
les tests T1-T3 du chantier FPGA S1.

Constats Z0 utiles pour Z1 (vérifiés sur le source) :
- ZOT est **48K-only, sans aucun AY** : `zx_io_read`/`zx_io_write`
  (spectrum.c:217/253) sont les points d'injection ; $FFFD/$BFFD
  tombent aujourd'hui dans « port non attaché → 0xFF » (lecture) /
  ignoré (écriture).
- Cœur Z80 à pointeurs de fonction (`z80.h:111-112` : `io_read`/`io_write`).
- Pas de paging 128K : non nécessaire pour l'oracle (48K+AY d'abord).

## Décisions actées (27/12/2026, session Z0)

- Emplacement : `/Volumes/Fichiers 2/ZOTSynth`, clone **à la racine**
  (le dossier est le fork).
- Fichiers de pilotage **dans ZOTSynth**, référençant MNS par chemin
  absolu (`/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` = source de
  vérité fonctionnelle).
- Convention de branches : `main` figé sur l'amont ; un jalon = une
  branche (`z0`…`z3`) empilées.
- Remote du fork : `git@github.com:jsavidan/ZOTSynth.git` (remote `fork`).
- **Horloge AY de l'oracle (Z1)** : défaut documenté **1,77345 MHz**
  (classique 128K) en constante unique paramétrique, jamais codée en dur
  dans les formules (spec §6bis). Arbitrage Jérôme 27/12/2026 : « on y va
  comme ça pour le moment, on réarbitrera après MNS/S1 si besoin » (la
  valeur effective du core MiST sera relevée en S1 côté MNS).

## Décisions en attente / arbitrages

- **Réarbitrage horloge AY après MNS/S1** : si la mesure S1 du core MiST
  diffère de 1,77345 MHz, mettre à jour la constante unique de l'oracle
  et régénérer les vecteurs PCM de référence (R10 transposé).
- **SSH GitHub** : enregistrer une clé de la machine sur le compte
  jsavidan pour rétablir le push SSH (actuellement pushurl HTTPS, voir
  « Remotes »).
- **Z3** : assembleur pour le programme de test Z80 (pasmo / z88dk /
  sjasmplus) — à trancher avec Jérôme en ouverture de Z3.
- **Z3** : CoreMIDI plus tard ou jamais (Z3 = fichiers/pipes seulement,
  acté dans le brief).

## Repères

- Spec : `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` (rév. 0.1).
- Constitution MNS : `/Volumes/Fichiers 2/MNS/AGENTS.md`.
- Journal : `avancement.md` (ce dépôt).
- Build : `make all` (SDL2 via MacPorts `/opt/local/bin/sdl2-config`),
  `make test`, `./z80_test --zexall`.
