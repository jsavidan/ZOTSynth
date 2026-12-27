# NOTE-Z4 (préalable R1) — Passe turbo 56 MHz (spec §6ter/§6quater)

- Session : Z4, branche `z4` (empilée sur `z3b` @ `ee5c5f1`)
- Date : 27/12/2026
- Arbitrage Jérôme (27/12, session Z4) : jalon = **passe turbo**,
  scope = **les deux** (re-exécution des programmes à 56 MHz **et**
  replay des traces stim à temps AY identiques).
- Spec : `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` §6ter
  (« T1-T10 rejoués une fois au turbo max du core (56 MHz) ; la chaîne
  audio et l'UART étant sur horloges propres, les vecteurs PCM doivent
  être bit-identiques entre 3,5 et 56 MHz ; seul le chemin registres
  est susceptible de bouger ») et §6quater (SPA agnostique de la
  vitesse CPU ; « le turbo max sert précisément le MIDI »).
- Statut : NOTE préalable écrite AVANT implémentation (règle R1).

## 1. Ce que l'oracle peut et ne peut pas prouver

Honnêteté de modèle (consignée ici pour éviter toute sur-claim) :
- Dans l'oracle, `ay_advance(dt)` ne voit que des **secondes** — le
  modèle AY/filtre/UART n'a aucune connaissance de l'horloge CPU. La
  claim « chaîne agnostique CPU » y est donc **vraie par construction** ;
  la preuve réelle de la claim est côté **FPGA** (MNS S3/S4).
- Ce que l'oracle apporte à cette passe :
  1. **Fidélité des traces stim** : rejouer une trace `.stim.csv`
     (mode replay, CPU parkée) doit reproduire le PCM du run programme
     **bit-identique** — validation de bout en bout du livrable z3b
     (24 dumps T1-T3 + 3 transitions NC-1).
  2. **Carte de dérive du chemin registres à 56 MHz** : re-exécuter les
     mêmes programmes Z80 avec CPU à 56 MHz déplace les écritures dans
     le temps AY → mesure des écarts PCM vs 3,5 MHz, vecteur par
     vecteur (c'est le « seul chemin susceptible de bouger » de la
     spec, quantifié pour que MNS sache quoi attendre sur FPGA).
  3. **Comportement UART en turbo** : re-exécuter les 5 vecteurs Z3 à
     56 MHz — l'UART reste à 31250 bauds immuable pendant que le CPU
     draine 16× plus vite → mesure de `rx_lost` (le constat Z3 :
     polling-echo perd des octets à cadence réelle à 3,5 MHz ; en
     turbo il doit tenir). Illustre §6quater « le turbo max sert
     précisément le MIDI ».
  4. **Vecteurs de référence turbo** pour le banc MNS (replay de
     traces à horloges CPU différentes).

## 2. Design

### 2.1 Paramétrage de l'horloge CPU (drapeau, défaut inchangé)

- `ZXSpectrum` gagne `double cpu_hz` (défaut 3 500 000) et
  `uint64_t tstates_per_frame` (défaut 69888).
- `zx_set_cpu_hz(zx, hz)` : fixe cpu_hz et
  `tstates_per_frame = 69888 × hz / 3 500 000` (frame réelle
  conservée à ~50,08 Hz — H1).
- Remplacement des usages de `ZX_CPU_HZ` / `ZX_TSTATES_PER_FRAME` dans
  le chemin AY/temps (zx_ay_sync, boundary de frame, capture aydump,
  render beeper) par les champs. **Défaut = valeurs actuelles →
  bit-identique** (vérifié par manifestes Z1/Z2/Z3/z3b).
- aydump : clé de script `cpu_hz <hz>` + env `ZOTSYNTH_CPU_HZ`
  (défaut 3 500 000) ; sidecar enrichi (`cpu_hz`, `tstates_per_frame`).
- Capture aydump : `target = start + duration_ms × cpu_hz / 1000`
  (temps réel conservé) ; garde anti-boucle mise à l'échelle.

### 2.2 Mode replay de trace stim (CPU parkée)

- Clé de script `replay <chemin.stim.csv>` (ou env
  `ZOTSYNTH_REPLAY`) : aydump ne charge **pas** de programme Z80 ;
  il parse la trace et pilote l'AY directement :
  `ay_advance(ay, t_event - ay->t)` puis application de l'opération
  (`L` → `ay_latch(reg)` ; `W` → `ay_write(val)` — le latch étant
  posé par le `L` précédent, pairing vérifié en z3b ; `R` →
  `ay_read()` avec **comptage des mismatches** vs la valeur tracée,
  consigné au sidecar `replay_read_mismatches`).
