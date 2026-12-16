#!/usr/bin/env bash
set -euo pipefail

NATAL="${NATAL:-http://localhost:1026}"
METRO="${METRO:-http://localhost:1027}"
QL="${QL:-http://localhost:8668}"
KC="${KC:-http://localhost:8080}"

fail() { echo "VERIFY_FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }

curl -sf "$NATAL/version" >/dev/null || fail "Orion Natal /version"
ok "Orion Natal"
curl -sf "$METRO/version" >/dev/null || fail "Orion Metro /version"
ok "Orion Metro"

natal_muni=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/entities?type=Municipality&local=true")
echo "$natal_muni" | grep -q 'Municipality:Natal' || fail "Municipality natal"
ok "Municipality natal"

parna_muni=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: parnamirim' \
  "$METRO/ngsi-ld/v1/entities?type=Municipality&local=true")
echo "$parna_muni" | grep -q 'Municipality:Parnamirim' || fail "Municipality parnamirim"
ok "Municipality parnamirim"

# Federação por tenant: CSR no mesmo NGSILD-Tenant da consulta
regs=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: parnamirim' \
  "$NATAL/ngsi-ld/v1/csourceRegistrations/")
echo "$regs" | grep -q 'MetroOnNatal:parnamirim' || fail "CSR MetroOnNatal@parnamirim"
ok "CSR no tenant parnamirim (broker Natal)"

# Consulta no broker Natal com tenant da Metro deve trazer entidade via federação
fed=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: parnamirim' \
  "$NATAL/ngsi-ld/v1/entities?type=Municipality")
echo "$fed" | grep -q 'Municipality:Parnamirim' || fail "federação Natal→Metro (parnamirim)"
ok "federação Natal→Metro (Municipality Parnamirim)"

fed2=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: natal' \
  "$METRO/ngsi-ld/v1/entities?type=Municipality")
echo "$fed2" | grep -q 'Municipality:Natal' || fail "federação Metro→Natal"
ok "federação Metro→Natal (Municipality Natal)"

# Atualiza temperatura e consulta QuantumLeap
curl -sf -X PATCH \
  -H 'Content-Type: application/ld+json' \
  -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs" \
  -d '{"temperature":{"type":"Property","value":30.2},"@context":"https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld"}' \
  >/dev/null || fail "PATCH WeatherObserved"

sleep 3

ql_ok=0
curl -sf "$QL/version" >/dev/null || fail "QuantumLeap /version"
ok "QuantumLeap /version"

ql_hist=$(curl -sf -H 'Fiware-Service: natal' \
  "$QL/v2/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs/temperature" || true)
echo "$ql_hist" | grep -q '"values"' || fail "QuantumLeap histórico natal"
ok "QuantumLeap histórico natal"

kc_code=$(curl -s -o /dev/null -w '%{http_code}' "$KC/" || true)
[[ "$kc_code" =~ ^(200|302|303)$ ]] || fail "Keycloak HTTP $kc_code"
ok "Keycloak HTTP $kc_code"

echo "VERIFY_OK"
