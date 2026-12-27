#!/usr/bin/env python3
"""count_loop_cycles_z8.py — comptage statique des chemins de la
boucle du pilote v4 (Z8, priorité cmd > TX en backlog CMDFIFO).
Chemins pré-enregistrés (NOTE-Z8 §2 amendée avant run) :

  - P1 CHARGE sans backlog (RX servi + TX écrit + 1 cmd) :
    cible interne Z8 ≤ 850 (dérivation : v3 777 + test backlog 46),
    spec ≤ 1120 ;
  - P2 CHARGE avec backlog (RX servi + 1 cmd, TX différé) : spec ≤ 1120 ;
  - P2b CHARGE TXBUSY=1 (RX servi + 1 cmd) : spec ≤ 1120 ;
  - P3 IDLE TXBUSY=1 + drain 4 (inchangé v3) : spec ≤ 1120 ;
  - P4 IDLE avec backlog, TXBUSY=0 + drain 4 (TX différé) : spec ≤ 1120 ;
  - P5 IDLE sans backlog via TXFIFO vide + drain 4 (ISR a poussé des
    cmds entre le test de backlog et le drain) : spec ≤ 1120 —
    **pire cas global v4**. Chemin équivalent v3 (~1038) non compté
    dans la grille Z6 (gap de comptage Z6 consigné, sans conséquence
    spec : 1038 ≤ 1120) — NOTE-Z8 §2 amendée.

Timings : z80.c (source de vérité, H5 NOTE-Z5), repris de
count_loop_cycles_z6.py. Trace instruction par instruction sur le
listing assemblé de scripts/z8/pilote_v4.asm (ré-assemblé ici).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import z80asm  # noqa: E402

T = {
    'call': 17, 'ret': 10, 'ld_a_n': 7, 'ld_a_nn': 13, 'ld_nn_a': 13,
    'ld_hl_nn': 16, 'ld_nn_hl': 16, 'ld_rr_nn': 10, 'inc_a': 4,
    'inc_hl': 6, 'and_n': 7, 'cp_r': 4, 'cp_n': 7, 'or_a': 4,
    'add_a_a': 4, 'srl_a': 8, 'ld_r_r': 4, 'ld_r_n': 7, 'ld_a_hl': 7,
    'ld_hl_a': 7, 'ld_r_hl': 7, 'ld_hl_r': 7, 'ld_h_n': 7,
    'out_c_a': 12, 'in_a_c': 12, 'jr_taken': 12, 'jr_not': 7, 'jr': 12,
    'ld_hl_n': 11,  # ld (hl),n
    'xor_a': 4,
}

POLL = [("poll inliné : ld a,0x19 / out / in / ld (last_status),a",
         ['ld_a_n', 'out_c_a', 'in_a_c', 'ld_nn_a'])]

RX_DRAIN = [
    ("call rx_drain", ['call']),
    ("  rx_drain : ld a,0x18 / out / in / ld e,a",
     ['ld_a_n', 'out_c_a', 'in_a_c', 'ld_r_r']),
    ("  rx_push inliné (1) : ld a,(rx_head) / ld l,a / ld h,0xF2 / "
     "inc a / and 0x3F / ld d,a / ld a,(rx_tail) / cp d / jr z non pris",
     ['ld_a_nn', 'ld_r_r', 'ld_h_n', 'inc_a', 'and_n', 'ld_r_r',
      'ld_a_nn', 'cp_r', 'jr_not']),
    ("  rx_push (2) : ld a,e / ld (hl),a / ld a,d / ld (rx_head),a / "
     "ld hl,(push_cnt) / inc hl / ld (push_cnt),hl",
     ['ld_r_r', 'ld_hl_a', 'ld_r_r', 'ld_nn_a', 'ld_hl_nn', 'inc_hl',
      'ld_nn_hl']),
    ("  tx_push inliné (1) : ld a,(tx_head) / ld l,a / ld h,0xF3 / "
     "inc a / and 0x3F / ld d,a / ld a,(tx_tail) / cp d / jr z non pris",
     ['ld_a_nn', 'ld_r_r', 'ld_h_n', 'inc_a', 'and_n', 'ld_r_r',
      'ld_a_nn', 'cp_r', 'jr_not']),
    ("  tx_push (2) : ld a,e / ld (hl),a / ld a,d / ld (tx_head),a / ret",
     ['ld_r_r', 'ld_hl_a', 'ld_r_r', 'ld_nn_a', 'ret']),
]

TX_TRY_POP_PLEIN = [
    ("call tx_try_pop", ['call']),
    ("  tx_try_pop (non vide) : ld a,(tx_head) / ld d,a / "
     "ld a,(tx_tail) / cp d / jr z non pris / ld l,a / ld h,0xF3 / "
     "ld e,(hl) / inc a / and 0x3F / ld (tx_tail),a",
     ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not', 'ld_r_r',
      'ld_h_n', 'ld_r_hl', 'inc_a', 'and_n', 'ld_nn_a']),
    ("  tx_try_pop : ld a,0x18 / out / ld bc,0xBFFD / ld a,e / out / "
     "ld bc,0xFFFD / ld a,1 / ret",
     ['ld_a_n', 'out_c_a', 'ld_rr_nn', 'ld_r_r', 'out_c_a', 'ld_rr_nn',
      'ld_a_n', 'ret']),
    ("  ld d,a (tx_served)", ['ld_r_r']),
]

TX_TRY_POP_VIDE = [
    ("call tx_try_pop", ['call']),
    ("  tx_try_pop (vide) : ld a,(tx_head) / ld d,a / ld a,(tx_tail) / "
     "cp d / jr z PRIS / xor a / ret",
     ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_taken', 'xor_a', 'ret']),
    ("  ld d,a (tx_served=0)", ['ld_r_r']),
]

CMD_APPLY = [
    ("call cmd_apply", ['call']),
    ("  cmd_apply (appliqué) : ld a,(cmd_head) / ld d,a / "
     "ld a,(cmd_tail) / cp d / jr z non pris / add a,a / ld l,a / "
     "ld h,0xF4 / srl a / inc a / and 0x3F / ld (cmd_tail),a / "
     "ld a,(hl) / inc hl / ld e,(hl)",
     ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not', 'add_a_a',
      'ld_r_r', 'ld_h_n', 'srl_a', 'inc_a', 'and_n', 'ld_nn_a',
      'ld_a_hl', 'inc_hl', 'ld_r_hl']),
    ("  cmd_apply : out / ld bc,0xBFFD / ld a,e / out / "
     "ld bc,0xFFFD / ld a,1 / ret",
     ['out_c_a', 'ld_rr_nn', 'ld_r_r', 'out_c_a', 'ld_rr_nn',
      'ld_a_n', 'ret']),
]

BACKLOG_TEST_VIDE = [
    ("test backlog : ld a,(cmd_head) / ld d,a / ld a,(cmd_tail) / cp d / "
     "jr z PRIS (vide → loop_tx_service)",
     ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_taken']),
]
BACKLOG_TEST_PLEIN = [
    ("test backlog : ld a,(cmd_head) / ld d,a / ld a,(cmd_tail) / cp d / "
     "jr z non pris (backlog)",
     ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not']),
]


def drain(n_cmds):
    """loop_idle : jusqu'à n cmd_apply (garde), or a / jr z entre."""
    trace = []
    for i in range(n_cmds):
        last = (i == n_cmds - 1)
        trace.extend(CMD_APPLY)
        if not last:
            trace.append(("or a / jr z non pris", ['or_a', 'jr_not']))
    trace.append(("loop_end : jr loop", ['jr']))
    return trace


