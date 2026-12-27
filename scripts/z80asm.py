#!/usr/bin/env python3
"""z80asm.py — assembleur Z80 custom (sous-ensemble) pour ZOTSynth Z3.

Décision d'arbitrage Jérôme 27/12/2026 (session Z3) : pasmo/sjasmplus
indisponibles (Homebrew sans formule, sources non récupérables) →
assembleur custom en Python, sans dépendance.

Usage :
    python3 scripts/z80asm.py source.asm -o sortie.bin [-l listing.txt]

Syntaxe : classique Z80, insensible à la casse, commentaires « ; ».
  - labels : « nom: » en début de ligne ou « nom equ expr »
  - directives : org expr, equ, db/defb expr[, expr...] (octets, chaînes
    "..." acceptées), end
  - expressions : décimal, $FF / 0xFF, %1010 / 0b1010, 'c', labels,
    + - * / & | ^ << >> et parenthèses
  - instructions : sous-ensemble couvrant le pilote Z3 et ses descendance
    (ld/out/in/jr/jp/call/ret/push/pop/alu/bit/set/res/srl/djnz...)

Sortie : binaire brut + listing optionnel (adresse, octets, source) —
le listing est embarqué en commentaires dans les scripts de dump
(convention Z1/Z2 : le hex commité fait foi pour la rejouabilité).
"""

import sys
import re

REG8 = {'b': 0, 'c': 1, 'd': 2, 'e': 3, 'h': 4, 'l': 5, '(hl)': 6, 'a': 7}
REG16 = {'bc': 0, 'de': 1, 'hl': 2, 'sp': 3}
REG16STK = {'bc': 0, 'de': 1, 'hl': 2, 'af': 3}
COND = {'nz': 0, 'z': 1, 'nc': 2, 'c': 3, 'po': 4, 'pe': 5, 'p': 6, 'm': 7}


class AsmError(Exception):
    pass


TOKEN_RE = re.compile(r"""
    (\$[0-9A-Fa-f]+)        # $FF
  | (0[xX][0-9A-Fa-f]+)     # 0xFF
  | (%[01]+)                # %101
  | (0[bB][01]+)            # 0b101
  | ('(?:\\.|.)')           # 'c'
  | ([A-Za-z_][A-Za-z0-9_]*) # label
  | (.)                     # opérateur / autre
""", re.X)


def tokenize_expr(expr, labels, strict=True):
    """Traduit une expression assembleur en expression Python évaluable.
    strict=False (passe 1) : label indéfini → 0 (placeholder, référence
    avant) ; strict=True (passe 2) : erreur."""
    out = []
    for m in TOKEN_RE.finditer(expr):
        if m.group(1):
            out.append(str(int(m.group(1)[1:], 16)))
        elif m.group(2):
            out.append(m.group(2))
        elif m.group(3):
            out.append(str(int(m.group(3)[1:], 2)))
        elif m.group(4):
            out.append(m.group(4))
        elif m.group(5):
            # littéral caractère 'c' : group(5) = 'c' (3 caractères avec
            # les guillemets) → prendre le caractère ENTRE les guillemets
            lit = m.group(5)[1:-1]
            if lit.startswith('\\') and len(lit) == 2:
                # echappements simples : '\n' '\t' '\0'
                esc = {'n': chr(10), 't': chr(9), '0': chr(0)}
                lit = esc.get(lit[1], lit[1])
            out.append(str(ord(lit[0])))
        elif m.group(6):
            name = m.group(6).lower()
            if name in labels:
                out.append(str(labels[name]))
            elif strict:
                raise AsmError(f"label indéfini : {m.group(6)}")
            else:
                out.append('0')
        else:
            out.append(m.group(7))
    return ''.join(out)


def eval_expr(expr, labels, strict=True):
    py = tokenize_expr(expr, labels, strict)
    try:
        return int(eval(py, {'__builtins__': {}}, {}))
    except Exception as ex:
        raise AsmError(f"expression invalide « {expr} » : {ex}")


