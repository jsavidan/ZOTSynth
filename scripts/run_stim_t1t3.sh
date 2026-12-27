#!/bin/bash
# run_stim_t1t3.sh — livrables stimulus T1-T3 pour MNS/S1b (demande INBOX
# 2026-12-27-demande-stimulus-t1-t3) :
#   partie 1 : trace de stimulus horodatée (<name>.stim.csv) pour chacun
#              des 24 dumps de resultats/z2/dumps-z1-regen/, déposée dans
#              resultats/z2/dumps-z1-regen/stim/ + manifeste SHA256.
#              Chaque replay vérifie que le PCM reste SHA256-identique à
#              la référence commitée (la trace est un observateur pur).
#   partie 2 : 3 dumps de transitions NC-1 (env_retrigger_course,
#              env_retrigger_hold, env_cont1_vs_cont0) dans
#              resultats/z3b/dumps/ avec traces stim + sidecars + manifeste,
#              puis analyse (scripts/analyze_stim_t1t3.py).
# Usage : scripts/run_stim_t1t3.sh

set -e
cd "$(dirname "$0")/.."

REF="resultats/z2/dumps-z1-regen"
STIMDIR="$REF/stim"
NEW="resultats/z3b/dumps"

if command -v sha256sum >/dev/null 2>&1; then
    SHA() { sha256sum "$1" | cut -d' ' -f1; }
else
    SHA() { shasum -a 256 "$1" | cut -d' ' -f1; }
fi

export ZOTSYNTH_COMMIT="$(git rev-parse HEAD)"
SCRATCH=$(mktemp -d)
trap 'rm -rf "$SCRATCH"' EXIT
mkdir -p "$STIMDIR" "$NEW"

echo "fork_commit=$ZOTSYNTH_COMMIT"

echo "--- partie 1 : traces de stimulus des 24 dumps Z1 régénérés ---"
fail=0
count=0
for script in scripts/dumps/*.txt; do
    name=$(basename "$script" .txt)
    ZOTSYNTH_STIM=1 ./aydump "$script" "$SCRATCH" > /dev/null
    h1=$(SHA "$SCRATCH/$name.pcm")
    h2=$(SHA "$REF/$name.pcm")
    if [ "$h1" != "$h2" ]; then
        echo "FAIL: PCM $name diffère de la référence commitée"
        fail=1
        continue
    fi
    cp "$SCRATCH/$name.stim.csv" "$STIMDIR/"
    count=$((count + 1))
done
if [ "$fail" -ne 0 ]; then
    echo "ECHEC partie 1"
    exit 1
fi
echo "OK : $count/24 PCM SHA256-identiques à la référence, traces copiées dans $STIMDIR"
(cd "$STIMDIR" && for f in *.stim.csv; do echo "$(SHA "$f")  $f"; done > SHA256SUMS.txt)

echo "--- partie 2 : 3 dumps de transitions NC-1 ---"
python3 scripts/gen_dump_scripts_t1t3.py > /dev/null
for script in scripts/dumps-t1t3/*.txt; do
    ./aydump "$script" "$NEW" > /dev/null
done
# manifeste sur les payloads (.pcm/.stim.csv) — convention Z2/Z3 : les
# sidecars .json portent des métadonnées variables (date_utc, command) ;
# leurs champs SHA256 sont vérifiés par analyze_stim_t1t3.py.
(cd "$NEW" && for f in *.pcm *.stim.csv; do echo "$(SHA "$f")  $f"; done > SHA256SUMS.txt)
echo "OK : 3 dumps dans $NEW (+ manifeste)"

echo "--- analyse ---"
python3 scripts/analyze_stim_t1t3.py