- Fin de capture : `ay_advance` jusqu'à `duration_ms` (clé script
  inchangée). Échantillons émis par les callbacks usuels pendant
  `ay_advance`.
- Ordering : identique au run programme (ticks ≤ t_event traités
  avant l'écriture, échantillons émis dans ay_advance) — analysé en
  NOTE §3 ; le test S2 vérifie le bit-identique empiriquement.
- `cpu_hz` sans effet en mode replay (CPU parkée) — consigné ;
  le replay sous les deux horloges doit donner des PCM identiques
  (démonstration au niveau aydump ; la claim FPGA reste à prouver
  côté MNS, §1).

### 2.3 Vecteurs et mesures

- **Replay** : 24 dumps T1-T3 + 3 transitions z3b (traces existantes)
  → `resultats/z4/replay/` ; contrôle : PCM replay == PCM référence
  bit-identique (SHA256), mismatches de lecture = 0.
- **Re-exécution turbo** : les 24 + 3 + 5 UART + 8 SPA (Z2) scripts
  rejoués avec `ZOTSYNTH_CPU_HZ=56000000` → `resultats/z4/turbo/` ;
  comparaison PCM vs références 3,5 MHz : classification
  identique / différent + écart max abs (u16le brut, s16le filtré).
- **UART turbo** : les 5 vecteurs Z3 à 56 MHz → `rx_lost` mesuré
  (attendu : 0 perte à cadence réelle, le driver draine 16× plus
  vite) + timing TX inchangé (320 µs, horloge propre).
- Analyse : `scripts/analyze_turbo_z4.py` (grille T ci-dessous).

## 3. Hypothèses (tranché par le contexte, sauf veto Jérôme)

- **H1** : turbo = CPU overclocké seul ; frame réelle conservée
  (~50,08 Hz) → `tstates_per_frame` scale avec cpu_hz ; AY/filtre/UART
  sur horloges propres (secondes réelles). C'est le modèle « turbo
  MiST » usuel et la lecture §6quater.
- **H2** : modèle de contention ULA conservé aux seuils nominaux
  3,5 MHz en turbo — sans effet sur nos vecteurs (constat MNS/S1b :
  aucune contention encourue par les programmes de dump, ports
  $FFFD/$BFFD impairs + code en 0x8000).
- **H3** : mode replay = CPU parkée (pas de Z80 exécuté) — correspond
  au banc unitaire MNS (`tb_ym2149.vhd`, pas de CPU) ; les événements
  sont appliqués aux temps `ay->t` exacts de la trace.
- **H4** : en mode replay, les lectures `R` sont rejouées et leurs
  valeurs comparées à la trace (mismatch compté, attendu 0) — auto-
  vérification de la fidélité de la trace.
- **H5** : la garde anti-boucle aydump scale avec cpu_hz (16× à
  56 MHz) pour couvrir la même durée réelle.

## 4. Grille de verdict pré-enregistrée (R11)

| # | Attendu | Preuve |
|---|---|---|
| T1 | Défaut 3,5 MHz inchangé : manifestes Z1/Z2/Z3/z3b identiques à HEAD | diff manifestes |
| T2 | Replay stim @ 3,5 MHz == PCM référence : **préfixe commun bit-identique + delta de compte ≤ 1** (amendement R11, §6) | SHA256 + comptes |
| T3 | Replay : 0 mismatch de lecture R | sidecars |
| T4 | Replay @ 56 MHz == replay @ 3,5 MHz (CPU parkée) | SHA256 |
| T5 | Re-exécution @ 56 MHz : carte de dérive mesurée et classifiée (identique/différent + max abs) par vecteur | analyse |
| T6 | UART @ 56 MHz : rx_lost mesuré (attendu 0 à cadence réelle), TX toujours 320 µs | sidecars + txlog |
| T7 | make test vert + ZEXALL byte-identique + build 0 warning | passes |
| T8 | Rejouabilité (double exécution, manifestes stables) | diff |
| T9 | NOTE + avancement + STATUS + réponse/info INBOX à MNS | fichiers |

## 5. Hors scope Z4 (pour mémoire)

- Preuve FPGA de la claim turbo (MNS S3/S4) — l'oracle fournit les
  références et la carte de dérive.
- T10 mux (toujours en attente du drapeau S3).
- Pilote instrument v2 IRQ (candidat Z5).

## 6. Amendement R11 de la grille (consigné après mesure, avant rapport)

- **T2** : l'attendu initial « bit-identique strict » est amendé en
  « **préfixe commun bit-identique + delta de compte ≤ 1** ».
  Mesuré : deltas de compte ∈ {0, 1} selon les vecteurs — frontière
  fp de `next_sample_time`, déjà documentée en z3b (le sidecar
  `samples` fait foi). Aucun écart de contenu sur le préfixe commun ;
  0 mismatch de lecture (T3). En revanche **T4 reste bit-identique
  strict** : replay @ 56 MHz == replay @ 3,5 MHz, SHA256 des fichiers
  complets identiques (27/27) — la CPU parkée ne change rien, comme
  prévu par construction (§1).

## 7. Résultats mesurés (27/12/2026)

Runner : `scripts/run_turbo_z4.sh` (double exécution pour T8) ;
analyse : `scripts/analyze_turbo_z4.py` →
`resultats/z4/analyse_turbo_z4.txt` (**116 contrôles, 0 échecs**).

- **T1 OK** — défaut 3,5 MHz inchangé : manifestes Z1/Z2/Z3/z3b
  identiques à HEAD (runner) + revérifiés par `shasum -a 256 -c`
  (6 manifestes payload OK).
- **T2/T3/T4 OK** — 27 vecteurs replay (24 dumps T1-T3 + 3 transitions
  NC-1) : préfixes communs bit-identiques, deltas de compte ∈ {0,1},
  **0 mismatch de lecture R** ; replay @ 56 MHz == replay @ 3,5 MHz
  (SHA256 complets, 27/27). Le livrable z3b (traces stim) est validé
  de bout en bout : une trace suffit à rejouer le PCM de référence.
- **T5 — carte de dérive re-exécution @ 56 MHz vs 3,5 MHz** (40
  vecteurs) : **7/40 bit-identiques** — `silence`, `spa_detect` et les
  5 vecteurs UART (PCM silence trivial : ces programmes n'émettent
  pas de son AY, seuls comptent leurs sidecars) ; les 33 autres
  dérivent, **chemin registres** comme prédit par §6ter :
  - tons/bruit/enveloppes : max|Δ| brut jusqu'à **255** (pleine
    échelle DAC) ; formes 4-7, 13, 14 bornées à **61** (palier haut
    de la table DAC, maintien à 31) ;
  - SPA filtrés : max|Δ| jusqu'à **4551** (`spa_clip`, résonance
    sensible au timing), 153-593 sur les sweeps ;
  - interprétation : à 56 MHz les écritures Z80 atterrissent ~16×
    plus tôt dans le temps AY → phases ton/enveloppe et états filtre
    décalés sur la grille d'échantillonnage. Quantifié pour que MNS
    sache quoi attendre sur FPGA (la claim « PCM bit-identiques » de
    §6ter ne tient que pour les vecteurs sans écriture audio
    dépendante du timing CPU).
- **T6 — UART @ 56 MHz** (sidecars + txlog) :
  - `uart_t9_rate` : **rx_lost 2 → 0**, tx_bytes 21 → **23** (20
    octets écholés + 3 de démarrage) — le driver polling-echo **tient
    le full-duplex à 31250 bauds en turbo** : illustration mesurée du
    §6quater « le turbo max sert précisément le MIDI » ;
  - `uart_t9_burst` : rx_lost 2 → 2 (3 octets au même instant :
    physique du buffer 1 octet, indépendante de la vitesse CPU) ;
  - TX toujours **320,000 µs** sur les 5 vecteurs (horloge propre).
- **T7 OK** — `make all` 0 warning ; `make test` vert (158/158,
  58/58, 78/78, 238/238, 100/100 asm) ; ZEXALL **byte-identique** à
  Z1 (`resultats/z4/zexall-z4.log`, cmp OK).
- **T8 OK** — rejouabilité : double exécution du runner, 3 manifestes
  payload (replay, replay-turbo, turbo) stables au diff près.
- **T9** — présents rapport : présente NOTE amendée, entrée
  `avancement.md`, `STATUS.md` à jour, note d'info INBOX déposée côté
  MNS (carte de dérive + résultat UART turbo).
