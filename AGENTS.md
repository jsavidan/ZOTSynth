# AGENTS.md — Constitution du projet ZOTSynth

Projet : **ZOTSynth** — fork de [antirez/ZOT](https://github.com/antirez/ZOT)
(émulateur Z80 / ZX Spectrum 48K / CP/M 2.2 en C, libc seule, SDL optionnel)
jouant pour le projet **MNS/SPA-8913** le rôle que STonSynth a joué pour
MSS/AT2150A : émulateur texte-first, facilement compilable, servant
d'**oracle logiciel** pour la baseline AY et les vecteurs PCM de référence
avant le RTL FPGA.

Co-développé : Jérôme (arbitrages) + sessions IA (Vibe/Mistral).

## Lien de possession MNS (explicite, acté le 27/12/2026)

- **Source de vérité fonctionnelle** : `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md`
  (rév. 0.1, 26/12/2026) — à lire AVANT toute session de travail Z1-Z3.
- **Constitution MNS** : `/Volumes/Fichiers 2/MNS/AGENTS.md` (discipline
  R1-R11, frontière MSS/MNS). ZOTSynth s'y conforme par transposition
  (rapport mesuré/vérifié, preuves consignées).
- **Frontière** : ZOTSynth ne modifie **jamais** MNS ni MSS. Lecture seule
  sur `/Volumes/Fichiers 2/MNS` et `/Volumes/Fichiers 2/MSS`. Tous les
  fichiers produits par ZOTSynth vivent dans `/Volumes/Fichiers 2/ZOTSynth`.
- **Exception actée (27/12/2026)** : le canal **INBOX MNS**
  (`/Volumes/Fichiers 2/MNS/specs/INBOX/`, voir le README du dossier) est
  le seul chemin d'écriture sanctionné vers MNS — y déposer uniquement les
  réponses aux questions adressées à l'agent ZOTSynth (section « Réponse »
  du fichier daté concerné), jamais d'autre modification MNS.
- Les références à MNS se font **par chemin absolu uniquement**.
- **Horloge AY oracle** : fA = **1 750 000 Hz** (ACTÉ ADR-HORLOGE MNS
  27/12/2026, mesure S1 ce_psg = 112 MHz/64) — constante unique
  paramétrique (`AY_DEFAULT_FA`), jamais codée en dur dans les formules.
  Toute retouche = régénération des vecteurs (R10).

## Principes non négociables (brief Jérôme, 27/12/2026)

1. **Garder les qualités de ZOT** : C standard, aucune dépendance au-delà
   de la libc pour le cœur, build trivial (`make`), mode texte/headless
   toujours fonctionnel, **ZEXALL toujours au vert**.
2. **Tout ce qui est puce SPA-8913 est simulé en virgule flottante double** :
   ZOTSynth est l'oracle de référence, PAS une implémentation Q2.30. La
   précision Q2.30 du FPGA sera comparée à ces sorties flottantes.
3. **Tout comportement ajouté est derrière un drapeau/option** : sans
   activation, ZOT doit se comporter **bit-identique** à l'original
   (vérifiable par `git diff main` + passe ZEXALL).
4. **Aucune modification de ZOT en amont** (pas de PR) : tout est dans le
   fork. Le remote `origin` (antirez/ZOT) est en lecture seule de fait :
   ne jamais y pousser. Le remote du fork est `fork` =
   `git@github.com:jsavidan/ZOTSynth.git` (acté par Jérôme le 27/12/2026) ;
   n'y pousser qu'avec son go explicite.
5. **Si une décision n'est pas tranchée dans les briefs/specs, la poser à
   Jérôme plutôt que d'inventer.**

## Structure du dépôt

- Racine = **le fork lui-même** (clone de antirez/ZOT) :
  `/Volumes/Fichiers 2/ZOTSynth`.
- Branche `main` = **commit amont figé**
  `1cb85abbbd1b5e00d9e2b7c6c2ab87b3f8c11cf3` (27/12/2026) — ne jamais y
  committer de travail de jalon.
- **Un jalon = une branche = une session de validation** : branches
  `z0`, `z1`, `z2`, `z3` empilées (z1 part de z0, z2 de z1, etc.).
- Fichiers de pilotage à la racine (commités sur la branche du jalon
  courant) : `AGENTS.md` (ce fichier), `STATUS.md` (ancre de contexte),
  `avancement.md` (journal narratif mesuré/vérifié, style MNS).
- `resultats/` : archive de preuves append-only (logs, dumps PCM,
  SHA256/MD5 consignés) — créé au besoin à partir de Z1.

## Jalons

| Jalon | Branche | Objet |
|---|---|---|
| Z0 | `z0` | Fork, build macOS M1, passe ZEXALL, commit amont figé consigné |
| Z1 | `z1` | AY-3-8912 minimal sur ports $FFFD/$BFFD (même en 48K), baseline §6 de la spec, export PCM brut mono 3 canaux mixés |
| Z2 | `z2` | Registres étendus $10-$19 (spec §2-§4), chaîne double : mix → SVF TPT → VOLUME, CLIP sticky, export PCM filtré |
| Z3 | `z3` | UART MIDI simulée $18/$19 (RX fichier/pipe, TX fichier/pipe) + programme de test Z80 (assembleur à choisir avec Jérôme) |

Livrable critique de Z1 : dumps PCM de référence (enveloppes, bruit,
balayages de tons) horodatés et rejouables, destinés aux tests T1-T3 du
chantier FPGA S1 (spec §6ter).

## Règles de session

- **Prise de contexte obligatoire** : lire `STATUS.md`, puis
  `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` pour tout jalon
  touchant la puce.
- **Rapport dans `avancement.md`** : style MNS, mesuré/vérifié, chaque
  affirmation avec sa preuve (commande + sortie, SHA256/MD5 des artefacts).
- **R10 (hygiène, transposé)** : runs de fond via `tools.process.start`
  (jamais nohup) ; golden vectors = SHA256/MD5 consignés ; toute retouche
  arithmétique = régénération des vecteurs.
- **Clôture de session** : `STATUS.md` à jour, commits au fil de l'eau,
  `git status` propre.
- ZEXALL (`./z80_test --zexall`) doit rester au vert après toute
  modification du cœur ; le mentionner dans le rapport de session.
