# NOTE-Z6 (préalable R1) — Durcissement du pilote instrument v2

- Session : Z6, branche `z6` (empilée sur `z5` @ `d228a31`)
- Date : 27/12/2026
- Arbitrage Jérôme (27/12) : « enchaine Z6 par le recommandé ».
  Interprétation retenue (signalée, veto possible) : **candidat
  durcissement du pilote v2** — T10 mux étant bloqué sur le drapeau
  S3 (arbitrage 27/12), le support diagnostic S1b étant réactif
  (rien à construire tant que S1b n'a pas de discrepancy), et le
  re-consignement MD5 étant plié dans la session (G4).
- Références : NOTE-Z5 (pilote v2, CMDFIFO validé par Jérôme),
  spec §3bis amendée + addendum ADR-T9 (T9a-T9e), arbitrages A/B/C.
- Statut : NOTE préalable écrite AVANT implémentation (règle R1).

## 1. Mesures de référence de l'existant (Z5, rejouées sur les dumps
##    commités — pas une implémentation)

| Mesure | Valeur Z5 |
|---|---|
| Pire cas itération boucle (comptage statique) | **981 cycles** = 280,3 µs (marge 12,4 % sur 1 120) |
| z5_t9b_sature : premier mapping après 1re arrivée RX (5 ms) | **21,25 ms** (> une frame de 20 ms) |
| z5_t9b_sature : dernier mapping après dernière arrivée (17,48 ms) | **13,67 ms** |
| z5_t9b_sature : étalement du drain CMDFIFO (38 cmds) | **4,90 ms** (~129 µs/cmd) |
| z5_t9c_mapping : latences Note On / Note Off | 13,79 / 11,06 ms |
| z5_stress_soutenu : pertes en saturation soutenue | **rx_lost=22/100** (passes ISR > 320 µs) |
| Parseur MIDI | canal 1 seul mappé (0x90/0x80) |

## 2. Objectifs et leviers (G1-G4)

- **G1 — Marge budget** : pire cas 981 → **cible ≤ 800 cycles**
  (marge ≥ 28,6 % sur le budget spec 1 120). Leviers identifiés :
  (a) fusion des deux `poll_status` par itération en un seul poll
  (le status est sauvé ; la décision TX utilise le status du poll —
  TXBUSY ne change que par nos écrits ou la fin de TX matériel,
  utiliser un status vieux d'une demi-itération retarde au plus une
  écriture TX d'une itération, sans perte de débit car l'itération
  reste < 320 µs) ; (b) suppression des re-lectures RAM redondantes
  dans rx_push/tx_push/tx_try_pop/cmd_apply (indices gardés en
  registres dans la routine) ; (c) sortie de push_cnt++ du chemin
  critique si nécessaire (compteur de preuve maintenu autrement —
  à trancher si (a)+(b) ne suffisent pas).
- **G2 — Latence mapping en rafale** : drain CMDFIFO **conditionnel** :
  en charge (RXRDY ou TX à servir) → 1 commande max par itération
  (pire cas budget inchangé) ; **en idle** (rien à transporter) →
  vidage de la CMDFIFO dans la limite d'une garde de cycles
  (ex. tant que non vide ET budget d'itération idle non dépassé).
  Cibles mesurées sur z6_t9b_sature (même vecteur temporel que
  z5_t9b_sature) : étalement du drain 4,90 ms → **≤ 3 ms** (garde 4 =
  max sous le budget spec 1120, dérivation §3) ; délai 1re
  arrivée→1er mapping 21,25 ms → **≤ 20 ms + passe ISR** (la passe
  ISR elle-même, 3-7 ms en rafale, reste un terme documenté non
  adressé en Z6 — voir §5) ; délai dernière arrivée→dernier mapping
  13,67 ms → **≤ 12 ms**.
- **G3 — Parseur multi-canaux** : mapper Note On/Off de **tous les
  canaux** (status 0x9n/0x8n) au lieu du canal 1 seul. Choix logiciel
  documenté : le filtre étant partagé, la dernière note mappée gagne
  (CUTOFF/VOLUME) — cohérent avec l'« esprit instrument » §3bis.
  Pas de changement de spec (logiciel uniquement). Vecteur dédié
  multi-canaux (0x90/0x91/0x92…).
- **G4 — Housekeeping** : re-consigner le MD5 spec amendé
  (`0517ba23…`) dans `resultats/z1/NOTE-Z1.md` §6 (action reportée
  de Z5).

## 3. Grille de verdict pré-enregistrée (R11)

| # | Critère | Cible | Preuve |
|---|---|---|---|
| T1 | Non-régression | manifestes Z1-Z5 identiques à HEAD ; make test vert ; ZEXALL byte-identique ; build 0 warning | runner + logs |
| T2 | Budget pire cas (G1) | charge ≤ 800 cycles (comptage v3 : **777**) et toute itération ≤ 1120 spec (idle garde 4 : **959** ; garde 5 = 1180 → exclue, d'où la garde 4) | count_loop_cycles_z6.py |
| T3 | Non-régression fonctionnelle pilote | z6_t9b_sature rejoué : rx_lost=0, tx_bytes=43, 38 mappings aux valeurs exactes, TX 320 µs, ovf nuls | analyse |
| T4 | Latence rafale (G2) | étalement drain 4,90 ms → **≤ 3 ms** (cible dérivée : garde 4 max sous 1120 ⇒ 38 cmds ≈ 2,6 ms attendus) ; 1re arrivée→1er mapping 21,25 ms → **≤ 20 ms + passe ISR** ; dernière arrivée→dernier mapping 13,67 ms → **≤ 12 ms** | reglog |
| T5 | Multi-canaux (G3) | vecteur 0x90/0x91/0x92 (3 Note On, canaux 1/2/3) → 3 mappings (6 écritures reglog) aux valeurs attendues | reglog |
| T6 | Stress rejoué | rx_lost mesuré et comparé à 22 (documenté — la cause racine est la passe ISR, non adressée en Z6, voir §5) | sidecar |
| T7 | Rejouabilité | double run, manifeste stable | diff |
| T8 | Rapports | NOTE résultats, avancement, STATUS, MD5 NOTE-Z1 (G4) | fichiers |

## 4. Hypothèses

- **H1** : un seul poll status par itération ne dégrade pas le débit
  TX maximal (itération < 320 µs ⇒ au moins une écriture TX possible
  par intervalle série) — à vérifier par T3 (tx_bytes=43 inchangé).
- **H2** : le drain CMDFIFO en idle ne casse pas l'atomicité bus
  (la boucle reste seule utilisatrice du bus — invariant B1 amendé
  Z5, validé Jérôme) ;
- **H3** : mapper tous les canaux ne change pas les vecteurs Z5
  existants (ils n'utilisent que le canal 1) — vérifié par T3/T4.

## 5. Hors scope Z6 (documenté)

- **Passes ISR longues en saturation soutenue** (cause racine des
  22/100 pertes du stress Z5) : le fix côté logiciel serait de
  plafonner la consommation par passe, mais cela déplacerait la
  perte du buffer puce vers la FIFO RAM (ovf) sans la supprimer —
  le vrai fix est la **FIFO 64 octets rév. B** (arbitrage B, côté
  MNS). Z6 se contente de re-mesurer (T6) et documenter.
- T10 mux (drapeau S3), support diagnostic S1b (réactif), INT puce
  (étude MNS séparée, arbitrage B).

## 6. Résultats mesurés (27/12/2026)

Runner : `scripts/run_dumps_z6.sh` ; analyse :
`resultats/z6/analyse_dumps_z6.txt` ; comptage :
`resultats/z6/compte_cycles_boucle_z6.txt`.

- **T1 OK** — non-régression : manifestes Z1-Z5 identiques à HEAD
  (runner) ; `make all` 0 warning ; `make test` vert
  (158/158, 58/58, 78/78, 238/238, 113/113) ; ZEXALL byte-identique
  (`resultats/z6/zexall-z6.log`).
- **T2 OK** — budget : pire cas **charge = 777 cycles = 222,0 µs**
  (cible G1 ≤ 800 **atteinte**, marge 30,6 % sur le spec 1120 ; v2 :
  981) ; idle garde 4 = **959 cycles ≤ 1120** (garde 5 = 1180 →
  exclue, d'où la garde 4). Leviers appliqués : poll unique sauvé en
  RAM, poll/lecture $18 inlinés, rx_push/tx_push inlinés dans
  rx_drain (init écrit la trame de démarrage directement en TXFIFO),
  tx_try_pop sans push/pop, cmd_apply à wr_reg inliné et tail mis à
  jour avant chargement reg/val, décision idle/charge sans
  `and 0x03`/`cp` redondants.
- **T3 OK** — non-régression fonctionnelle (z6_t9b_sature) :
  rx_lost=**0**, tx_bytes=**43**, push_cnt=pop_cnt=40, isr_cnt=2,
  ovf tous nuls, occupation cohérente, CMDFIFO 38/38, page RXFIFO ==
  flux RX dans l'ordre, **38 mappings aux valeurs exactes**, txlog
  43 émissions de 320,000 µs, départs ≥ 320 µs. H1 vérifiée
  empiriquement (poll unique : pas de perte de débit TX).
- **T4 Partiellement atteint — 1 critère manqué sur 3, consigné
  honnêtement (cible pré-enregistrée non déplacée)** :
  - étalement du drain CMDFIFO : **3,04 ms** (cible ≤ 3 ms —
    **manqué de 0,04 ms, 1,3 %** ; v2 : 4,90 ms, soit −38 %) ;
  - 1re arrivée→1er mapping : **21,17 ms** ≤ 24 ms **OK** (v2 :
    21,25 ms — dominé par la passe ISR ~6 ms, non adressée en Z6) ;
  - dernière arrivée→dernier mapping : **11,73 ms** ≤ 12 ms **OK**
    (v2 : 13,67 ms, −14 %).
  - **Cause racine du dépassement (mesurée sur la timeline reglog)** :
    les écritures TX d'écho continuent jusqu'à 28,15 ms, **pendant**
    la fenêtre de drain (26,17-29,21 ms) — chaque itération « TX
    servi » est une itération charge (1 cmd max). Ce retard TX est
    lui-même inhérent au coût d'itération : à 777 cycles (222 µs),
    les visites TXBUSY tombent tous les ~444 µs > cadence série
    320 µs → l'écho accumule un retard sous saturation RX simultanée
    (sans perte : tx_bytes=43 complet, espacements ≥ 320 µs).
    Finding transmis : le full-duplex écho à cadence exacte dans les
    deux sens n'est pas soutenable mono-thread à 3,5 MHz avec ce
    coût d'itération ; la spec priorise d'ailleurs le RX
    (« RX est prioritaire dans l'esprit instrument », §3bis), ce que
    le pilote respecte (rx_lost=0). Option priorité cmd > TX quand la CMDFIFO est en
    backlog : **orientation actée par Jérôme le 27/12/2026** —
    « priorité cmd>TX en backlog acceptable pour un instrument »,
    laissée à ZOTSynth pour Z7 ; ne bloque ni S1b ni S2/S3 côté MNS.
- **T5 OK** — multi-canaux (G3) : z6_t9e_multichan (0x90/0x91/0x92)
  → **6 écritures reglog aux valeurs exactes** (W$11=3C, W$13=40,
  W$11=40, W$13=41, W$11=43, W$13=42), CMDFIFO 6/6, tx_bytes=12,
  rx_lost=0.
- **T6 OK (mesure documentée)** — stress : rx_lost=**22**, **identique
  au v2** (cause racine = passes ISR, non adressée en Z6, §5) ;
  tx_bytes=81 == 3 + push_cnt(78) ; ovf RAM nuls ; compteurs
  cohérents ; isr_cnt=3.
- **Références OK** — z6_t9c_mapping (W$11=3C, W$13=40, W$13=00 ;
  tx_bytes=9) et z6_t9d_running (3C/40/3E/41 ; tx_bytes=8).
- **T7** — rejouabilité : double exécution du runner, manifeste
  stable (voir §vérifications).
- **T8** — présents rapport : présente NOTE, `avancement.md`,
  `STATUS.md`, G4 (MD5 spec re-consigné dans NOTE-Z1 §6).
- **Analyse** : `resultats/z6/analyse_dumps_z6.txt` — **30 contrôles,
  1 échec** (le T4 étalement drain, documenté ci-dessus).

**Bugs trouvés et corrigés pendant la session (consignés)** :
1. `ei` oublié avant la boucle en v3 initial → isr_cnt=0 partout,
   RXFIFO jamais consommée (rx_ovf=37 au stress) — corrigé
   (`ld bc,0xFFFD` + `ei` explicites avant loop).
2. Définition d'idle initiale (`status&3 == 2`) classait « TXBUSY=0 +
   TXFIFO vide » en charge → drain jamais engagé à pleine garde —
   corrigé (idle = RXRDY=0 ET (TXBUSY=1 OU TX non servi, via retour
   A=1/0 de tx_try_pop sauvé en D)).
