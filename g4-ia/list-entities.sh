#!/usr/bin/env bash
set -euo pipefail

source "$(dirname -- "${BASH_SOURCE[0]}")/script-config.sh"

if [[ $# -lt 1 || $# -gt 3 || -z $1 ]]; then
  echo "Uso: $0 <tipo> [tenant] [url-broker]" >&2
  exit 2
fi

entity_type=$1
tenant=${2:-${BROKER_TENANT:-}}
broker_url=${3:-${BROKER_URI:-}}
if [[ -z $tenant || -z $broker_url ]]; then
  echo "Informe tenant e broker ou configure BROKER_TENANT e BROKER_URI no .env." >&2
  exit 2
fi

exec python3 - "$entity_type" "$tenant" "${broker_url%/}" <<'PY'
import json
import subprocess
import sys
from urllib.parse import urlencode

entity_type, tenant, broker_url = sys.argv[1:]
limit = 100
entities = []

try:
    while True:
        query = urlencode({
            "type": entity_type,
            "local": "true",
            "limit": limit,
            "offset": len(entities),
        })
        response = subprocess.check_output([
            "curl", "--silent", "--show-error", "--fail", "--max-time", "30",
            "-H", "Accept: application/ld+json",
            "-H", 'Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"',
            "-H", f"NGSILD-Tenant: {tenant}",
            "--", f"{broker_url}/ngsi-ld/v1/entities?{query}",
        ])
        page = json.loads(response)
        if not isinstance(page, list):
            sys.exit("Resposta inválida do broker: esperava uma lista de entidades.")
        entities.extend(page)
        if len(page) < limit:
            break
except subprocess.CalledProcessError as error:
    sys.exit(error.returncode)
except ValueError as error:
    sys.exit(f"Resposta inválida do broker: {error}")

print(json.dumps(entities, ensure_ascii=False, indent=2))
PY