def split_operands(s):
    """Découpe les opérandes sur les virgules hors parenthèses/guillemets."""
    parts, depth, cur, instr = [], 0, '', False
    for ch in s:
        if ch == '"':
            instr = not instr
        if not instr:
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            elif ch == ',' and depth == 0:
                parts.append(cur)
                cur = ''
                continue
        cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts]


class Assembler:
    def __init__(self, source):
        self.lines = source.splitlines()
        self.labels = {}
        self.org = 0
        self.errors = []
        self.strict = True

    def define_label(self, name, value):
        """Définit un label/equ. Erreur si le nom existe déjà (collision
        label ↔ equ détectée en Z5 : une routine rx_ovf: écrasait
        l'equ rx_ovf du contrat memdump)."""
        key = name.lower()
        if key in self.labels:
            raise AsmError(f"label/equ redéfini : {name}")
        self.labels[key] = value

    def parse_line(self, raw, pass1, pc, out, listing):
        """Retourne le nouveau pc. out/listing remplis en passe 2."""
        line = raw.split(';')[0].rstrip()
        if not line.strip():
            return pc
        rest = line.strip()
        label = None
        # label avec deux-points : « nom: » ou « nom: instr ... »
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$', rest)
        if m:
            label, rest = m.group(1), m.group(2)
        else:
            # « nom equ expr »
            m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s+equ\s+(.*)$', rest, re.I)
            if m:
                if pass1:
                    self.define_label(m.group(1), 
                        eval_expr(m.group(2), self.labels, strict=False))
                return pc
            # label sans deux-points : 1er token hors mnémoniques/directives
            m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s+(.*)$', rest)
            if m and m.group(1).lower() not in MNEMONICS and \
                    m.group(1).lower() not in ('org', 'db', 'defb', 'end', 'equ'):
                label, rest = m.group(1), m.group(2)
        if label and pass1:
            self.define_label(label, pc)
        rest = rest.strip()
        if not rest:
            return pc

        parts = rest.split(None, 1)
        mnem = parts[0].lower()
        ops = split_operands(parts[1]) if len(parts) > 1 else []

        if mnem == 'org':
            return eval_expr(ops[0], self.labels, strict=self.strict)
        if mnem == 'end':
            return pc
        if mnem in ('db', 'defb'):
            data = self.eval_db(ops)
            if not pass1:
                out.extend(data)
                listing.append((pc, bytes(data), raw.strip()))
            return pc + len(data)

        handler = MNEMONICS.get(mnem)
        if handler is None:
            raise AsmError(f"mnémonique inconnu : {mnem}")
        self.cur_pc = pc
        data = handler(self, ops, pc)
        if not pass1:
            out.extend(data)
            listing.append((pc, bytes(data), raw.strip()))
        return pc + len(data)

    def eval_db(self, ops):
        data = []
        for op in ops:
            op = op.strip()
            if op.startswith('"') and op.endswith('"'):
                data.extend(op[1:-1].encode('latin1'))
            else:
                v = eval_expr(op, self.labels)
                if not 0 <= v <= 0xFF:
                    raise AsmError(f"db hors octet : {op}")
                data.append(v)
        return data

    def expr(self, op):
        # « $ » seul = pc courant (ex. jr $)
        op = re.sub(r'\$(?![0-9A-Fa-f])', str(getattr(self, 'cur_pc', 0)), op)
        return eval_expr(op, self.labels, self.strict)

    # ---- handlers d'instructions ----
    def h_none(self, ops, pc, byte):
        if ops:
            raise AsmError("opérande inattendu")
        return [byte]

    def h_none2(self, ops, pc, b1, b2):
        if ops:
            raise AsmError("opérande inattendu")
        return [b1, b2]

    def h_im(self, ops, pc):
        """im 0/1/2 → ED 46/56/5E (Z5 : ISR frame IM 2)."""
        if len(ops) != 1:
            raise AsmError("im attend 1 opérande (0/1/2)")
        v = self.expr(ops[0])
        modes = {0: 0x46, 1: 0x56, 2: 0x5E}
        if v not in modes:
            raise AsmError(f"im {v} invalide (0/1/2)")
        return [0xED, modes[v]]

    def h_ld(self, ops, pc):
        if len(ops) != 2:
            raise AsmError("ld attend 2 opérandes")
        d, s = ops[0].lower(), ops[1].lower()
        # formes spéciales (Z5, ISR IM 2) : ld i,a / ld r,a / ld a,i / ld a,r
        if d in ('i', 'r') and s == 'a':
            return [0xED, 0x47 if d == 'i' else 0x4F]
        if d == 'a' and s in ('i', 'r'):
            return [0xED, 0x57 if s == 'i' else 0x5F]
        # ld (nn),hl (0x22) / ld hl,(nn) (0x2A)
        if d.startswith('(') and d not in REG8 and \
                d not in ('(bc)', '(de)') and s == 'hl':
            v = self.expr(d[1:-1])
            return [0x22, v & 0xFF, (v >> 8) & 0xFF]
        if d == 'hl' and s.startswith('(') and \
                s not in ('(bc)', '(de)', '(hl)', '(sp)'):
            v = self.expr(s[1:-1])
            return [0x2A, v & 0xFF, (v >> 8) & 0xFF]
        # ld rr,nn (destination 16 bits → immédiat 16 bits)
        if d in REG16:
            v = self.expr(ops[1])
            return [0x01 | (REG16[d] << 4), v & 0xFF, (v >> 8) & 0xFF]
        # ld (bc)/(de),a
        if d in ('(bc)', '(de)'):
            if s != 'a':
                raise AsmError(f"ld {ops[0]},{ops[1]} non supporté")
            return [0x02 if d == '(bc)' else 0x12]
        # ld (nn),a
        if d.startswith('(') and d not in REG8:
            if s != 'a':
                raise AsmError(f"ld {ops[0]},{ops[1]} non supporté")
            v = self.expr(d[1:-1])
            return [0x32, v & 0xFF, (v >> 8) & 0xFF]
        # destination registre 8 bits (y compris (hl))
        if d in REG8:
            if s in REG8:
                if d == '(hl)' and s == '(hl)':
                    raise AsmError("ld (hl),(hl) invalide")
                return [0x40 | (REG8[d] << 3) | REG8[s]]
            if s.startswith('('):
                inner = s[1:-1]
                if inner in ('bc', 'de'):
                    if d != 'a':
                        raise AsmError(f"ld {ops[0]},{ops[1]} non supporté")
                    return [0x0A if inner == 'bc' else 0x1A]
                v = self.expr(inner)
                if d == 'a':
                    return [0x3A, v & 0xFF, (v >> 8) & 0xFF]
                raise AsmError(f"ld {ops[0]},{ops[1]} non supporté")
            v = self.expr(ops[1])          # immédiat 8 bits
            if not 0 <= v <= 0xFF:
                raise AsmError(f"immédiat hors octet : {ops[1]}")
            return [0x06 | (REG8[d] << 3), v & 0xFF]
        raise AsmError(f"ld {ops[0]},{ops[1]} non supporté")

    def h_incdec16(self, ops, pc, base):
        r = ops[0].lower()
        if r not in REG16:
            raise AsmError(f"registre 16 bits inconnu : {r}")
        return [base | (REG16[r] << 4)]

    def h_incdec8(self, ops, pc, base):
        r = ops[0].lower()
        if r not in REG8:
            raise AsmError(f"registre 8 bits inconnu : {r}")
        return [base | (REG8[r] << 3)]

    def h_alu(self, ops, pc, base_reg, base_imm):
        if len(ops) == 1:
            s = ops[0].lower()
            if s in REG8:
                return [base_reg | REG8[s]]
            v = self.expr(ops[0])
            return [base_imm, v & 0xFF]
        # forme « add a,r »
        if len(ops) == 2 and ops[0].lower() == 'a':
            s = ops[1].lower()
            if s in REG8:
                return [base_reg | REG8[s]]
            v = self.expr(ops[1])
            return [base_imm, v & 0xFF]
        raise AsmError("forme ALU non supportée")

    def h_jr(self, ops, pc):
        if len(ops) == 1:
            off = self.expr(ops[0]) - (pc + 2)
            if self.strict and not -128 <= off <= 127:
                raise AsmError(f"JR hors portée ({off})")
            return [0x18, off & 0xFF]
        cond = ops[0].lower()
        if cond not in ('nz', 'z', 'nc', 'c'):
            raise AsmError(f"condition JR inconnue : {cond}")
        off = self.expr(ops[1]) - (pc + 2)
        # contrôle de portée en passe 2 seulement : en passe 1 les
        # références avant valent 0 (placeholder) → offset factice.
        if self.strict and not -128 <= off <= 127:
            raise AsmError(f"JR hors portée ({off})")
        return [0x20 | (COND[cond] << 3), off & 0xFF]

    def h_jp(self, ops, pc):
        if len(ops) == 1:
            v = self.expr(ops[0])
            return [0xC3, v & 0xFF, (v >> 8) & 0xFF]
        cond = ops[0].lower()
        if cond not in COND:
            raise AsmError(f"condition JP inconnue : {cond}")
        v = self.expr(ops[1])
        return [0xC2 | (COND[cond] << 3), v & 0xFF, (v >> 8) & 0xFF]

    def h_call(self, ops, pc):
        if len(ops) == 1:
            v = self.expr(ops[0])
            return [0xCD, v & 0xFF, (v >> 8) & 0xFF]
        cond = ops[0].lower()
        if cond not in COND:
            raise AsmError(f"condition CALL inconnue : {cond}")
        v = self.expr(ops[1])
        return [0xC4 | (COND[cond] << 3), v & 0xFF, (v >> 8) & 0xFF]

    def h_ret(self, ops, pc):
        if not ops:
            return [0xC9]
        cond = ops[0].lower()
        if cond not in COND:
            raise AsmError(f"condition RET inconnue : {cond}")
        return [0xC0 | (COND[cond] << 3)]

    def h_djnz(self, ops, pc):
        off = self.expr(ops[0]) - (pc + 2)
        if self.strict and not -128 <= off <= 127:
            raise AsmError(f"DJNZ hors portée ({off})")
        return [0x10, off & 0xFF]

    def h_pushpop(self, ops, pc, base):
        r = ops[0].lower()
        if r not in REG16STK:
            raise AsmError(f"registre pile inconnu : {r}")
        return [base | (REG16STK[r] << 4)]

    def h_out(self, ops, pc):
        if len(ops) != 2:
            raise AsmError("out attend 2 opérandes")
        if ops[0].lower() == '(c)' and ops[1].lower() == 'a':
            return [0xED, 0x79]
        if ops[1].lower() == 'a':
            v = self.expr(ops[0][1:-1] if ops[0].startswith('(') else ops[0])
            return [0xD3, v & 0xFF]
        raise AsmError("out non supporté")

    def h_in(self, ops, pc):
        if len(ops) != 2 or ops[0].lower() != 'a':
            raise AsmError("in attend « in a,(...) »")
        if ops[1].lower() == '(c)':
            return [0xED, 0x78]
        v = self.expr(ops[1][1:-1] if ops[1].startswith('(') else ops[1])
        return [0xDB, v & 0xFF]

    def h_cbbb(self, ops, pc, base):
        """bit/set/res b,r."""
        if len(ops) != 2:
            raise AsmError("bit/set/res attendent 2 opérandes")
        b = self.expr(ops[0])
        r = ops[1].lower()
        if r not in REG8 or not 0 <= b <= 7:
            raise AsmError("bit/set/res : opérandes invalides")
        return [0xCB, base | (b << 3) | REG8[r]]

    def h_srl(self, ops, pc):
        if len(ops) != 1 or ops[0].lower() not in REG8:
            raise AsmError("srl attend un registre 8 bits")
        return [0xCB, 0x38 | REG8[ops[0].lower()]]


