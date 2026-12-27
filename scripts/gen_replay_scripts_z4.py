#!/usr/bin/env python3
"""gen_replay_scripts_z4.py — génère les scripts de replay de traces stim
(Z4, scope arbitrée « les deux ») pour les vecteurs qui ont une trace :
  - 24 dumps T1-T3 : traces dans resultats/z2/dumps-z1-regen/stim/
  - 3 transitions NC-1 : traces dans resultats/z3b/dumps/

Pour chaque vecteur, lit le sidecar de référence (duration_ms, fa, fs) et
émet un script `replay <trace>` (pas de hex : CPU parkée, la trace pilote
l'AY). Sortie : scripts/dumps-z4-replay/<name>.txt.
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "dumps-z4-replay")

SOURCES = [
    # (dir références, dir traces, préfixe relatif des traces)
    ("resultats/z2/dumps-z1-regen", "resultats/z2/dumps-z1-regen/stim"),
    ("resultats/z3b/dumps", "resultats/z3b/dumps"),
]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    n = 0
    for ref_dir, stim_dir in SOURCES:
        for fn in sorted(os.listdir(ref_dir)):
            if not fn.endswith(".json"):
                continue
            name = fn[:-5]
            stim = os.path.join(stim_dir, name + ".stim.csv")
            if not os.path.exists(stim):
                continue
            meta = json.load(open(os.path.join(ref_dir, fn)))
            lines = [
                f"# {name} — replay de la trace stim (Z4, CPU parkée)",
                f"# Référence : {ref_dir}/{name}.pcm",
                f"# Trace : {stim}",
                f"name {name}",
                f"desc replay stim de {name} (Z4)",
                "load 0x8000",
                f"duration_ms {meta['duration_ms']}",
                f"fa {meta['fa_hz']}",
                f"fs {meta['fs_hz']}",
            ]
            if meta.get("spa"):
                lines.append("spa 1")
            lines.append(f"replay {stim}")
            lines.append("")
            path = os.path.join(OUT_DIR, name + ".txt")
            with open(path, "w") as f:
                f.write("\n".join(lines))
            n += 1
    print(f"{n} scripts de replay écrits dans {OUT_DIR}")


if __name__ == "__main__":
    main()
