#!/bin/bash
# run_dumps_z2.sh — exécute les scripts de dump Z2 (SPA-8913) avec aydump et
# archive les vecteurs dans resultats/z2/dumps/ (double export u16le brut +
# s16le filtré + reglog + sidecar JSON). Inclut la non-régression W2 :
# replay des 24 scripts Z1 avec ZOTSYNTH_SPA=1, le PCM brut doit être
# SHA256-identique à resultats/z2/dumps-z1-regen/.
# Usage : scripts/run_dumps_z2.sh
# Rejouabilité : relancer ce script produit des SHA256 identiques.

set -e
cd "$(dirname "$0")/.."

OUTDIR="resultats/z2/dumps"
NONREG="resultats/z2/dumps-nonreg"
REF="resultats/z2/dumps-z1-regen"
mkdir -p "$OUTDIR" "$NONREG"

export ZOTSYNTH_COMMIT="$(git rev-parse HEAD)"

# sha256 portable (macOS : shasum -a 256 ; Linux : sha256sum)
if command -v sha256sum >/dev/null 2>&1; then
    SHA() { sha256sum "$1" | cut -d' ' -f1; }
elif command -v shasum >/dev/null 2>&1; then
    SHA() { shasum -a 256 "$1" | cut -d' ' -f1; }
else
    echo "aucun outil SHA256 disponible"; exit 1
fi

echo "fork_commit=$ZOTSYNTH_COMMIT"
python3 scripts/gen_dump_scripts_z2.py > /dev/null

echo "--- dumps Z2 (mode SPA) ---"
for script in scripts/dumps-z2/*.txt; do
    ./aydump "$script" "$OUTDIR"
done

echo "--- non-régression W2 : replay des 24 scripts Z1 en mode SPA ---"
for script in scripts/dumps/*.txt; do
    ZOTSYNTH_SPA=1 ./aydump "$script" "$NONREG"
done

echo "--- comparaison SHA256 brut SPA vs référence Z1 régénérée ---"
fail=0
for ref in "$REF"/*.pcm; do
    base=$(basename "$ref")
    if [ ! -f "$NONREG/$base" ]; then
        echo "FAIL: $base manquant dans $NONREG"
        fail=1
        continue
    fi
    h1=$(SHA "$ref")
    h2=$(SHA "$NONREG/$base")
    if [ "$h1" != "$h2" ]; then
        echo "FAIL: $base diffère (ref=$h1 spa=$h2)"
        fail=1
    fi
done
n=$(ls "$REF"/*.pcm | wc -l | tr -d ' ')
if [ "$fail" -eq 0 ]; then
    echo "W2 OK : $n/$n PCM bruts SHA256-identiques (mode SPA vs Z1 régénéré)"
else
    echo "W2 ECHEC"
    exit 1
fi

echo "--- manifeste ---"
# Manifeste sur les charges utiles des vecteurs (.pcm/.reglog) — convention
# Z1 : les sidecars .json portent des métadonnées variables (date_utc,
# command) ; leurs champs SHA256 sont vérifiés par analyze_dumps_z2.py.
(cd "$OUTDIR" && for f in *.pcm *.reglog; do echo "$(SHA "$f")  $f"; done > SHA256SUMS.txt)
(cd "$NONREG" && for f in *.pcm; do echo "$(SHA "$f")  $f"; done > SHA256SUMS.txt)
echo "Dumps dans $OUTDIR et $NONREG"
ls "$OUTDIR"