def _mk_none(byte):
    def h(self, ops, pc):
        return self.h_none(ops, pc, byte)
    return h


def _mk_incdec16(base):
    def h(self, ops, pc):
        return self.h_incdec16(ops, pc, base)
    return h


def _mk_incdec8(base):
    def h(self, ops, pc):
        return self.h_incdec8(ops, pc, base)
    return h


def _mk_alu(base_reg, base_imm):
    def h(self, ops, pc):
        return self.h_alu(ops, pc, base_reg, base_imm)
    return h


def _mk_pushpop(base):
    def h(self, ops, pc):
        return self.h_pushpop(ops, pc, base)
    return h


MNEMONICS = {
    'nop': _mk_none(0x00), 'di': _mk_none(0xF3), 'ei': _mk_none(0xFB),
    'halt': _mk_none(0x76),
    'im': Assembler.h_im,                       # Z5 : im 0/1/2 → ED 46/56/5E
    'reti': lambda self, ops, pc: self.h_none2(ops, pc, 0xED, 0x4D),
    'retn': lambda self, ops, pc: self.h_none2(ops, pc, 0xED, 0x45),
    'ld': Assembler.h_ld,
    'inc': None, 'dec': None,  # remplacés ci-dessous (forme 8/16 selon opérande)
    'add': _mk_alu(0x80, 0xC6), 'sub': _mk_alu(0x90, 0xD6),
    'and': _mk_alu(0xA0, 0xE6), 'or': _mk_alu(0xB0, 0xF6),
    'xor': _mk_alu(0xA8, 0xEE), 'cp': _mk_alu(0xB8, 0xFE),
    'jr': Assembler.h_jr, 'jp': Assembler.h_jp, 'call': Assembler.h_call,
    'ret': Assembler.h_ret, 'djnz': Assembler.h_djnz,
    'push': _mk_pushpop(0xC5), 'pop': _mk_pushpop(0xC1),  # PUSH=0xC5|rr<<4, POP=0xC1|rr<<4
    'out': Assembler.h_out, 'in': Assembler.h_in,
    'bit': lambda self, ops, pc: self.h_cbbb(ops, pc, 0x40),
    'set': lambda self, ops, pc: self.h_cbbb(ops, pc, 0xC0),
    'res': lambda self, ops, pc: self.h_cbbb(ops, pc, 0x80),
    'srl': Assembler.h_srl,
}


