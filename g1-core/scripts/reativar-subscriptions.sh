#!/usr/bin/env bash
# Reativa subscriptions QL do G1 que o Orion pausou (ex.: CrateDB fora fez o QuantumLeap falhar).
# Subscriptions de outros grupos no core compartilhado ficam de fora.
set -euo pipefail

NATAL="${NATAL:-http://localhost:1026}"
METRO="${METRO:-http://localhost:1027}"

for entry in "natal $NATAL" "parnamirim $METRO" "saogoncalo $METRO" "macaiba $METRO" "extremoz $METRO"; do
  read -r tenant base <<<"$entry"
  if ! subs=$(curl -sf -H "NGSILD-Tenant: $tenant" "$base/ngsi-ld/v1/subscriptions?limit=1000"); then
    echo "ERRO: Orion $tenant ($base) não respondeu" >&2
    exit 1
  fi
  while read -r id status; do
    [ -n "$id" ] || continue
    if [ "$status" = active ]; then
      echo "ok: $tenant $id active"
      continue
    fi
    curl -sf -X PATCH -H "NGSILD-Tenant: $tenant" -H 'Content-Type: application/json' \
      "$base/ngsi-ld/v1/subscriptions/$id" -d '{"isActive": true}' >/dev/null
    novo=$(curl -sf -H "NGSILD-Tenant: $tenant" "$base/ngsi-ld/v1/subscriptions/$id" \
      | python3 -c 'import json,sys;print(json.load(sys.stdin).get("status"))')
    echo "reativada: $tenant $id -> $novo"
  done < <(echo "$subs" | python3 -c 'import json,sys;[print(s["id"], s.get("status")) for s in json.load(sys.stdin) if s["id"].startswith("urn:ngsi-ld:Subscription:QL:")]')
done
