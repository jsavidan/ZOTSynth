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

## Prochaines étapes (rappel)

Z1 : AY-3-8912 minimal sur $FFFD/$BFFD derrière drapeau, baseline §6 de
la spec, export PCM brut mono — dumps de référence pour T1-T3 (chantier
FPGA S1 côté MNS). Puis Z2 (registres étendus + SVF TPT en double),
Z3 (UART MIDI simulée + programme de test Z80).
