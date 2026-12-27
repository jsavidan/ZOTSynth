#!/usr/bin/env python3
"""analyse_dumps.py — vérifie les dumps PCM de référence Z1 (preuve mesurée).

Contrôles :
  A. Conformité sidecar (arbitrage Q4) : champs obligatoires présents,
     pcm_sha256 recalculé identique, samples cohérent avec la taille fichier.
  B. silence : PCM intégralement nul.
  C. Formes d'enveloppe (après transitoire de setup, 10 premiers échantillons
     sautés) : valeur finale tenue conforme aux règles canoniques spec §6
     (formes 0-3/9/15 → 0 ; 4-7/11/13 → 255 = DAC[31] ; 8/10/12/14 → non
     tenu), présence des extrêmes, sens de la course pour les one-shot.
     Le contrôle « formes 4-7 tenues à 255 » est le verdict Q1 prime
     mesurable dans le vecteur (le module VHDL tiendrait à 0).
  D. Tons fixes : fréquence estimée par comptage de transitions, comparée
     à fT = fA/(16·TP) (tolérance 2 %).
  E. Bruit : valeurs dans {0,255}, nombre de transitions dans des bornes
     statistiques lâches autour de fN/2.
  F. Balayage : fréquence par fenêtre de 5 ms croissante (première <
     dernière, inversions limitées).

Usage : python3 scripts/analyze_dumps.py [dumps_dir]   (défaut resultats/z1/dumps)
Code de sortie 0 si tous les contrôles passent, 1 sinon.
"""

import json
import hashlib
import struct
import sys
import os

DUMPS = sys.argv[1] if len(sys.argv) > 1 else "resultats/z1/dumps"
# fA/fs lus dans les sidecars de chaque dump (robuste aux réarbitrages,
# ex. ADR-HORLOGE fA 1773450 -> 1750000) ; valeurs de repli si absentes.
FA = None
FS = None
SETUP_SKIP = 10  # échantillons de transitoire de setup (écritures registres)

failures = []
checks = 0


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"FAIL: {msg}")


