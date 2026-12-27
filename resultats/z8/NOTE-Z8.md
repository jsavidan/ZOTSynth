# NOTE-Z8 (préalable R1) — Pilote instrument v4 : priorité cmd > TX en backlog CMDFIFO

- Session : Z8, branche `z8` (empilée sur `z7` @ `000ec0b`)
- Date : 27/12/2026
- Orientations actées :
  - **Jérôme 27/12 (post-scriptum Z6)** : « priorité cmd > TX en
    backlog CMDFIFO acceptable pour un instrument », laissée à
    ZOTSynth ; ne bloque ni S1b ni S2/S3 côté MNS ;
  - **S1b 27/12 18:45 (réponse au thread INBOX Z7)** : « Z8 (priorité
    cmd>TX) peut s'enchaîner de ton côté puisque la condition "pas de
    contradiction" est remplie » ;
  - **Jérôme 27/12 (cette session, questions posées avant NOTE)** :
    (1) cible T4 étalement drain **≤ 3 ms conservée** (pré-enregistrée,
    non déplacée) ; (2) **passes ISR hors scope Z8** (re-mesure T6 à
    l'identique, attendu rx_lost=22 — le vrai fix est la FIFO 64
    octets rév. B, arbitrage B côté MNS).
- Références : NOTE-Z6 (pilote v3, cause racine du dépassement T4),
  NOTE-Z5 (CMDFIFO validé), spec §3bis + addendum ADR-T9, arbitrage
  Jérôme 27/12 18:45 (option (a) actée, option (b) refusée — sans
  objet ici, rappel : l'oracle ne s'adapte pas au banc).
- Statut : NOTE préalable écrite AVANT implémentation (règle R1).

## 1. Mesures de référence (Z6, dumps commités)

| Mesure | Valeur v3 (Z6) |
|---|---|
| Pire cas charge (comptage statique) | **777 cycles** = 222,0 µs (cible Z6 ≤ 800 ; spec ≤ 1120) |
| Idle garde 4 (comptage statique) | **959 cycles** ≤ 1120 (garde 5 = 1180 → exclue) |
| z6_t9b_sature : étalement drain CMDFIFO (38 cmds) | **3,04 ms** (cible ≤ 3 ms manquée de 0,04 ms) |
| z6_t9b_sature : 1re arrivée (5 ms)→1er mapping | **21,17 ms** ≤ 24 OK |
| z6_t9b_sature : dernière arrivée (17,48 ms)→dernier mapping | **11,73 ms** ≤ 12 OK |
| z6_t9b_sature : fonctionnel | rx_lost=0, tx_bytes=43, push=pop=40, 38 mappings exacts, ovf nuls |
| z6_stress_soutenu | rx_lost=**22**, tx_bytes=81=3+push_cnt(78), ovf nuls |
| Cause racine du dépassement T4 (mesurée Z6) | les écritures TX d'écho continuent **pendant** la fenêtre de drain (jusqu'à 28,15 ms) ; chaque itération « TX servi » est une itération **charge** (1 cmd max) → drain ralenti |

## 2. Objectif et design (G1 : priorité cmd > TX en backlog)

**G1 — Priorité cmd > TX en backlog CMDFIFO** (orientation actée).
Le pilote v4 = v3 + un test de backlog CMDFIFO sur le chemin
« TXBUSY=0 », placé **après** le service RX (RX reste prioritaire,
buffer puce 1 octet, spec §3bis) et **avant** `tx_try_pop` :

```
loop_no_rx:
    ld a,(last_status) ; and 0x02 ; jr nz,loop_no_tx   ; TXBUSY=1 →
                                      ; classification v3 inchangée
                                      ; (le test de backlog n'est pas payé)
    ; --- Z8 : TXBUSY=0, une émission TX pourrait démarrer ---
    ld a,(cmd_head) ; ld d,a ; ld a,(cmd_tail) ; cp d
    jr z,loop_tx_service        ; backlog vide → service TX (v3 inchangé)
    ; backlog non vide → COMMANDES PRIORITAIRES, TX différé :
    ld a,(last_status) ; and 0x01 ; jr nz,loop_cmd_one  ; charge : 1 cmd max
    jr loop_idle                ; idle : garde 4 (TX différé)
loop_tx_service:
    call tx_try_pop ; ld d,a
loop_no_tx:
    ; classification v3 inchangée
```