def _incdec(self, ops, pc, is_inc):
    r = ops[0].lower()
    if r in REG16:
        return self.h_incdec16(ops, pc, 0x03 if is_inc else 0x0B)
    if r in REG8:
        return self.h_incdec8(ops, pc, 0x04 if is_inc else 0x05)
    raise AsmError(f"registre inconnu : {r}")


def _mk_incdec(is_inc):
    def h(self, ops, pc):
        return _incdec(self, ops, pc, is_inc)
    return h


MNEMONICS['inc'] = _mk_incdec(True)
MNEMONICS['dec'] = _mk_incdec(False)


def assemble(source):
    asm = Assembler(source)
    # passe 1 : labels (références avant → placeholder 0)
    asm.strict = False
    pc = 0
    for raw in asm.lines:
        try:
            pc = asm.parse_line(raw, True, pc, None, None)
        except AsmError as ex:
            asm.errors.append(f"passe 1: {ex} (ligne: {raw.strip()})")
    if asm.errors:
        raise AsmError('\n'.join(asm.errors))
    # passe 2 : code (stricte)
    asm.strict = True
    out = []
    listing = []
    pc = 0
    for raw in asm.lines:
        pc = asm.parse_line(raw, False, pc, out, listing)
    return bytes(out), listing, asm.labels


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    src = args[0]
    out_path = None
    list_path = None
    i = 1
    while i < len(args):
        if args[i] == '-o' and i + 1 < len(args):
            out_path = args[i + 1]
            i += 2
        elif args[i] == '-l' and i + 1 < len(args):
            list_path = args[i + 1]
            i += 2
        else:
            i += 1
    with open(src) as f:
        source = f.read()
    try:
        code, listing, labels = assemble(source)
    except AsmError as ex:
        print(f"erreur d'assemblage : {ex}", file=sys.stderr)
        return 1
    if out_path:
        with open(out_path, 'wb') as f:
            f.write(code)
    if list_path:
        with open(list_path, 'w') as f:
            for addr, data, srcline in listing:
                f.write(f"{addr:04X}  {data.hex(' ').upper():<20} {srcline}\n")
    if not out_path:
        sys.stdout.write(code.hex(' '))
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main())