def load(name):
    global FA, FS
    with open(os.path.join(DUMPS, name + ".json")) as f:
        meta = json.load(f)
    with open(os.path.join(DUMPS, name + ".pcm"), "rb") as f:
        raw = f.read()
    samples = struct.unpack("<%dH" % (len(raw) // 2), raw)
    FA = meta.get("fa_hz", FA)
    FS = meta.get("fs_hz", FS)
    return meta, samples, raw


REQUIRED_FIELDS = ["name", "date_utc", "fa_hz", "fs_hz", "duration_ms",
                   "samples", "pcm_sha256", "script_file", "script_sha256",
                   "command", "fork_commit"]


def check_sidecar(name, meta, samples, raw):
    for field in REQUIRED_FIELDS:
        check(field in meta and meta[field] not in (None, ""),
              f"{name}: sidecar champ manquant « {field} »")
    digest = hashlib.sha256(raw).hexdigest()
    check(digest == meta.get("pcm_sha256"),
          f"{name}: pcm_sha256 sidecar != recalculé")
    check(meta.get("samples") == len(samples),
          f"{name}: samples sidecar ({meta.get('samples')}) != fichier ({len(samples)})")
    check(meta.get("fa_hz", 0) > 0, f"{name}: fa_hz manquant/invalide")
    check(meta.get("fs_hz", 0) > 0, f"{name}: fs_hz manquant/invalide")


def held_value(samples, tail=100):
    """Valeur tenue en fin de dump (tous identiques sur les `tail` derniers)
    ou None si le signal varie encore."""
    tail_samples = samples[-tail:]
    if all(s == tail_samples[0] for s in tail_samples):
        return tail_samples[0]
    return None


def main():
    names = sorted(f[:-5] for f in os.listdir(DUMPS) if f.endswith(".json"))
    print(f"Analyse de {len(names)} dumps dans {DUMPS}")

    # --- A. sidecars ---
    for name in names:
        meta, samples, raw = load(name)
        check_sidecar(name, meta, samples, raw)
    print(f"A. Sidecars : {checks} contrôles")

    # --- B. silence ---
    meta, samples, raw = load("silence")
    check(all(s == 0 for s in samples), "silence: PCM non nul")
    print("B. Silence : OK" if not failures else "B. Silence : FAIL")

    # --- C. formes d'enveloppe ---
    # valeur tenue attendue (None = signal qui varie encore)
    expected_hold = {}
    for s in range(16):
        if s in (0, 1, 2, 3, 9, 15):
            expected_hold[s] = 0
        elif s in (4, 5, 6, 7, 11, 13):
            expected_hold[s] = 255      # DAC[31] — verdict Q1 prime pour 4-7
        else:
            expected_hold[s] = None      # 8, 10, 12, 14 : cours libres/triangles
    for s in range(16):
        name = f"env_shape_{s:02d}"
        meta, samples, raw = load(name)
        body = samples[SETUP_SKIP:]
        check(min(body) == 0 and max(body) == 255,
              f"{name}: extrêmes 0/255 absents (min={min(body)}, max={max(body)})")
        hv = held_value(body)
        want = expected_hold[s]
        if want is None:
            check(hv is None, f"{name}: signal tenu ({hv}) alors que cours libre attendu")
        else:
            check(hv == want, f"{name}: valeur tenue {hv} != attendue {want}")
        # sens de course pour les one-shot montants/descendants
        if s in (0, 1, 2, 3, 9):
            first = next(x for x in body if x == 255)
            check(body.index(255) < len(body) // 2,
                  f"{name}: course descendante attendue dès le début")
        if s in (4, 5, 6, 7, 13):
            check(body[0] < 255 and max(body) == 255,
                  f"{name}: course montante attendue")
    # verdict Q1 prime explicite
    for s in (4, 5, 6, 7):
        meta, samples, raw = load(f"env_shape_{s:02d}")
        hv = held_value(samples[SETUP_SKIP:])
        check(hv == 255,
              f"Q1 PRIME forme {s}: tenue à 255 (niveau final) — le module VHDL tiendrait à 0")
    print("C. Formes d'enveloppe : vérifiées (dont verdict Q1 prime formes 4-7)")

    # --- D. tons fixes ---
    # Estimateur par intervalles entre fronts montants : robuste aux basses
    # fréquences (le comptage de transitions sur fenêtre courte est quantifié).
    for tp, dur_ms in [(8, 20), (64, 50), (253, 100), (1000, 200), (4095, 400)]:
        name = f"tone_tp{tp:04d}"
        meta, samples, raw = load(name)
        body = samples[SETUP_SKIP:]
        edges = [i for i in range(1, len(body))
                 if body[i] > 127 and body[i - 1] <= 127]
        check(len(edges) >= 3, f"{name}: pas assez de fronts ({len(edges)})")
        if len(edges) >= 2:
            f_meas = (len(edges) - 1) / ((edges[-1] - edges[0]) / FS)
            f_want = FA / (16 * tp)
            err = abs(f_meas - f_want) / f_want
            check(err < 0.02,
                  f"{name}: f mesurée {f_meas:.1f} Hz vs fT attendu {f_want:.1f} Hz (err {err*100:.2f}%)")
            print(f"D. {name}: f mesurée {f_meas:.1f} Hz, attendu {f_want:.1f} Hz (err {err*100:.2f}%)")

    # --- E. bruit ---
    meta, samples, raw = load("noise_np16")
    body = samples[SETUP_SKIP:]
    check(all(s in (0, 255) for s in body), "noise_np16: valeurs hors {0,255}")
    transitions = sum(1 for i in range(1, len(body)) if body[i] != body[i - 1])
    shifts_expected = FA / (16 * 16) * (len(body) / FS)   # ≈ 692
    check(0.15 * shifts_expected < transitions < 0.85 * shifts_expected,
          f"noise_np16: transitions {transitions} hors bornes autour de {shifts_expected:.0f} décalages")
    print(f"E. noise_np16: {transitions} transitions pour ~{shifts_expected:.0f} décalages LFSR attendus")

    # --- F. balayage ---
    # Fréquence instantanée = inverse de l'intervalle entre fronts montants
    # consécutifs ; tendance croissante attendue (TP 2000 → 528).
    meta, samples, raw = load("tone_sweep")
    body = samples[SETUP_SKIP:]
    edges = [i for i in range(1, len(body))
             if body[i] > 127 and body[i - 1] <= 127]
    inst = [FS / (edges[i + 1] - edges[i]) for i in range(len(edges) - 1)]
    check(len(inst) >= 10, f"tone_sweep: pas assez de fronts ({len(edges)})")
    if inst:
        check(inst[-1] > inst[0] * 1.5,
              f"tone_sweep: fréquence finale {inst[-1]:.0f} Hz <= initiale {inst[0]:.0f} Hz")
        inversions = sum(1 for i in range(1, len(inst)) if inst[i] < inst[i - 1] * 0.9)
        check(inversions <= 2,
              f"tone_sweep: {inversions} inversions de tendance (max 2)")
        f_want_end = FA / (16 * 528)
        check(abs(inst[-1] - f_want_end) / f_want_end < 0.02,
              f"tone_sweep: f finale {inst[-1]:.1f} Hz vs attendue {f_want_end:.1f} Hz (TP=528)")
        print(f"F. tone_sweep: {inst[0]:.0f} Hz → {inst[-1]:.0f} Hz sur {len(inst)} intervalles "
              f"(attendu final {f_want_end:.0f} Hz)")

    # --- verdict ---
    print("---")
    print(f"Total: {checks} contrôles, {len(failures)} échecs")
    if failures:
        for f in failures:
            print(f"  ÉCHEC: {f}")
        sys.exit(1)
    print("TOUS LES CONTRÔLES PASSENT")


if __name__ == "__main__":
    main()
