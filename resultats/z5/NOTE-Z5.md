# NOTE-Z5 (préalable R1) — Pilote instrument v2 : hybride polling serré + ISR frame

- Session : Z5, branche `z5` (empilée sur `z4` @ `559a00b`)
- Date : 27/12/2026
- Arbitrage Jérôme (27/12, session Z5) : **Option B actée — hybride
  polling + ISR frame**, avec 4 précisions de conception :
  1. **Séparation des rôles stricte** : boucle serrée = temps critique
     uniquement (poll $19 → drain RX vers FIFO RAM ring buffer 64
     octets, écho TX depuis FIFO TX dès TXBUSY=0), **aucune logique
     musicale**, bornée en cycles et mesurée ; ISR frame 50 Hz
     (IM 2, vecteur RAM, EI) = parse de la FIFO RAM (framing MIDI
     **running status**), mapping Note On/Off → CUTOFF/VOLUME, toute
     la logique instrument ; **fenêtres DI courtes et explicites**
     autour des accès partagés uniquement.
  2. **Le contrat d'interface est la FIFO RAM** (producteur = boucle,
     consommateur = ISR) : invariants définis **AVANT le code** dans
     la présente note (§3) — artefact le plus fragile du pilote.
  3. **Mesure de conformité** : budget de boucle < 320 µs à 3,5 MHz
     (pire cas en cycles par itération, spec T9b/T9c) + démonstration
     que la FIFO RAM ne perd jamais dans un flux saturé à cadence max.
  4. **Option C (vraie INT puce) NON implémentée en Z5** mais
     transmise à MNS en INBOX comme question de spec (§3bis, à
     arbitrer avec la FIFO rév. B, ensemble) — dépôt effectué
     (`2026-12-27-question-spec-3bis-drain-rx-int.md`).
- Spec : `/Volumes/Fichiers 2/MNS/specs/spa-8913-spec.md` §3bis
  (UART, buffer RX 1 octet, ADR-T9 budget 1 120 cycles entre octets).
- Statut : NOTE préalable écrite AVANT implémentation (règle R1).

## 1. Findings de design qui fondent l'architecture (vérifiés)

- **Pas de sortie INT puce en spec 0.1** : contrat $18/$19 purement
  pollé. La seule interruption périodique du Spectrum est la frame
  ULA 50,08 Hz (20 ms) — ~60× trop lente pour drainer du 320 µs.
  D'où l'hybride arbitré : polling serré pour le drain, ISR frame
  pour le fonctionnel lent.
