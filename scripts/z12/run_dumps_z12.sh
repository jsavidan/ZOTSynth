#!/bin/bash
# Z12 — génération des dumps mix AY par tick (x_in) pour le rejouage T5 S2.
# Rejouable : bash scripts/z12/run_dumps_z12.sh [commit]
# Produces resultats/z12/dumps/<name>_xin.pcm (u16le, 1 valeur/tick AY)
# + <name>_xin.json (sidecar : conventions de phase, spa_writes à tick
# d'effet exact, SHA256). Le drapeau ZOTSYNTH_MIXDUMP est la SEULE
# activation ; sans lui aydump est bit-identique (prouvé NOTE-Z12 §3).
set -e
cd "$(dirname "$0")/../.."
COMMIT="${1:-$(git rev-parse --short HEAD)}"
OUT=resultats/z12/dumps
TMP=$(mktemp -d /tmp/z12_dumps.XXXXXX)
mkdir -p "$OUT"

for v in "scripts/dumps-z11/spa_res_sweep_lp.txt" \
         "scripts/dumps-z2/spa_res_sweep_bp.txt" \
         "scripts/dumps-z11/spa_res_sweep_hp.txt"; do
  name=$(grep -m1 '^name ' "$v" | awk '{print $2}')
  echo "== $name"
  ZOTSYNTH_COMMIT="$COMMIT" ZOTSYNTH_MIXDUMP="$TMP/${name}_xin.pcm" \
    ./aydump "$v" "$TMP" >/dev/null
  cp "$TMP/${name}_xin.pcm" "$OUT/"
  cp "$TMP/${name}_xin.json" "$OUT/"
done
rm -rf "$TMP"

# Manifeste SHA256 sur les payloads uniquement (jamais les sidecars JSON).
(cd "$OUT" && shasum -a 256 *_xin.pcm > SHA256SUMS.txt)
echo "Manifeste : $OUT/SHA256SUMS.txt"
cat "$OUT/SHA256SUMS.txt"
