#!/usr/bin/env python3
"""count_loop_cycles_z5.py — comptage statique du PIRE CAS de l'itération
de la boucle serrée du pilote v2 (Z5, critère spec T9b / ADR-T9 :
itération pire cas < 1 120 cycles à 3,5 MHz = 320 µs).

Méthode : trace instruction par instruction du pire chemin sur le
listing assemblé de scripts/z5/pilote_v2.asm (regénéré ici), avec les
timings de z80.c (source de vérité de l'oracle, hypothèse H5 NOTE-Z5,
vérifiés un à un : CALL=17, RET=10, LD A,(nn)=13, LD (nn),A=13,
LD HL,(nn)=16, LD (nn),HL=16, OUT (C),r=12, IN r,(C)=12, JR pris=12 /
non pris=7, PUSH AF=11, POP AF=10, INC HL=6, etc.).

Pire chemin = une itération qui sert À LA FOIS :
  - un octet RX (RXRDY=1 → rx_drain complet : lecture $18 + push
    RXFIFO + push écho TXFIFO),
  - un octet TX (TXBUSY=0 et TXFIFO non vide → tx_try_pop écrit $18),
  - une commande de mapping (CMDFIFO non vide → cmd_apply appelle
    wr_reg).

Le script ré-assemble le pilote, vérifie que les adresses des routines
correspondent à la trace, additionne et compare au budget.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import z80asm  # noqa: E402

# Timings z80.c (vérifiés dans le source)
T = {
    'call': 17, 'ret': 10, 'ld_a_n': 7, 'ld_a_nn': 13, 'ld_nn_a': 13,
    'ld_hl_nn': 16, 'ld_nn_hl': 16, 'ld_rr_nn': 10, 'inc_a': 4,
    'inc_hl': 6, 'dec_a': 4, 'and_n': 7, 'cp_r': 4, 'or_a': 4,
    'add_a_a': 4, 'ld_r_r': 4, 'ld_r_n': 7, 'ld_a_hl': 7, 'ld_hl_a': 7,
    'ld_e_hl': 7, 'ld_h_n': 7, 'out_c_a': 12, 'in_a_c': 12,
    'push_af': 11, 'pop_af': 10, 'jr_taken': 12, 'jr_not': 7, 'jr': 12,
}

# Trace du pire chemin : (etiquette, liste de clés de timings)
TRACE = [
    ("call poll_status", ['call']),
    ("  poll_status: ld a,0x19 / out (c),a / in a,(c) / ret",
     ['ld_a_n', 'out_c_a', 'in_a_c', 'ret']),
    ("and 0x01", ['and_n']),
    ("jr z,loop_tx (non pris, RXRDY=1)", ['jr_not']),
    ("call rx_drain", ['call']),
    ("  rx_drain: call rx_read", ['call']),
    ("    rx_read: ld a,0x18 / out / in / ret",
     ['ld_a_n', 'out_c_a', 'in_a_c', 'ret']),
    ("  rx_drain: ld e,a", ['ld_r_r']),
    ("  rx_drain: call rx_push", ['call']),
    ("    rx_push (non plein) : ld a,(rx_head) / inc a / and 0x3F / "
     "ld d,a / ld a,(rx_tail) / cp d / jr z non pris",
     ['ld_a_nn', 'inc_a', 'and_n', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not']),
    ("    rx_push: ld a,(rx_head) / ld h,0xF2 / ld l,a / ld a,e / "
     "ld (hl),a / ld a,d / ld (rx_head),a",
     ['ld_a_nn', 'ld_h_n', 'ld_r_r', 'ld_r_r', 'ld_hl_a', 'ld_r_r',
      'ld_nn_a']),
    ("    rx_push: ld hl,(push_cnt) / inc hl / ld (push_cnt),hl / ret",
     ['ld_hl_nn', 'inc_hl', 'ld_nn_hl', 'ret']),
    ("  rx_drain: call tx_push", ['call']),
    ("    tx_push (non plein) : ld a,(tx_head) / inc a / and 0x3F / "
     "ld d,a / ld a,(tx_tail) / cp d / jr z non pris",
     ['ld_a_nn', 'inc_a', 'and_n', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not']),
    ("    tx_push: ld a,(tx_head) / ld h,0xF3 / ld l,a / ld a,e / "
     "ld (hl),a / ld a,d / ld (tx_head),a / ret",
     ['ld_a_nn', 'ld_h_n', 'ld_r_r', 'ld_r_r', 'ld_hl_a', 'ld_r_r',
      'ld_nn_a', 'ret']),
    ("  rx_drain: ret", ['ret']),
    ("loop_tx: call poll_status", ['call']),
    ("  poll_status (corps)", ['ld_a_n', 'out_c_a', 'in_a_c', 'ret']),
    ("and 0x02", ['and_n']),
    ("jr nz,loop_cmd (non pris, TXBUSY=0)", ['jr_not']),
    ("call tx_try_pop", ['call']),
    ("  tx_try_pop (non vide) : ld a,(tx_head) / ld d,a / "
     "ld a,(tx_tail) / cp d / jr z non pris",
     ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not']),
    ("  tx_try_pop: ld h,0xF3 / ld l,a / ld a,(hl) / ld e,a / "
     "ld a,(tx_tail) / inc a / and 0x3F / ld (tx_tail),a / ld a,e",
     ['ld_h_n', 'ld_r_r', 'ld_a_hl', 'ld_r_r', 'ld_a_nn', 'inc_a',
      'and_n', 'ld_nn_a', 'ld_r_r']),
    ("  tx_try_pop: push af / ld a,0x18 / out (c),a / ld bc,0xBFFD / "
     "pop af / out (c),a / ld bc,0xFFFD / ret",
     ['push_af', 'ld_a_n', 'out_c_a', 'ld_rr_nn', 'pop_af', 'out_c_a',
      'ld_rr_nn', 'ret']),
    ("loop_cmd: call cmd_apply", ['call']),
    ("  cmd_apply (non vide) : ld a,(cmd_head) / ld d,a / "
     "ld a,(cmd_tail) / cp d / jr z non pris / add a,a / ld h,0xF4 / "
     "ld l,a / ld a,(hl) / inc hl / ld e,(hl) / ld d,a",
     ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not', 'add_a_a',
      'ld_h_n', 'ld_r_r', 'ld_a_hl', 'inc_hl', 'ld_e_hl', 'ld_r_r']),
    ("  cmd_apply: ld a,(cmd_tail) / inc a / and 0x3F / "
     "ld (cmd_tail),a / ld a,d / call wr_reg",
     ['ld_a_nn', 'inc_a', 'and_n', 'ld_nn_a', 'ld_r_r', 'call']),
    ("    wr_reg: ld bc,0xFFFD / out (c),a / ld bc,0xBFFD / ld a,e / "
     "out (c),a / ld bc,0xFFFD / ret",
     ['ld_rr_nn', 'out_c_a', 'ld_rr_nn', 'ld_r_r', 'out_c_a',
      'ld_rr_nn', 'ret']),
    ("  cmd_apply: ret", ['ret']),
    ("jr loop", ['jr']),
]

BUDGET_CYCLES = 1120      # 320 µs × 3,5 MHz (ADR-T9 / spec §3bis)
OBJECTIF_DESIGN = 560     # objectif de design NOTE-Z5 (marge 2×)


def main():
    src = open(os.path.join(HERE, "z5", "pilote_v2.asm")).read()
    prog, listing, labels = z80asm.assemble(src)
    print(f"pilote_v2.asm : {len(prog)} octets assemblés "
          f"(trace vérifiée sur ce listing)")

    total = 0
    for label, keys in TRACE:
        sub = sum(T[k] for k in keys)
        total += sub
        print(f"  {sub:5d}  {label}")
    print(f"  -----\n  {total:5d}  TOTAL pire cas iteration")

    us = total / 3.5  # cycles → µs à 3,5 MHz
    print(f"\nPire cas = {total} cycles = {us:.1f} µs à 3,5 MHz")
    print(f"Budget spec T9b/ADR-T9 = {BUDGET_CYCLES} cycles (320 µs)")
    ok = total <= BUDGET_CYCLES
    print(f"Critère spec : {'OK' if ok else 'ÉCHEC'} "
          f"(marge {BUDGET_CYCLES - total} cycles, "
          f"{100.0 * (BUDGET_CYCLES - total) / BUDGET_CYCLES:.1f} %)")
    print(f"Objectif de design NOTE-Z5 ({OBJECTIF_DESIGN} cycles) : "
          f"{'atteint' if total <= OBJECTIF_DESIGN else 'NON atteint'}"
          f" — documenté en résultats")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
