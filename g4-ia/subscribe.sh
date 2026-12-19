#!/usr/bin/env bash
set -euo pipefail

source "$(dirname -- "${BASH_SOURCE[0]}")/script-config.sh"

if [[ $# -lt 1 || $# -gt 4 || -z $1 ]]; then
  echo "Uso: $0 <tipo> [tenant] [url-broker] [url-endpoint]" >&2
  exit 2
fi

entity_type=$1
tenant=${2:-${BROKER_TENANT:-}}
broker_url=${3:-${BROKER_URI:-}}
endpoint_url=${4:-${AI_WEBHOOK_URI:-}}
if [[ -z $tenant || -z $broker_url || -z $endpoint_url ]]; then
  echo "Informe tenant, broker e endpoint ou configure BROKER_TENANT, BROKER_URI e AI_WEBHOOK_URI no .env." >&2
  exit 2
fi
broker_url=${broker_url%/}

payload=$(python3 - "$entity_type" "$endpoint_url" <<'PY'
import json
import os
import sys

entity_type, endpoint_url = sys.argv[1:]
subscription = {
    "type": "Subscription",
    "entities": [{"type": entity_type}],
    "notification": {
        "format": "normalized",
        "endpoint": {"uri": endpoint_url, "accept": "application/json"},
    },
    "@context": "http://g1-context/context.jsonld",
}
if os.environ.get("G4_NOTIFICATION_SYS_ATTRS") == "true":
    subscription["notification"]["sysAttrs"] = True
print(json.dumps(subscription))
PY
)

exec curl --fail-with-body -i \
  -H 'Content-Type: application/ld+json' \
  -H "NGSILD-Tenant: $tenant" \
  --data "$payload" \
  -- "${broker_url}/ngsi-ld/v1/subscriptions"
