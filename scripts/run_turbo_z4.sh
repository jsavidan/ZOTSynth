#!/bin/bash
# run_turbo_z4.sh — passe turbo Z4 (spec §6ter, scope arbitré « les deux ») :
#   A. replay des traces stim @ 3,5 MHz puis @ 56 MHz (CPU parkée)
#      -> resultats/z4/replay/ et resultats/z4/replay-turbo/
#   B. re-exécution de tous les vecteurs @ 56 MHz
#      -> resultats/z4/turbo/ (24 Z1 + 3 z3b + 5 UART Z3 + 8 SPA Z2)
#   C. non-régression T1 : manifestes Z1/Z2/Z3/z3b identiques à HEAD
#   D. analyse (scripts/analyze_turbo_z4.py)
# Usage : scripts/run_turbo_z4.sh

set -e
cd "$(dirname "$0")/.."

if command -v sha256sum >/dev/null 2>&1; then
    SHA() { sha256sum "$1" | cut -d' ' -f1; }
else
    SHA() { shasum -a 256 "$1" | cut -d' ' -f1; }
fi

export ZOTSYNTH_COMMIT="$(git rev-parse HEAD)"
TURBO_HZ=56000000

echo "fork_commit=$ZOTSYNTH_COMMIT"

echo "=== A. replay des traces stim ==="
python3 scripts/gen_replay_scripts_z4.py
mkdir -p resultats/z4/replay resultats/z4/replay-turbo
for script in scripts/dumps-z4-replay/*.txt; do
    ./aydump "$script" resultats/z4/replay > /dev/null
    ZOTSYNTH_CPU_HZ=$TURBO_HZ ./aydump "$script" resultats/z4/replay-turbo > /dev/null
done
# manifestes sur les payloads (.pcm/.txlog/.mid) — convention Z2/Z3/z3b :
# les sidecars .json portent date_utc/command variables ; leurs champs
# SHA256 sont vérifiés par analyze_turbo_z4.py.
(cd resultats/z4/replay && for f in *.pcm; do echo "$(SHA "$f")  $f"; done > SHA256SUMS.txt)
(cd resultats/z4/replay-turbo && for f in *.pcm; do echo "$(SHA "$f")  $f"; done > SHA256SUMS.txt)
echo "OK replay : $(ls resultats/z4/replay/*.pcm | wc -l | tr -d ' ') vecteurs x2 horloges"

echo "=== B. re-exécution @ $TURBO_HZ Hz ==="
mkdir -p resultats/z4/turbo
for script in scripts/dumps/*.txt scripts/dumps-t1t3/*.txt \
              scripts/dumps-z3/*.txt scripts/dumps-z2/*.txt; do
    ZOTSYNTH_CPU_HZ=$TURBO_HZ ./aydump "$script" resultats/z4/turbo > /dev/null
done
(cd resultats/z4/turbo && for f in *.pcm *.txlog *.mid; do
    [ -e "$f" ] && echo "$(SHA "$f")  $f"
done > SHA256SUMS.txt)
echo "OK turbo : $(ls resultats/z4/turbo/*.pcm | wc -l | tr -d ' ') vecteurs"

echo "=== C. non-régression T1 (défaut 3,5 MHz inchangé) ==="
bash scripts/run_dumps_z2.sh > /dev/null 2>&1
bash scripts/run_dumps_z3.sh > /dev/null 2>&1
bash scripts/run_stim_t1t3.sh > /dev/null 2>&1
ok=1
for m in resultats/z2/dumps/SHA256SUMS.txt \
         resultats/z2/dumps-nonreg/SHA256SUMS.txt \
         resultats/z3/dumps/SHA256SUMS.txt \
         resultats/z2/dumps-z1-regen/stim/SHA256SUMS.txt \
         resultats/z3b/dumps/SHA256SUMS.txt; do
    if git cat-file -e "HEAD:$m" 2>/dev/null; then
        if ! git show "HEAD:$m" | diff -q - "$m" > /dev/null; then
            echo "FAIL T1 : $m a changé"
            ok=0
        fi
    fi
done
[ "$ok" -eq 1 ] && echo "OK T1 : manifestes Z1/Z2/Z3/z3b identiques à HEAD"

echo "=== D. analyse ==="
python3 scripts/analyze_turbo_z4.py
