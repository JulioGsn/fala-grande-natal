#!/usr/bin/env bash
set -euo pipefail

source "$(dirname -- "${BASH_SOURCE[0]}")/script-config.sh"

if [[ $# -gt 3 ]]; then
  echo "Uso: $0 [url-broker] [tenant] [url-endpoint]" >&2
  exit 2
fi

broker_url=${1:-${BROKER_URI:-}}
tenant=${2:-${BROKER_TENANT:-}}
endpoint_url=${3:-${AI_WEBHOOK_URI:-}}
if [[ -z $broker_url || -z $tenant || -z $endpoint_url ]]; then
  echo "Informe broker, tenant e endpoint ou configure BROKER_URI, BROKER_TENANT e AI_WEBHOOK_URI no .env." >&2
  exit 2
fi
broker_url=${broker_url%/}

exec python3 - "$broker_url" "$tenant" "$endpoint_url" <<'PY'
import json
import subprocess
import sys

broker_url, tenant, endpoint_url = sys.argv[1:]
limit = 100
offset = 0
matches = []

try:
    while True:
        response = subprocess.check_output([
            "curl", "--silent", "--show-error", "--fail", "--max-time", "30",
            "-H", "Accept: application/json",
            "-H", f"NGSILD-Tenant: {tenant}",
            "--", f"{broker_url}/ngsi-ld/v1/subscriptions?limit={limit}&offset={offset}",
        ])
        subscriptions = json.loads(response)
        if not isinstance(subscriptions, list):
            raise ValueError("O broker não retornou uma lista de inscrições.")

        for subscription in subscriptions:
            endpoint = subscription.get("notification", {}).get("endpoint", {})
            if endpoint.get("uri") == endpoint_url:
                matches.append(subscription)

        if len(subscriptions) < limit:
            break
        offset += limit
except subprocess.CalledProcessError as error:
    sys.exit(error.returncode)
except (ValueError, AttributeError) as error:
    sys.exit(f"Resposta inválida do broker: {error}")

print(json.dumps(matches, ensure_ascii=False, indent=2))
PY
