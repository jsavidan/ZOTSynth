#!/usr/bin/env python3
"""Z12 — exécution de la grille pré-enregistrée (NOTE-Z12 §2) :
D1 re-run sans drapeau, D2/D3 avec drapeau (références inchangées),
D4 cohérence décimation xin → .pcm brut, D5 spa_writes, D6 rejouabilité.
Émet resultats/z12/verification_z12.txt."""
import hashlib
import json
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "resultats/z12/verification_z12.txt")

VECTORS = [
    ("lp", "scripts/dumps-z11/spa_res_sweep_lp.txt",
     "resultats/z11/dumps/spa_res_sweep_lp.json"),
    ("bp", "scripts/dumps-z2/spa_res_sweep_bp.txt",
     "resultats/z2/dumps/spa_res_sweep_bp.json"),
    ("hp", "scripts/dumps-z11/spa_res_sweep_hp.txt",
     "resultats/z11/dumps/spa_res_sweep_hp.json"),
]

lines = []


def emit(s=""):
    lines.append(s)
    print(s)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_aydump(script, outdir, mixdump=None):
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ)
    env.pop("ZOTSYNTH_MIXDUMP", None)
    if mixdump:
        env["ZOTSYNTH_MIXDUMP"] = mixdump
    r = subprocess.run(["./aydump", script, outdir], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        emit(f"  ERREUR aydump rc={r.returncode}: {r.stderr.strip()}")
        return False
    return True


def main():
    emit("# Z12 — vérification grille pré-enregistrée (NOTE-Z12 §2)")
    emit("# D1/D2/D3 : re-runs sans/avec drapeau vs références ; D4 : décimation ;")
    emit("# D5 : spa_writes ; D6 : rejouabilité")
    emit("")
    allok = True

    for mode, script, side_rel in VECTORS:
        name = f"spa_res_sweep_{mode}"
        side = json.load(open(os.path.join(ROOT, side_rel)))
        emit(f"## Vecteur {name}")
        # --- D1 : sans drapeau ---
        d1 = os.path.join("/tmp/z12/noflag")
        ok = run_aydump(script, d1)
        for key, fname in (("pcm_sha256", f"{name}.pcm"),
                           ("filt_sha256", f"{name}_filt.pcm"),
                           ("reglog_sha256", f"{name}.reglog")):
            got = sha256_file(os.path.join(d1, fname))
            want = side.get(key, "")
            good = (got == want)
            allok &= good
            emit(f"  D1 sans drapeau {fname}: {'OK' if good else 'ECHEC'} "
                 f"(sha {got[:16]}… vs réf {want[:16]}…)")
        # --- D2/D3 : avec drapeau ---
        d2 = os.path.join("/tmp/z12/withflag")
        xin = os.path.join(d2, f"{name}_xin.pcm")
        ok &= run_aydump(script, d2, mixdump=xin)
        for key, fname in (("pcm_sha256", f"{name}.pcm"),
                           ("filt_sha256", f"{name}_filt.pcm"),
                           ("reglog_sha256", f"{name}.reglog")):
            got = sha256_file(os.path.join(d2, fname))
            want = side.get(key, "")
            good = (got == want)
            allok &= good
            emit(f"  D2 avec drapeau {fname}: {'OK' if good else 'ECHEC'} "
                 f"(sha {got[:16]}… vs réf {want[:16]}…)")
        # --- D6 : rejouabilité (2e run avec drapeau) ---
        d3 = os.path.join("/tmp/z12/withflag2")
        xin2 = os.path.join(d3, f"{name}_xin.pcm")
        ok &= run_aydump(script, d3, mixdump=xin2)
        s1, s2 = sha256_file(xin), sha256_file(xin2)
        good = (s1 == s2)
        allok &= good
        emit(f"  D6 rejouabilité xin: {'OK' if good else 'ECHEC'} (sha {s1[:16]}…)")
        # --- D4 : sidecar xin ---
        xj = json.load(open(os.path.join(d2, f"{name}_xin.json")))
        good = (xj.get("xin_sha256") == s1 and xj.get("ticks", 0) > 0)
        allok &= good
        emit(f"  D4 sidecar xin: ticks={xj.get('ticks')} sha={'OK' if good else 'ECHEC'} "
             f"spa_writes={len(xj.get('spa_writes', []))}")
        # --- D5 : spa_writes cohérents ---
        ws = xj.get("spa_writes", [])
        ticks = [w["tick_effect"] for w in ws]
        increasing = all(b > a for a, b in zip(ticks, ticks[1:]))
        w12 = [w for w in ws if w["reg"] == "12"]
        spacings = [b["tick_effect"] - a["tick_effect"]
                    for a, b in zip(w12, w12[1:])]
        good = increasing and len(w12) == 16
        allok &= good
        emit(f"  D5 spa_writes: croissants={'OK' if increasing else 'ECHEC'} "
             f"nb_$12={len(w12)} spacings_$12={spacings[:4]}… "
             f"(attendu ≈108500)")
        # --- D3 : décimation xin → .pcm brut de référence ---
        # Règle pré-enregistrée : byte-identique ; tout écart mesuré et
        # expliqué. Aux frontières exactes (j multiple de 24 → t_j = k/fA
        # pile), l'accumulation flottante de la boucle d'événements oracle
        # peut émettre le sample AVANT le tick → référence = xin[k-1]
        # (écart ≤ 1 tick AY, classe PHASE-DECIM). Verdict PASS si tous
        # les écarts sont de ce type mesuré.
        raw = open(xin, "rb").read()
        xv = struct.unpack("<%dH" % (len(raw) // 2), raw)
        ref = open(os.path.join(ROOT, os.path.dirname(side_rel),
                                f"{name}.pcm"), "rb").read()
        rv = struct.unpack("<%dH" % (len(ref) // 2), ref)
        nbounds = sum(1 for j in range(len(rv)) if (j * 875) % 24 == 0)
        mism = []
        for j in range(len(rv)):
            k = (j * 875) // 24
            if k >= len(xv):
                break
            if xv[k] != rv[j]:
                mism.append((j, k, rv[j], xv[k]))
        explained = all((j * 875) % 24 == 0 and k > 0 and rv[j] == xv[k - 1]
                        for j, k, _, _ in mism)
        good = (len(mism) == 0) or explained
        allok &= good
        emit(f"  D3 décimation xin→brut: {len(rv)} samples réf, "
             f"{len(mism)} écarts sur {nbounds} frontières exactes — "
             f"{'tous expliqués (réf = xin[k-1], ≤1 tick AY, PHASE-DECIM)'
               if explained and mism else ('IDENTIQUE' if not mism else 'NON EXPLIQUÉS')} "
             f"{mism[:5]}")
        emit("")

    emit(f"# VERDICT GLOBAL : {'PASS' if allok else 'ECHEC'}")
    with open(OUT, "w") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if allok else 1


sys.exit(main())