Sémantique actée : tant que la CMDFIFO a du backlog, la boucle
dédie ses itérations aux commandes (garde inchangée : 1 en charge,
4 en idle) et **ne démarre pas de nouvelle émission TX** ; l'émission
matérielle en cours (TXBUSY=1) continue, et sur ce chemin la
classification v3 s'applique à l'identique (idle → drain 4). Dès le
backlog résorbé, le service TX reprend (v3). Le registre D reste
correct : `ld a,d` (tx_served) n'est atteignable que via
`loop_tx_service`.

**Invariants inchangés** (NOTE-Z5 §3 amendé, validé Jérôme) : la
boucle est la SEULE utilisatrice du bus ; FIFO SPSC à index 8 bits,
writer unique ; zéro fenêtre DI ; `ei` avant `reti` ; RX prioritaire.
Le test de backlog lit deux octets SPSC (head écrit par l'ISR seul,
tail par la boucle seule) — pas de lecture déchirée possible, même
motif que le test vide de `cmd_apply`.

**Coût ajouté** : ~41 cycles sur le seul chemin « TXBUSY=0 sans
backlog » (test : `ld a,(nn)` 13 + `ld r,r` 4 + `ld a,(nn)` 13 +
`cp r` 4 + `jr z` non pris 7). Chemins TXBUSY=1 : inchangés.

**Dérivation budget (vérifiée par comptage statique
`count_loop_cycles_z8.py`, énumération complétée AVANT run des dumps) :
- P1 charge sans backlog (RX + TX + 1 cmd) = 777 + 46 (test backlog,
  jr pris) = **823 mesuré** → cible interne Z8 **≤ 850** tenue (la
  cible Z6 ≤ 800 n'est plus tenable avec le test ajouté, écart assumé
  et consigné — spec ≤ 1120 reste la contrainte normative) ;
- P2 charge avec backlog (RX + test + 1 cmd, TX différé) = **642** ;
- P2b charge TXBUSY=1 (RX + 1 cmd) = **606** ;
- P3 idle TXBUSY=1 + drain 4 = **959** (inchangé v3) ;
- P4 idle avec backlog, TXBUSY=0 + drain 4 (TX différé) = **975** ;
- P5 idle sans backlog via TXFIFO vide + drain 4 (l'ISR a poussé des
  cmds entre le test de backlog et le drain) = **1091 — pire cas
  global v4**, marge spec 29 cycles (8,3 µs).
- Contrôle garde : garde 5 sur P5 = 1292 ≥ 1120 → **garde 4
  justifiée** (inchangée).

**Finding de comptage (honnêteté, consigné avant run)** : le chemin
P5 équivalent existe en v3 (**1045 cycles** = 1091 − 46, test backlog
absent) et n'était **pas compté dans la grille Z6** (qui ne comptait
que charge 777 et idle-TXBUSY=1 959). Sans conséquence spec
(1045 ≤ 1120) mais le « pire cas » v3 réel était 1045, pas 959 —
la grille Z8 énumère tous les chemins (P1-P5).

## 3. Grille de verdict pré-enregistrée (R11)

| # | Critère | Cible | Preuve |
|---|---|---|---|
| T1 | Non-régression | manifestes Z1-Z6 identiques à HEAD ; make test vert (158/58/78/238/113) ; ZEXALL byte-identique ; build 0 warning | runner + logs |
| T2 | Budget (G1) | P1 ≤ 850 (cible interne Z8 dérivée §2, mesuré 823) ; P1-P5 ≤ 1120 spec (mesurés : 823/642/606/959/975/1091, pire cas P5 marge 29 cycles) ; garde 4 justifiée (garde 5 = 1292) | count_loop_cycles_z8.py |
| T3 | Non-régression fonctionnelle | z8_t9b_sature : rx_lost=0, rx_bytes=40, push=pop=40, isr_cnt≥1, ovf rx/cmd nuls, RXFIFO==flux, 38 mappings valeurs exactes, CMDFIFO 38/38, émissions 320,000 µs, départs ≥ 320 µs ; **tx_bytes=43 à 60 ms** (fenêtre étendue, §4) ; à défaut **conservation** tx_bytes+occupation TXFIFO+en-cours = 43 sans perte, documentée | analyse |
| T4 | Latence rafale | étalement drain **≤ 3 ms (cible conservée, actée Jérôme)** (v3 : 3,04) ; 1re arr.→1er mapping ≤ 24 ms (v3 : 21,17) ; dern. arr.→dern. mapping ≤ 12 ms (v3 : 11,73) | reglog |
| T5 | Multi-canaux | z8_t9e_multichan : 6 écritures reglog exactes (3C/40, 40/41, 43/42), tx_bytes=12, rx_lost=0, CMDFIFO 6/6 | analyse |
| T6 | Stress | rx_lost mesuré (attendu **22**, ISR hors scope) ; **conservation** tx_bytes+occupation+en-cours == 3+push_cnt ; ovf rx/cmd nuls ; **tx_ovf mesuré et documenté** (risque H3) ; compteurs cohérents | analyse |
| T7 | Rejouabilité | double run, manifeste stable | diff |
| T8 | Rapports | NOTE résultats, avancement, STATUS | fichiers |

