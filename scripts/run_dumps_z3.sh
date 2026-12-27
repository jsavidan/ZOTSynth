#!/bin/bash
# run_dumps_z3.sh — génère et exécute les vecteurs UART Z3, puis vérifie la
# non-régression X1/X2 : les dumps Z2 (8 vecteurs + 24 replays SPA) doivent
# rester SHA256-identiques après les modifications Z3 (ay.c/aydump.c).
# Usage : scripts/run_dumps_z3.sh

set -e
cd "$(dirname "$0")/.."

OUTDIR="resultats/z3/dumps"
mkdir -p "$OUTDIR"

export ZOTSYNTH_COMMIT="$(git rev-parse HEAD)"

# sha256 portable (macOS : shasum -a 256 ; Linux : sha256sum)
if command -v sha256sum >/dev/null 2>&1; then
    SHA() { sha256sum "$1" | cut -d' ' -f1; }
else
    SHA() { shasum -a 256 "$1" | cut -d' ' -f1; }
fi

echo "fork_commit=$ZOTSYNTH_COMMIT"
python3 scripts/gen_dump_scripts_z3.py > /dev/null

echo "--- vecteurs Z3 ---"
for script in scripts/dumps-z3/*.txt; do
    ./aydump "$script" "$OUTDIR"
done

echo "--- manifeste Z3 (payloads) ---"
(cd "$OUTDIR" && for f in *.pcm *.reglog *.txlog *.mid; do
    [ -e "$f" ] && echo "$(SHA "$f")  $f"
done > SHA256SUMS.txt)

echo "--- non-régression X1/X2 : dumps Z2 inchangés ---"
bash scripts/run_dumps_z2.sh > /dev/null
if git cat-file -e HEAD:resultats/z2/dumps/SHA256SUMS.txt 2>/dev/null; then
    git show HEAD:resultats/z2/dumps/SHA256SUMS.txt > /tmp/sums_z2_head.txt
    git show HEAD:resultats/z2/dumps-nonreg/SHA256SUMS.txt > /tmp/sums_z2nonreg_head.txt
    if diff -q /tmp/sums_z2_head.txt resultats/z2/dumps/SHA256SUMS.txt > /dev/null && \
       diff -q /tmp/sums_z2nonreg_head.txt resultats/z2/dumps-nonreg/SHA256SUMS.txt > /dev/null; then
        echo "X1/X2 OK : manifestes Z2 identiques à HEAD (8 vecteurs + 24 replays)"
    else
        echo "X1/X2 ECHEC : les dumps Z2 ont changé !"
        diff /tmp/sums_z2_head.txt resultats/z2/dumps/SHA256SUMS.txt | head
        exit 1
    fi
else
    echo "INFO : manifestes Z2 non suivis dans git HEAD, comparaison ignorée"
fi

echo "Dumps dans $OUTDIR"
ls "$OUTDIR"
