#!/usr/bin/env bash
# Faz os dois Orion baixarem de novo os @context servidos pelo g1-context.
# O Orion-LD guarda o @context em cache no MongoDB: editar o arquivo ou reiniciar o Orion não basta.
set -euo pipefail

for entry in "natal ${NATAL:-http://localhost:1026}" "metro ${METRO:-http://localhost:1027}"; do
  read -r nome base <<<"$entry"
  lista=$(curl -sf "$base/ngsi-ld/v1/jsonldContexts?details=true") \
    || { echo "ERRO: Orion $nome ($base) não respondeu" >&2; exit 1; }
  ids=$(echo "$lista" | python3 -c '
import json, sys
for c in json.load(sys.stdin):
    if c.get("URL", "").startswith("http://g1-context/"):
        print(c["localId"], c["URL"])')
  if [ -z "$ids" ]; then
    echo "ok: $nome ainda não tem contexto do g1-context em cache"
    continue
  fi
  # Sem ?reload=true: o Orion recusa reload de contexto "ImplicitlyCreated" e, no reload, não atualiza o createdAt
  # que o verify.sh usa. Apagado, ele é baixado de novo no próximo uso.
  while read -r id url; do
    codigo=$(curl -s -o /dev/null -w '%{http_code}' -X DELETE "$base/ngsi-ld/v1/jsonldContexts/$id")
    [ "$codigo" = 204 ] || { echo "ERRO: $nome não apagou o cache de $url (HTTP $codigo)" >&2; exit 1; }
    echo "cache apagado: $nome $url"
  done <<<"$ids"
  curl -sf -o /dev/null -H "Link: <http://g1-context/context.jsonld>; rel=\"http://www.w3.org/ns/json-ld#context\"; type=\"application/ld+json\"" \
    "$base/ngsi-ld/v1/types" || { echo "ERRO: $nome não conseguiu baixar o contexto de novo" >&2; exit 1; }
  echo "recarregado: $nome"
done