Vecteurs : z8_t9b_sature (même temporel RX que z6 : 40 octets
@320 µs dès 5 ms ; **durée 40→60 ms**, voir §4), z8_t9c_mapping,
z8_t9d_running, z8_t9e_multichan (40 ms, inchangés),
z8_stress_soutenu (60 ms, inchangé). Références t9c/t9d : séquences
reglog inchangées + conservation TX (9 et 8 octets).

## 4. Hypothèses (pré-enregistrées)

- **H1** : l'étalement du drain t9b passe **sous 3 ms** — la cause
  racine Z6 (itérations « TX servi » = charge 1 cmd) est adressée :
  en backlog, les itérations TXBUSY=0 vont aux cmds et les itérations
  TXBUSY=1 draient à garde 4.
- **H2** : l'écho TX est **différé** pendant le backlog (trade-off
  acté « acceptable pour un instrument ») → tx_bytes à 40 ms peut
  être < 43 ; d'où la **fenêtre t9b étendue à 60 ms** (temporel RX
  inchangé ; latences T4 < 30 ms, comparabilité préservée). Critère
  de non-perte : conservation (§T3).
- **H3** : sur le stress, le différé TX peut faire déborder la
  TXFIFO 64 octets (**tx_ovf > 0 possible** — 78 échos produits pour
  64 cases). Si mesuré : finding transmis (borne du différé à
  arbitrer, ex. seuil d'occupation TXFIFO), consigné honnêtement.
- **H4** : rx_lost stress = **22 inchangé** (ISR hors scope, décision
  Jérôme).

## 5. Hors scope Z8 (documenté)

- **Passes ISR** (cause racine rx_lost=22) : hors scope, décision
  Jérôme cette session — re-mesure T6 à l'identique ; vrai fix =
  FIFO 64 octets rév. B (arbitrage B, côté MNS).
- Flag oracle « capture-après-front » : **option (b) REFUSÉE** par
  Jérôme 27/12 18:45 (l'oracle reste aligné sur la spec).
- T10 mux (drapeau S3), INT puce (étude MNS, arbitrage B).
- Toute modification côté MNS (lecture seule stricte).

## 6. Résultats mesurés (27/12/2026)

Runner : `scripts/run_dumps_z8.sh` (double exécution) ; analyse :
`resultats/z8/analyse_dumps_z8.txt` (**38 contrôles, 1 échec
consigné**) ; comptage : `resultats/z8/compte_cycles_boucle_z8.txt` ;
ZEXALL : `resultats/z8/zexall-z8.log`.

- **T1 OK** — non-régression : manifestes Z1-Z6 identiques à HEAD
  (runner) ; `make test` vert (158/158, 58/58, 78/78, 238/238,
  113/113) ; ZEXALL **byte-identique à Z1** (`cmp` OK) ; aucun
  changement du cœur C en Z8 (pilote assembleur + outillage Python
  uniquement).
- **T2 OK** — budget v4 (comptage statique, 6 chemins énumérés) :
  P1 charge sans backlog = **823 cycles = 235,1 µs** (cible interne
  Z8 ≤ 850 **tenue** ; v3 : 777 — l'écart +46 = test de backlog,
  assumé et consigné §2) ; P2 = 642, P2b = 606, P3 = 959 (inchangé),
  P4 = 975, **P5 = 1091 = 311,7 µs — pire cas global, marge spec
  29 cycles** ; tous ≤ 1120 ; garde 4 justifiée (garde 5 sur P5 =
  1292 ≥ 1120). **Finding de comptage consigné avant run** : le
  chemin P5 équivalent v3 (1045 cycles) n'était pas compté dans la
  grille Z6 — sans conséquence spec (1045 ≤ 1120) mais le pire cas
  v3 réel était 1045, pas 959.
- **T3 OK** — z8_t9b_sature (fenêtre 60 ms) : rx_lost=**0**,
  rx_bytes=40, push=pop=40, isr_cnt=3, ovf rx/cmd/**tx** nuls,
  occupation cohérente, CMDFIFO 38/38, page RXFIFO == flux, **38
  mappings aux valeurs exactes**, conservation TX
  (tx_bytes+occ+tx_ovf = 43), **tx_bytes=43 à 60 ms**, txlog 43
  émissions de **320,000 µs**, départs ≥ 320 µs.
- **T4 OK — CIBLE ≤ 3 ms ATTEINTE** (actée Jérôme, conservée) :
  étalement du drain **2,56 ms** (v3 : 3,04 ms — manquée de 0,04 ms
  en Z6 ; v2 : 4,90 ms) ; 1re arrivée→1er mapping **21,23 ms** ≤ 24
  (v3 : 21,17) ; dernière arrivée→dernier mapping **11,31 ms** ≤ 12
  (v3 : 11,73). **H1 confirmée** : la priorité cmd > TX en backlog
  adresse la cause racine mesurée en Z6 (itérations « TX servi » =
  charge 1 cmd pendant le drain). 1er mapping à 26,23 ms, dernier à
  28,79 ms.
- **H2 confirmé (mesuré)** : l'écho TX est différé pendant le
  backlog — dernière émission TX démarre à **31,07 ms** (v3 :
  28,13 ms), soit **+2,94 ms de différé**, cohérent avec la fenêtre
  de drain (26,2-28,8 ms) pendant laquelle aucun nouveau départ TX
  n'est lancé. Trade-off acté « acceptable pour un instrument ».
  L'extension de fenêtre 40→60 ms était pré-enregistrée par
  précaution ; mesurée, le différé tenait dans 40 ms — fenêtre
  conservée à 60 ms (pré-enregistrée, pas déplacée après coup).
- **Références OK** — z8_t9c_mapping : W$11=3C, W$13=40, W$13=00,
  tx_bytes=9, conservation OK ; z8_t9d_running : W$11=3C, W$13=40,
  W$11=3E, W$13=41, tx_bytes=8, conservation OK ; rx_lost=0 partout.
- **T5 OK** — z8_t9e_multichan : 6 écritures reglog aux valeurs
  exactes (3C/40, 40/41, 43/42), CMDFIFO 6/6, isr_cnt≥1, tx_bytes=12,
  conservation OK, rx_lost=0.
- **T6 — 1 échec consigné honnêtement (cible pré-enregistrée non
  déplacée)** : rx_lost = **23** vs **22 attendu** (H4 non confirmée
  de justesse). Vérifications croisées : v3 re-joué depuis le script
  commité Z6 → **22 déterministe** ; v4 → **23 déterministe** (double
  run, manifeste stable). Mécanisme identifié : l'ISR est
  byte-identique, mais les timings de boucle modifiés (+46 cycles sur
  les chemins TXBUSY=0, nouveaux chemins P4/P5) décalent l'occupation
  de la RXFIFO à l'entrée des passes ISR → durées de passes décalées
  → compte de pertes décalé d'1 octet (push_cnt 77 vs 78). **Cause
  racine inchangée** : les passes ISR suspendent la boucle ~ms et le
  buffer puce ne tient qu'1 octet — ISR **hors scope acté Jérôme**,
  vrai fix = FIFO 64 octets rév. B (arbitrage B, côté MNS). Autres
  mesures stress : tx_bytes=80, conservation OK
  (80+0+0 == 3+77+0), ovf rx/cmd nuls, compteurs cohérents, CMDFIFO
  12/12 drainée.
- **H3 non confirmé (bonne nouvelle)** : **tx_ovf=0** — le différé TX
  n'a pas fait déborder la TXFIFO 64 octets sur le stress (78 échos
  produits) ; le différé reste borné par la durée des backlogs.
- **T7 OK** — rejouabilité : double exécution du runner, manifeste
  SHA256 stable (37 payloads), rx_lost=23 déterministe.
- **T8** — présents rapports : présente NOTE §6, `avancement.md`,
  `STATUS.md`.

**Findings transmis (pour arbitrage éventuel)** :
1. rx_lost stress 23 vs 22 : variation de phase des passes ISR induite
   par les timings de boucle — si un déterminisme strict est exigé sur
   ce vecteur, seul le chantier ISR/FIFO rév. B (côté MNS, arbitrage B)
   le lève ; côté pilote v4, aucune action sans arbitrage.
2. Pire cas global v4 = 1091 cycles (marge 29 cycles sur le spec
   1120) : toute évolution future du pilote doit préserver cette
   marge (le chemin P5 — idle via TXFIFO vide + drain 4 — est le
   dimensionnant).
