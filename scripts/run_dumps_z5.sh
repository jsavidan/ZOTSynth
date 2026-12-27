#!/bin/bash
# run_dumps_z5.sh — runner Z5 : pilote instrument v2 (hybride polling
# serré + ISR frame, CMDFIFO). Exécute les 5 vecteurs scripts/dumps-z5/
# dans resultats/z5/dumps/, génère le manifeste SHA256 (payloads
# uniquement : .pcm/.mid/.txlog/.reglog/.mem — les sidecars .json
# portent date_utc/command variables, convention Z2/Z3/z3b/Z4), puis
# vérifie la non-régression T1 (manifestes Z1/Z2/Z3/z3b/Z4 identiques
# à HEAD).
set -e
cd "$(dirname "$0")/.."

OUT=resultats/z5/dumps
mkdir -p "$OUT"

export ZOTSYNTH_COMMIT="$(git rev-parse HEAD)"

echo "=== A. régénération des scripts (gen_dump_scripts_z5.py) ==="
python3 scripts/gen_dump_scripts_z5.py

echo "=== B. exécution des vecteurs Z5 ==="
for s in scripts/dumps-z5/*.txt; do
    echo "--- $s"
    ./aydump "$s" "$OUT"
done

echo "=== C. manifeste SHA256 (payloads uniquement) ==="
(cd "$OUT" && for f in *.pcm *.mid *.txlog *.reglog *.mem; do
    [ -e "$f" ] && echo "$(shasum -a 256 "$f" | cut -d' ' -f1)  $f"
done > SHA256SUMS.txt)
wc -l < "$OUT/SHA256SUMS.txt" | xargs echo "payloads manifestés:"

echo "=== D. non-régression T1 (manifestes Z1/Z2/Z3/z3b/Z4 vs HEAD) ==="
ok=1
for m in $(git ls-files 'resultats/z*/SHA256SUMS.txt' 'resultats/z*/*/SHA256SUMS.txt'); do
    case "$m" in
        resultats/z5/*) continue;;  # les manifests Z5 sont nouveaux
    esac
    if git cat-file -e "HEAD:$m" 2>/dev/null; then
        if ! git show "HEAD:$m" | diff -q - "$m" > /dev/null; then
            echo "FAIL T1 : $m a changé"
            ok=0
        fi
    fi
done
[ "$ok" -eq 1 ] && echo "OK T1 : manifestes Z1/Z2/Z3/z3b/Z4 identiques à HEAD"

echo "=== E. analyse (grille T1-T8) ==="
python3 scripts/analyze_dumps_z5.py
