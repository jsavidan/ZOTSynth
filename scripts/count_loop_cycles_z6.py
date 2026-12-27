#!/usr/bin/env python3
"""count_loop_cycles_z6.py — comptage statique des pires cas de la
boucle du pilote v3 (Z6). Deux chemins pré-enregistrés (NOTE-Z6 §3) :

  - CHARGE (RX servi + TX écrit + 1 commande aplicada) : cible ≤ 800
    cycles (G1), et toujours ≤ 1120 (spec T9b/ADR-T9) ;
  - IDLE DRAIN (rien à transporter + 4 commandes CMDFIFO, garde max) :
    doit rester ≤ 1120 (spec) — la garde 4 est dérivée de cette
    contrainte (NOTE-Z6 §3).

Timings : z80.c (source de vérité, H5 NOTE-Z5), vérifiés un à un.
Trace instruction par instruction sur le listing assemblé de
scripts/z6/pilote_v3.asm (ré-assemblé ici).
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
}

# --- chemin CHARGE : poll + RX drain (rx_push+tx_push inlinés) + TX + 1 cmd
CHARGE = [
    ("poll inliné : ld a,0x19 / out / in / ld (last_status),a",
     ['ld_a_n', 'out_c_a', 'in_a_c', 'ld_nn_a']),
    ("and 0x01 / jr z non pris (RXRDY=1)", ['and_n', 'jr_not']),
    ("call rx_drain", ['call']),
    ("  rx_drain : ld a,0x18 / out / in / ld e,a",
     ['ld_a_n', 'out_c_a', 'in_a_c', 'ld_r_r']),
    ("  rx_push inliné : ld a,(rx_head) / ld l,a / ld h,0xF2 / inc a / "
     "and 0x3F / ld d,a / ld a,(rx_tail) / cp d / jr z non pris",
     ['ld_a_nn', 'ld_r_r', 'ld_h_n', 'inc_a', 'and_n', 'ld_r_r',
      'ld_a_nn', 'cp_r', 'jr_not']),
    ("  rx_push : ld a,e / ld (hl),a / ld a,d / ld (rx_head),a / "
     "ld hl,(push_cnt) / inc hl / ld (push_cnt),hl",
     ['ld_r_r', 'ld_hl_a', 'ld_r_r', 'ld_nn_a', 'ld_hl_nn', 'inc_hl',
      'ld_nn_hl']),
    ("  tx_push inliné : ld a,(tx_head) / ld l,a / ld h,0xF3 / inc a / "
     "and 0x3F / ld d,a / ld a,(tx_tail) / cp d / jr z non pris",
     ['ld_a_nn', 'ld_r_r', 'ld_h_n', 'inc_a', 'and_n', 'ld_r_r',
      'ld_a_nn', 'cp_r', 'jr_not']),
    ("  tx_push : ld a,e / ld (hl),a / ld a,d / ld (tx_head),a / ret",
     ['ld_r_r', 'ld_hl_a', 'ld_r_r', 'ld_nn_a', 'ret']),
    ("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz non pris",
     ['ld_a_nn', 'and_n', 'jr_not']),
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
    ("loop_no_tx : ld a,(last_status) / and 0x01 / jr nz PRIS (RX servi → charge)",
     ['ld_a_nn', 'and_n', 'jr_taken']),
    ("loop_cmd_one : call cmd_apply", ['call']),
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
    ("jr loop", ['jr']),
]

# --- chemin IDLE DRAIN : poll + rien à transporter + 4 cmds (garde max)
def idle_drain(n_cmds):
    trace = [
        ("poll inliné", ['ld_a_n', 'out_c_a', 'in_a_c', 'ld_nn_a']),
        ("and 0x01 / jr z PRIS (RXRDY=0)", ['and_n', 'jr_taken']),
        ("loop_no_rx : ld a,(last_status) / and 0x02 / jr nz PRIS (TXBUSY=1)",
         ['ld_a_nn', 'and_n', 'jr_taken']),
        ("loop_no_tx : ld a,(last_status) / and 0x01 / jr nz non pris / "
         "ld a,(last_status) / and 0x02 / jr nz PRIS (idle)",
         ['ld_a_nn', 'and_n', 'jr_not', 'ld_a_nn', 'and_n', 'jr_taken']),
    ]
    for i in range(n_cmds):
        last = (i == n_cmds - 1)
        trace.append((f"cmd {i+1} : call cmd_apply (appliqué)", ['call']))
        trace.append((f"  cmd_apply corps (appliqué)",
                      ['ld_a_nn', 'ld_r_r', 'ld_a_nn', 'cp_r', 'jr_not',
                       'add_a_a', 'ld_r_r', 'ld_h_n', 'srl_a', 'inc_a',
                       'and_n', 'ld_nn_a', 'ld_a_hl', 'inc_hl', 'ld_r_hl',
                       'out_c_a', 'ld_rr_nn', 'ld_r_r', 'out_c_a',
                       'ld_rr_nn', 'ld_a_n', 'ret']))
        if not last:
            trace.append(("or a / jr z non pris", ['or_a', 'jr_not']))
    trace.append(("jr loop", ['jr']))
    return trace

BUDGET = 1120
CIBLE_CHARGE = 800


def sum_trace(trace):
    total = 0
    for label, keys in trace:
        sub = sum(T[k] for k in keys)
        total += sub
        print(f"  {sub:5d}  {label}")
    return total


def main():
    src = open(os.path.join(HERE, "z6", "pilote_v3.asm")).read()
    prog, listing, labels = z80asm.assemble(src)
    print(f"pilote_v3.asm : {len(prog)} octets assemblés\n")

    print("=== CHARGE (RX + TX + 1 cmd) — cible ≤ %d, spec ≤ %d ==="
          % (CIBLE_CHARGE, BUDGET))
    c = sum_trace(CHARGE)
    print(f"  -----\n  {c:5d}  TOTAL charge = {c/3.5:.1f} µs à 3,5 MHz")
    ok_c = c <= CIBLE_CHARGE
    ok_s = c <= BUDGET
    print(f"  cible G1 ≤ {CIBLE_CHARGE} : {'OK' if ok_c else 'NON atteinte'}"
          f" ; spec ≤ {BUDGET} : {'OK' if ok_s else 'ÉCHEC'}\n")

    print("=== IDLE DRAIN (garde 4 cmds) — spec ≤ %d ===" % BUDGET)
    i4 = sum_trace(idle_drain(4))
    print(f"  -----\n  {i4:5d}  TOTAL idle(4) = {i4/3.5:.1f} µs")
    ok_i = i4 <= BUDGET
    print(f"  spec ≤ {BUDGET} : {'OK' if ok_i else 'ÉCHEC'}")
    i5 = sum_trace(idle_drain(5))
    print(f"  (contrôle : garde 5 donnerait {i5} cycles — "
          f"{'< 1120' if i5 <= BUDGET else '≥ 1120, d’où la garde 4'})")

    ok = ok_c and ok_s and ok_i
    print(f"\nVerdict comptage : {'OK' if ok else 'ÉCHEC'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