- **L'oracle implémente déjà l'interruption frame** :
  `spectrum.c:555` appelle `z80_interrupt(&zx->cpu, 0xFF)` à chaque
  frontière de frame ; `z80.c` supporte IM 0/1/2 (`z80.c:1763-1789`,
  IM 2 vectorisé par `(I<<8)|data`, 19 T-states), IFF1/IFF2
  (cleared à l'acceptation, conformes au Z80 réel), ei_delay, HALT,
  RETI (ED 4D, restaurant IFF1←IFF2), LD I,A (ED 47).
- **Conséquence Z80 réelle** : à l'acceptation d'une INT, IFF1 et
  IFF2 sont mis à 0 ; RETI copie IFF2→IFF1. L'ISR doit donc
  exécuter **EI avant RETI** pour réactiver les interruptions
  (pattern standard). Le ei_delay du core (acceptation différée
  d'une instruction après EI) rend le pattern `ei; reti` sûr.
- **Mécanisme de perte Z3 (rappel mesuré)** : driver mono-thread
  séquentiel rx→tx→wr_reg à 100 % d'occupation TX et RX ; toute
  latence > 320 µs = perte silencieuse (buffer puce 1 octet).
  20 octets @320 µs → 18 écholés/2 perdus à 3,5 MHz ; 0 perte à
  56 MHz (Z4).
- **Hazard bus identifié en design (nouveau)** : le latch de
  registre AY est une **ressource partagée** boucle/ISR. Une
  transaction bus = select ($FFFD) + donnée ($BFFD en écriture,
  $FFFD en lecture). Si l'ISR préempte la boucle entre les deux
  accès, le latch change et la donnée part vers le mauvais
  registre. → invariant B1 (§3).

## 2. Architecture

```
  MIDI IN ──▶ UART puce ($18/$19, buffer 1 octet)
                    │ poll serré (boucle, temps critique)
                    ▼
              RXFIFO RAM (64 o, SPSC) ──▶ ISR frame 50 Hz (IM 2)
                    │                      ├─ parse running status
                    │                      ├─ Note On  → CUTOFF/$11, VOLUME/$13
                    │                      └─ Note Off → VOLUME/$13 = 0
                    ▼ (écho transport, poussé par la boucle)
              TXFIFO RAM (64 o) ──▶ boucle : pop dès TXBUSY=0 ──▶ $18 ──▶ MIDI OUT
```

- **Boucle serrée** (rôle transport uniquement, aucune logique
  musicale) : à chaque itération, lit $19 une fois ; si RXRDY →
  lit $18, pousse dans RXFIFO **et** pousse l'écho dans TXFIFO ;
  si TXBUSY=0 et TXFIFO non vide → pop et écrit $18. Non bloquante,
  bornée en cycles (§4).
- **ISR frame** (rôle instrument uniquement) : à chaque frame
  (50,08 Hz), consomme la RXFIFO, parse le flux MIDI (running
  status), applique le mapping, sort. Ne produit **pas** de TX en
  v2 (documenté, invariant F2). Compteur d'entrées ISR en RAM
  (preuve memdump).
- **Init** : DI ; détection ID=$89 ; init filtre (CONFIG=LP,
  CUTOFF=64, RESONANCE=4, VOLUME=64) ; mise en place IM 2
  (I=0xF0, vecteur en 0xF0FF — data bus 0xFF à l'acquittement,
  spectrum.c:555) ; poussée de la trame de démarrage (90 3C 40)
  dans TXFIFO ; **EI** ; boucle.

## 3. Contrat FIFO RAM — invariants (définis AVANT le code)

Carte RAM (programme org 0x8000, pile SP=0xF000 vers le bas) —
**amendement 27/12 16:05** : la carte initiale plaçait rx_data en
0xF100, **en chevauchement avec le vecteur IM 2 (0xF0FF-0xF100)** —
détecté à la revue du premier listing assemblé, AVANT toute
exécution ; corrigé avant implémentation des vecteurs (données FIFO
déplacées en pages dédiées 0xF2xx/0xF3xx, indices regroupés en
0xF14x ; le calcul d'adresse `ld h,page / ld l,index` reste valide,
index < 64 sans retenue) :

| Adresse | Contenu |
|---|---|
| 0xF0FF-0xF100 | vecteur IM 2 (adresse ISR, data bus 0xFF) |
| 0xF140 / 0xF141 | RXFIFO head (écrit boucle) / tail (écrit ISR) |
| 0xF142-43 / 0xF144-45 | RXFIFO push_cnt / pop_cnt (16 bits, preuve) |
| 0xF146 | RXFIFO ovf_cnt (dépassements, doit rester 0) |
| 0xF147 / 0xF148 | TXFIFO head / tail (tous deux écrits par la boucle) |
| 0xF149 | TXFIFO ovf_cnt (écho perdu si plein) |
| 0xF14A-B | isr_cnt (entrées ISR, preuve memdump, 16 bits) |
| 0xF14C / 0xF14D / 0xF14E | parse_status / parse_rem / parse_d1 (état parseur ISR) |
| 0xF200-0xF23F | RXFIFO données (64 octets, page 0xF2) |
| 0xF300-0xF33F | TXFIFO données (64 octets, page 0xF3) |

- **F1 (SPSC, writer unique)** : chaque index de FIFO a **un seul
  writer** (RXFIFO : head→boucle, tail→ISR ; TXFIFO : head et tail
  →boucle). Indices **8 bits** → lectures/écritures atomiques sur
  Z80. Pas de compteur partagé en lecture-modification-écriture.
- **F2 (producteurs)** : RXFIFO produit par la boucle uniquement ;
  TXFIFO produit par la boucle uniquement (écho transport) —
  **l'ISR ne produit pas de TX en v2** (choix de design documenté :
  l'écho est du transport, pas de la logique musicale ; il reste
  immédiat, sans latence frame). Conséquence : TXFIFO n'est partagé
  avec personne → aucune section critique.
- **F3 (vide/plein)** : vide ssi head==tail ; plein ssi
  (head+1) mod 64 == tail (slot sacrificiel, détection sans
  compteur). **Jamais d'écrasement** : si plein à la poussée,
  l'octet est compté dans ovf_cnt et jeté (politique mesurable par
  memdump ; dimensionnement tel que ovf_cnt doit rester 0).