def sum_trace(trace):
    total = 0
    for label, keys in trace:
        sub = sum(T[k] for k in keys)
        total += sub
        print(f"  {sub:5d}  {label}")
    return total


BUDGET = 1120
CIBLE_P1 = 850


def main():
    src = open(os.path.join(HERE, "z8", "pilote_v4.asm")).read()
    prog, listing, labels = z80asm.assemble(src)
    print(f"pilote_v4.asm : {len(prog)} octets assemblés\n")

    results = {}

    print("=== P1 CHARGE sans backlog (RX + TX + 1 cmd) — cible ≤ %d, "
          "spec ≤ %d ===" % (CIBLE_P1, BUDGET))
    p1 = (POLL
          + [("and 0x01 / jr z non pris (RXRDY=1)", ['and_n', 'jr_not'])]
          + RX_DRAIN
          + [("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz non pris "
              "(TXBUSY=0)", ['ld_a_nn', 'and_n', 'jr_not'])]
          + BACKLOG_TEST_VIDE
          + TX_TRY_POP_PLEIN
          + [("loop_no_tx : ld a,(last_status) / and 0x01 / jr nz PRIS "
              "(RX servi → charge)", ['ld_a_nn', 'and_n', 'jr_taken'])]
          + CMD_APPLY
          + [("jr loop", ['jr'])])
    results["P1"] = sum_trace(p1)
    print(f"  -----\n  {results['P1']:5d}  TOTAL P1 = "
          f"{results['P1']/3.5:.1f} µs à 3,5 MHz\n")

    print("=== P2 CHARGE avec backlog (RX + 1 cmd, TX différé) — "
          "spec ≤ %d ===" % BUDGET)
    p2 = (POLL
          + [("and 0x01 / jr z non pris (RXRDY=1)", ['and_n', 'jr_not'])]
          + RX_DRAIN
          + [("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz non pris "
              "(TXBUSY=0)", ['ld_a_nn', 'and_n', 'jr_not'])]
          + BACKLOG_TEST_PLEIN
          + [("ld a,(last_status) / and 0x01 / jr nz PRIS (charge → "
              "loop_cmd_one)", ['ld_a_nn', 'and_n', 'jr_taken'])]
          + CMD_APPLY
          + [("jr loop", ['jr'])])
    results["P2"] = sum_trace(p2)
    print(f"  -----\n  {results['P2']:5d}  TOTAL P2 = "
          f"{results['P2']/3.5:.1f} µs\n")

    print("=== P2b CHARGE TXBUSY=1 (RX + 1 cmd) — spec ≤ %d ===" % BUDGET)
    p2b = (POLL
           + [("and 0x01 / jr z non pris (RXRDY=1)", ['and_n', 'jr_not'])]
           + RX_DRAIN
           + [("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz PRIS "
               "(TXBUSY=1 → loop_no_tx)", ['ld_a_nn', 'and_n', 'jr_taken'])]
           + [("loop_no_tx : ld a,(last_status) / and 0x01 / jr nz PRIS "
               "(RX servi → charge)", ['ld_a_nn', 'and_n', 'jr_taken'])]
           + CMD_APPLY
           + [("jr loop", ['jr'])])
    results["P2b"] = sum_trace(p2b)
    print(f"  -----\n  {results['P2b']:5d}  TOTAL P2b = "
          f"{results['P2b']/3.5:.1f} µs\n")

    print("=== P3 IDLE TXBUSY=1 + drain 4 (inchangé v3) — spec ≤ %d ==="
          % BUDGET)
    p3 = (POLL
          + [("and 0x01 / jr z PRIS (RXRDY=0)", ['and_n', 'jr_taken'])]
          + [("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz PRIS "
              "(TXBUSY=1 → loop_no_tx)", ['ld_a_nn', 'and_n', 'jr_taken'])]
          + [("loop_no_tx : ld a,(last_status) / and 0x01 / jr nz non pris / "
              "ld a,(last_status) / and 0x02 / jr nz PRIS (idle)",
              ['ld_a_nn', 'and_n', 'jr_not', 'ld_a_nn', 'and_n', 'jr_taken'])]
          + drain(4))
    results["P3"] = sum_trace(p3)
    print(f"  -----\n  {results['P3']:5d}  TOTAL P3 = "
          f"{results['P3']/3.5:.1f} µs\n")

    print("=== P4 IDLE avec backlog, TXBUSY=0 + drain 4 (TX différé) — "
          "spec ≤ %d ===" % BUDGET)
    p4 = (POLL
          + [("and 0x01 / jr z PRIS (RXRDY=0)", ['and_n', 'jr_taken'])]
          + [("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz non pris "
              "(TXBUSY=0)", ['ld_a_nn', 'and_n', 'jr_not'])]
          + BACKLOG_TEST_PLEIN
          + [("ld a,(last_status) / and 0x01 / jr nz non pris (idle)",
              ['ld_a_nn', 'and_n', 'jr_not'])]
          + [("jr loop_idle", ['jr'])]
          + drain(4))
    results["P4"] = sum_trace(p4)
    print(f"  -----\n  {results['P4']:5d}  TOTAL P4 = "
          f"{results['P4']/3.5:.1f} µs\n")

    print("=== P5 IDLE sans backlog via TXFIFO vide + drain 4 "
          "(pire cas global) — spec ≤ %d ===" % BUDGET)
    p5 = (POLL
          + [("and 0x01 / jr z PRIS (RXRDY=0)", ['and_n', 'jr_taken'])]
          + [("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz non pris "
              "(TXBUSY=0)", ['ld_a_nn', 'and_n', 'jr_not'])]
          + BACKLOG_TEST_VIDE
          + TX_TRY_POP_VIDE
          + [("loop_no_tx : ld a,(last_status) / and 0x01 / jr nz non pris / "
              "ld a,(last_status) / and 0x02 / jr nz non pris / ld a,d / "
              "or a / jr nz non pris (rien à transporter → idle)",
              ['ld_a_nn', 'and_n', 'jr_not', 'ld_a_nn', 'and_n', 'jr_not',
               'ld_r_r', 'or_a', 'jr_not'])]
          + drain(4))
    results["P5"] = sum_trace(p5)
    print(f"  -----\n  {results['P5']:5d}  TOTAL P5 = "
          f"{results['P5']/3.5:.1f} µs\n")

    print("=== Contrôles ===")
    ok = True
    for k in ("P1", "P2", "P2b", "P3", "P4", "P5"):
        v = results[k]
        status = "OK" if v <= BUDGET else "ÉCHEC"
        if v > BUDGET:
            ok = False
        print(f"  {k:4s} = {v:5d} cycles ({v/3.5:6.1f} µs) — spec ≤ "
              f"{BUDGET} : {status}")
    p1_ok = results["P1"] <= CIBLE_P1
    print(f"  P1 cible interne Z8 ≤ {CIBLE_P1} : "
          f"{'OK' if p1_ok else 'NON atteinte'}")
    ok = ok and p1_ok
    pire = max(results.values())
    print(f"  pire cas global v4 = {pire} cycles ({pire/3.5:.1f} µs) "
          f"— marge spec {BUDGET - pire} cycles")
    # contrôle garde 5 sur le pire cas (P5) :
    garde5 = results["P5"] + 190 + 11
    print(f"  contrôle : garde 5 sur P5 donnerait {garde5} cycles — "
          f"{'< 1120' if garde5 <= BUDGET else '≥ 1120, d’où la garde 4'}")
    if garde5 <= BUDGET:
        ok = False
        print("  ÉCHEC : la garde 4 n'est plus justifiée")
    print(f"\nVerdict comptage : {'OK' if ok else 'ÉCHEC'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
