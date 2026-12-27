#!/bin/bash
# run_dumps.sh — exécute tous les scripts de dump Z1 avec aydump et archive
# les vecteurs dans resultats/z1/dumps/ (u16le + sidecar JSON obligatoire).
# Usage : scripts/run_dumps.sh [outdir]   (défaut : resultats/z1/dumps)
# Rejouabilité (V6) : relancer ce script produit des SHA256 identiques.

set -e
cd "$(dirname "$0")/.."

OUTDIR="${1:-resultats/z1/dumps}"
mkdir -p "$OUTDIR"

export ZOTSYNTH_COMMIT="$(git rev-parse HEAD)"

echo "fork_commit=$ZOTSYNTH_COMMIT"
python3 scripts/gen_dump_scripts.py > /dev/null

for script in scripts/dumps/*.txt; do
    ./aydump "$script" "$OUTDIR"
done

echo "---"
echo "Dumps dans $OUTDIR :"
ls -la "$OUTDIR"