- **F4 (preemption ISR/loop sur RXFIFO — preuve SPSC)** : si l'ISR
  préempte la boucle entre le store de la donnée et head++, l'ISR
  voit l'ancien head et ne lit pas le slot à moitié écrit ; si elle
  préempte après head++, la donnée est déjà écrite. Lectures
  (ISR, slot tail) et écritures (boucle, slot head) portent sur des
  adresses distinctes tant que la FIFO n'est ni vide ni pleine au
  sens F3. Correct sans verrou.
- **B1 (bus partagé — section critique)** : dans la **boucle**,
  toute transaction bus (select $FFFD + donnée) est encadrée
  **di…ei** (fenêtre courte explicite, prescrite par l'arbitrage) :
  sans cela l'ISR peut préempter entre select et donnée et corrompre
  le latch (§1). Dans l'**ISR**, IFF1=0 à l'entrée (acceptation
  INT) → transactions atomiques par construction ; **ei obligatoire
  avant reti**. Coût : chaque fenêtre di/ei ajoute ~8 cycles et
  retarde l'acceptation INT d'au plus la longueur de la transaction
  (~40 cycles) — inclus dans le budget §4.
- **B2 (fenêtres DI)** : les seules fenêtres di…ei du programme
  sont (a) les transactions bus de la boucle (B1), (b) aucune dans
  l'ISR (IFF1 déjà à 0) hormis le ei final avant reti. Aucune
  fenêtre DI autour des FIFO elles-mêmes : F1/F4 les rendent
  inutiles — consigné ici pour éviter tout DI superflu dans la
  boucle temps critique.

## 4. Budget de cycles (spec T9b — pré-enregistré)

Budget disponible entre deux octets RX à 3,5 MHz : **1 120 cycles**
(320 µs, ADR-T9). Envelope de design de l'itération pire cas de la
boucle (une itération qui sert À LA FOIS un RX et un TX) :

| Bloc | Cycles (timings z80.c) |
|---|---|
| di + select $19 + in $19 + ei (poll status, bc=0xFFFD dédié) | 4+7+12+12+4 = 39 |
| branchements/tests status | ~15 |
| si RXRDY : di + select $18 + in $18 + ei (lire octet) | 4+7+12+12+4 = 39 |
| store RXFIFO (ld (hl),a + inc l + head++ via RAM) | ~35 |
| push écho TXFIFO (store + head++) | ~35 |
| si TXBUSY=0 : pop TXFIFO (tail++, ld a,(hl)) | ~30 |
| di + select $18 + out $BFFD + ei (écrire octet TX) | 4+7+12+12+4 = 39 |
| **Total pire cas** | **≈ 230-280 cycles** |

Critère pré-enregistré : **pire cas compté statiquement sur le
listing final ≤ 1 120 cycles** (objectif de design ≤ 560, marge 2×).
Le comptage exact sera fait instruction par instruction sur le
listing assemblé et consigné en section résultats. Corroboration
dynamique : le vecteur flux saturé (T3) sans aucune perte prouve
que le drain tient dans les 320 µs (buffer puce 1 octet = détecteur
de dépassement).

Budget ISR (informatif) : à saturation pleine (62,5 octets/frame),
parse ~100-200 cycles/octet → ≤ ~13k cycles ≈ 3,7 ms < 20 ms de
frame. La FIFO 64 octets absorbe en outre tout le flux d'un test
court entre deux frames.

## 5. Parseur MIDI de l'ISR (sous-ensemble documenté)

- Status 0x90 (Note On ch1) : 2 data bytes → note→CUTOFF ($11),
  vélocité→VOLUME ($13).
- Status 0x80 (Note Off ch1) : 2 data bytes → VOLUME ($13) = 0.
- Running status : un data byte (< 0x80) sans status préalable
  utilise le dernier status mémorisé.
- Autres status (0xB0 CC, 0xC0/0xD0 1 data, autres canaux) : parsés
  (consommation des data bytes selon la longueur de message),
  **ignorés** pour le mapping. Resync sur tout octet ≥ 0x80.
- Messages incomplets en fin de frame : l'état du parseur persiste
  en RAM entre les frames (l'ISR reprend où elle en était).

## 6. Outillage prévu (derrière drapeaux, défaut inchangé)

- **Assembleur** `scripts/z80asm.py` : ajouter `im 0/1/2`
  (ED 46/56/5E), `ld i,a` (ED 47), `reti` (ED 4D), `ld (nn),hl`
  (0x22), `ld hl,(nn)` (0x2A) — tous supportés par le core z80.c —
  + tests dans `scripts/test_z80asm.py` (intégré à `make test`).
- **aydump** : clé script `memdump <addr> <len> <fichier>` — dump
  RAM binaire en fin de capture (preuve FIFO : ovf_cnt, push/pop_
  cnt, isr_cnt, indices). Sans la clé : comportement inchangé.
- Aucune modification de ay.c/spectrum.c/z80.c prévue.

## 7. Vecteurs et grille de verdict pré-enregistrée (R11)

Vecteurs (scripts `scripts/dumps-z5/`, résultats
`resultats/z5/dumps/`) :

| # | Vecteur | Attendu | Preuve |
|---|---|---|---|
| T1 | Non-régression | manifestes Z1/Z2/Z3/z3b/Z4 identiques à HEAD ; make test vert ; ZEXALL byte-identique ; build 0 warning | diff, logs |
| T2 | Budget boucle (T9b) | pire cas ≤ 1 120 cycles (comptage statique du listing final, documenté) ; objectif ≤ 560 | NOTE résultats |
| T3 | Flux saturé (T9c) : 40 octets RX @320 µs, 40 ms | rx_lost=0 (puce), 40/40 écholés (txlog) + 3 démarrage, ovf_cnt=0, push_cnt=pop_cnt+occupation, compteurs cohérents | sidecar + txlog + memdump |
| T4 | Mapping ISR : Note On/Off @1 ms | reglog : CUTOFF=note, VOLUME=vélocité puis VOLUME=0 (Note Off) ; latence mapping ≤ 20 ms + parse (mesurée : sample reglog/48 kHz vs arrivée RX) ; écho complet | reglog + txlog |
| T5 | Running status : `90 3C 40 3E 41` | deux Note On mappés (CUTOFF 0x3C puis 0x3E, VOLUME 0x40 puis 0x41) sans status répété | reglog |
| T6 | ISR effective | isr_cnt ≥ 1 (memdump) — preuve dynamique que l'ISR frame s'exécute pendant la capture | memdump |
| T7 | Rejouabilité | double exécution du runner, manifestes payload stables | diff |
| T8 | Rapports | NOTE résultats, avancement.md, STATUS.md, suivi INBOX (2 échanges max) | fichiers |

Hors scope Z5 : INT puce (option C — question INBOX déposée, en
attente d'arbitrage Jérôme côté MNS) ; FIFO rév. B puce ; CoreMIDI ;
remplacement des vecteurs Z3 (conservés comme evidence historique —
le nouveau pilote est un **nouveau** programme, pas un remplacement).

## 8. Hypothèses (tranché par le contexte, sauf veto Jérôme)

- **H1** : l'interruption frame est délivrée pendant la capture
  aydump (zx_tick → frontière de frame → z80_interrupt) — à
  confirmer dynamiquement par T6.
- **H2** : data bus = 0xFF à l'acquittement INT (spectrum.c:555)
  → vecteur IM 2 lu en (I<<8)|0xFF = 0xF0FF pour I=0xF0.
- **H3** : ei_delay du core = acceptation INT différée jusqu'après
  l'instruction suivant EI → pattern `ei; reti` sûr.
- **H4** : pas de contention ULA sur les ports impairs $FFFD/$BFFD
  ni sur le code en RAM haute (constat z3b) — y compris dans l'ISR.
- **H5** : les timings de cycles de référence sont ceux de z80.c
  (source de vérité de l'oracle).

## 3 bis. Amendement de design (27/12, après mesures — consigné avant rapport)

L'implémentation initiale (ISR écrivant directement CUTOFF/VOLUME via
wr_reg, boucle avec fenêtres di…ei autour des transactions bus —
invariant B1 initial) a été **mesurée en échec sur deux exigences
incompatibles**, puis corrigée par le mécanisme CMDFIFO. Preuves :

- **Finding 1 — fenêtres DI ⇒ interruptions frame perdues.** Avec les
  fenêtres di…ei dans la boucle (~20-40 % du temps en saturation),
  `z5_t9b_sature` mesuré : **isr_cnt=0** (aucune des 2 frontières de
  frame acceptée en 40 ms), pop_cnt=0, aucun mapping. Mécanisme : le
  core appelle `z80_interrupt` une fois par frontière de frame et
  **abandonne** l'interruption si `iff1=0` ou `ei_delay` (z80.c:1750) ;
  sur hardware réel une impulsion INT brève pendant un DI serait
  également perdue pour la frame.
- **Finding 2 — sans DI ⇒ hazard de latch mesuré.** Variante
  expérimentale sans di/ei (diagnostic, non commitée) : isr_cnt=2 mais
  **tx_bytes=42 au lieu de 43** — l'ISR préemptant la boucle entre
  select et donnée corrompt une transaction bus (latch AY partagé).
- **Résolution — CMDFIFO (pattern SPSC réutilisé).** L'ISR ne touche
  **plus au bus du tout** : elle décide les mappings et pousse des
  commandes (reg,val) dans une CMDFIFO RAM (64 entrées, productrice =
  ISR, consommatrice = boucle). La boucle, **seule utilisatrice du
  bus**, applique une commande par itération via wr_reg. Conséquences :
  zéro fenêtre DI dans toute la boucle → `iff1=1` permanent après
  l'EI d'init → toutes les interruptions frame acceptées ; hazard de
  latch éliminé par construction (mono-thread bus). Après correction,
  mesuré sur tous les vecteurs : **isr_cnt=2 (ou 3) ET tx_bytes exact**
  simultanément (ex. z5_t9b_sature : isr_cnt=2, tx_bytes=43, 38
  commandes poussées et consommées, cmd_ovf=0).
- **Écart avec la prescription d'arbitrage — VALIDÉ par Jérôme le
  27/12/2026** : l'arbitrage initial prévoyait « fenêtres DI courtes
  et explicites autour des accès partagés ». La mesure a montré que
  « courtes » ne suffit pas (une fenêtre DI perd déjà des INT frame
  en saturation : iff1=0, le core abandonne) et que l'absence de DI
  casse l'atomicité du couple select/donnée du protocole AY
  (42≠43 mesuré) — **le protocole d'écriture registre AY n'est PAS
  atomique, et l'atomicité ne peut pas venir du masquage
  d'interruption sans sacrifier l'INT frame**. La CMDFIFO résout le
  problème à la racine : un seul propriétaire du bus (la boucle),
  l'ISR ne fait que décider et empiler (reg,val) ; zéro fenêtre DI,
  séparation des rôles préservée, latence d'écriture +1 itération
  négligeable à l'échelle de la frame (20 ms). **Preuves actées :
  isr_cnt=2 et tx_bytes=43 simultanés sur tous les vecteurs**
  (z5_t9b_sature : isr_cnt=2, tx_bytes=43, 38 cmds poussées et
  consommées ; z5_t9c_mapping : isr_cnt=2, tx_bytes=9 ; turbo :
  identiques). Validation Jérôme : « la CMDFIFO RAM est la bonne
  résolution, strictement plus forte que la prescription initiale ».
  Le delta canon suivra au prochain sync.
- **Carte RAM amendée** (voir §3) : ajout CMDFIFO en 0xF400-0xF47F,
  indices 0xF480-0xF482 ; mp_vel en 0xF14F.

## 8. Résultats mesurés (27/12/2026)

Runner : `scripts/run_dumps_z5.sh` ; analyse :
`resultats/z5/analyse_dumps_z5.txt` (**36 contrôles, 0 échecs**) ;
comptage : `resultats/z5/compte_cycles_boucle.txt`.

- **T1 OK** — non-régression : manifestes Z1/Z2/Z3/z3b/Z4 identiques
  à HEAD (runner) ; `make all` 0 warning ; `make test` vert
  (158/158, 58/58, 78/78, 238/238, **113/113** assembleur étendu) ;
  ZEXALL **byte-identique** à Z1 (`resultats/z5/zexall-z5.log`).
- **T2 — budget boucle (spec T9b/ADR-T9)** : pire cas **981 cycles =
  280,3 µs ≤ 1 120 cycles** (critère spec **OK**, marge 139 cycles,
  12,4 %). Objectif de design NOTE (≤ 560) **non atteint** — documenté :
  le chemin pire cas sert RX + TX + 1 mapping dans la même itération
  (cmd_apply + wr_reg ≈ 233 cycles) ; pistes d'amélioration si la
  marge de 12 % est jugée faible (appliquer les cmds toutes les N
  itérations, sortir push_cnt++ du chemin critique).
- **T3 — z5_t9b_sature (T9b, 40 octets @320 µs)** : rx_lost=**0**,
  tx_bytes=**43** (3 démarrage + 40 échos), push_cnt=pop_cnt=40,
  isr_cnt=**2**, rx_ovf=tx_ovf=cmd_ovf=**0**, occupation cohérente
  (push−pop == (head−tail) mod 64), CMDFIFO 38/38 (19 notes × 2
  commandes poussées ET consommées), **page RXFIFO == flux RX dans
  l'ordre** (memdump 0xF200), **38 mappings reglog aux valeurs
  exactes attendues** (notes 3C,3E,…,72 / vélocités 40,41,…,52),
  txlog : 43 émissions de **320,000 µs** exactes, départs espacés
  ≥ 320 µs.
- **T9e — z5_t9b_sature_turbo (56 MHz)** : résultats **fonctionnels
  identiques** au 3,5 MHz (rx_lost=0, tx_bytes=43, push/pop=40/40,
  isr_cnt=2, même séquence de mappings) ; PCM identique (vecteur
  silence). Conforme à l'arbitrage C : la claim bit-identique porte
  sur le replay de traces ; ici même la ré-exécution donne l'identité
  fonctionnelle UART (horloge propre).
- **T4 — z5_t9c_mapping** : séquence reglog **W $11=3C, W $13=40,
  W $13=00** (Note On puis Note Off) ; latences mesurées **13,79 ms**
  (Note On) et **11,06 ms** (Note Off) ≤ 20 ms + marge parse/drain ;
  tx_bytes=9, rx_lost=0.
- **T5 — z5_t9d_running** : running status mappé sans status répété —
  reglog **W $11=3C, W $13=40, W $11=3E, W $13=41** ; tx_bytes=8.
- **T6 — ISR effective** : isr_cnt ≥ 1 sur les 5 vecteurs
  (2, 2, 2, 2, 3) — preuve memdump que l'ISR frame s'exécute pendant
  la capture.
- **STRESS — z5_stress_soutenu (mesure documentée, 100 octets @320 µs
  sur 60 ms)** : **rx_lost=22** quantifié — pendant les passes ISR
  (consommation de toute la RXFIFO à chaque frame, ~500-600
  cycles/octet parsé → passe de plusieurs ms > 320 µs), la boucle de
  drain est préemptée et le **buffer puce 1 octet** est dépassé ;
  tx_bytes=81 == 3 + push_cnt(78) ; **ovf RAM tous nuls** (les FIFO
  RAM ne perdent jamais — c'est le buffer puce qui perd). Motive
  concrètement la **FIFO 64 octets de la rév. B** (arbitrage B) :
  elle absorberait ces passes ISR. Latence de mapping en rafale
  saturée (T3) : jusqu'à ~21-24 ms pour les premiers octets (attente
  frame ≤ 20 ms + passe ISR + drain CMDFIFO à 1 commande/itération) —
  documenté ; le critère ≤ 20 ms + marge est défini et tenu sur le
  vecteur mapping T4 (13,79 ms max).
- **T7 — rejouabilité** : double exécution du runner, manifeste
  **38 payloads stable** au diff près.
- **T8 — présents rapport** : présente NOTE (amendements §3/§3 bis +
  résultats §8), entrée `avancement.md`, `STATUS.md` à jour, fil
  INBOX clos (2 échanges : question §3bis + réponses actées A/B ;
  info Z4 + accusé/arbitrage C).

**Limites documentées (honnêteté de modèle)** : (1) la marge budget
de 12,4 % est étroite — une contention ULA réelle (code/pile en
mémoire contendue) la réduirait ; ici code en 0x8000 et pile en
0xF000, hors mémoire contendue 48K (constat z3b, addendum ADR-T9
recommande exactement ce placement) ; (2) en saturation soutenue au-
delà d'une frame, des octets sont perdus pendant les passes ISR
(mesuré : 22/100) — limite architecturale du hybride à buffer puce
1 octet, motivation de la rév. B ; (3) le parseur MIDI est un
sous-ensemble documenté (canaux 1 seuls mappés, system commun
simplifié).
