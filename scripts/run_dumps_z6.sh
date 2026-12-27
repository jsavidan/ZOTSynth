#!/bin/bash
# run_dumps_z6.sh — runner Z6 : pilote instrument v3 (durcissement).
# Exécute les 5 vecteurs scripts/dumps-z6/ dans resultats/z6/dumps/,
# manifeste SHA256 payloads uniquement, non-régression T1 (manifestes
# Z1-Z5 vs HEAD), puis analyse de la grille.
set -e
cd "$(dirname "$0")/.."

OUT=resultats/z6/dumps
mkdir -p "$OUT"

export ZOTSYNTH_COMMIT="$(git rev-parse HEAD)"

echo "=== A. régénération des scripts (gen_dump_scripts_z6.py) ==="
python3 scripts/gen_dump_scripts_z6.py

echo "=== B. exécution des vecteurs Z6 ==="
for s in scripts/dumps-z6/*.txt; do
    echo "--- $s"
    ./aydump "$s" "$OUT"
done

echo "=== C. manifeste SHA256 (payloads uniquement) ==="
(cd "$OUT" && for f in *.pcm *.mid *.txlog *.reglog *.mem; do
    [ -e "$f" ] && echo "$(shasum -a 256 "$f" | cut -d' ' -f1)  $f"
done > SHA256SUMS.txt)
wc -l < "$OUT/SHA256SUMS.txt" | xargs echo "payloads manifestés:"

echo "=== D. non-régression T1 (manifestes Z1-Z5 vs HEAD) ==="
ok=1
for m in $(git ls-files 'resultats/z*/SHA256SUMS.txt' 'resultats/z*/*/SHA256SUMS.txt'); do
    case "$m" in
        resultats/z6/*) continue;;
    esac
    if git cat-file -e "HEAD:$m" 2>/dev/null; then
        if ! git show "HEAD:$m" | diff -q - "$m" > /dev/null 2>&1; then
            echo "FAIL T1 : $m a changé"
            ok=0
        fi
    fi
done
[ "$ok" -eq 1 ] && echo "OK T1 : manifestes Z1-Z5 identiques à HEAD"

echo "=== E. comptage budget (count_loop_cycles_z6.py) ==="
python3 scripts/count_loop_cycles_z6.py

echo "=== F. analyse (grille T1-T8) ==="
python3 scripts/analyze_dumps_z6.py
