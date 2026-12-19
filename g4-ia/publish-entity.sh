#!/usr/bin/env bash
set -euo pipefail

source "$(dirname -- "${BASH_SOURCE[0]}")/script-config.sh"

if [[ $# -lt 1 || $# -gt 3 || -z ${!#} ]]; then
  echo "Uso: $0 [url-broker] [tenant] <entidade-json>" >&2
  exit 2
fi

entity_json=${!#}
broker_url=${BROKER_URI:-}
tenant=${BROKER_TENANT:-}
if [[ $# -ge 2 ]]; then
  broker_url=${1:-$broker_url}
fi
if [[ $# -eq 3 ]]; then
  tenant=${2:-$tenant}
fi
if [[ -z $broker_url || -z $tenant ]]; then
  echo "Informe broker e tenant ou configure BROKER_URI e BROKER_TENANT no .env." >&2
  exit 2
fi
broker_url=${broker_url%/}

payload=$(python3 - "$entity_json" <<'PY'
import json
import sys

try:
    entity = json.loads(sys.argv[1])
except json.JSONDecodeError as error:
    sys.exit(f"JSON da entidade inválido: {error}")

if not isinstance(entity, dict) or not all(
    isinstance(entity.get(field), str) and entity[field].strip()
    for field in ("id", "type")
):
    sys.exit("Informe uma entidade JSON com id e type.")

entity.setdefault("@context", "http://g1-context/context.jsonld")
print(json.dumps(entity))
PY
)

exec curl --silent --show-error --fail-with-body --max-time 30 -i \
  -H 'Content-Type: application/ld+json' \
  -H "NGSILD-Tenant: $tenant" \
  --data "$payload" \
  -- "${broker_url}/ngsi-ld/v1/entities"
