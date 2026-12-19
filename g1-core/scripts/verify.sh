#!/usr/bin/env bash
set -euo pipefail

NATAL="${NATAL:-http://localhost:1026}"
METRO="${METRO:-http://localhost:1027}"
QL="${QL:-http://localhost:8668}"
KC="${KC:-http://localhost:8080}"
CONTEXT_URL="${CONTEXT_URL:-http://localhost:8008/context.jsonld}"
# Orion baixa o @context na rede Docker. localhost:8008 no container não é o host.
case "$CONTEXT_URL" in
  http://localhost:8008/*|http://127.0.0.1:8008/*)
    ORION_CONTEXT_URL="http://g1-context/${CONTEXT_URL#*://*/}"
    ;;
  *)
    ORION_CONTEXT_URL="$CONTEXT_URL"
    ;;
esac

fail() { echo "VERIFY_FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }

orion_link() {
  printf '<%s>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"' "$ORION_CONTEXT_URL"
}

curl -sf "$NATAL/version" >/dev/null || fail "Orion Natal /version"
ok "Orion Natal"
curl -sf "$METRO/version" >/dev/null || fail "Orion Metro /version"
ok "Orion Metro"

ctx=$(curl -sf "$CONTEXT_URL") || fail "context $CONTEXT_URL"
echo "$ctx" | grep -q 'corridor' || fail "context sem corridor"
echo "$ctx" | grep -q 'smartdatamodels.org' || fail "context sem smartdatamodels"
echo "$ctx" | grep -q 'g1-context/ngsi-ld-core-context.jsonld' || fail "context não aponta core local"
ok "context contrato ($CONTEXT_URL)"

core_ct=$(curl -sI "${CONTEXT_URL%/*}/ngsi-ld-core-context.jsonld" | tr -d '\r' | grep -i '^Content-Type:' || true)
echo "$core_ct" | grep -qi 'ld+json\|json' || fail "core context Content-Type: $core_ct"
curl -sf "${CONTEXT_URL%/*}/ngsi-ld-core-context.jsonld" >/dev/null || fail "core context HTTP"
ok "core ETSI local no nginx"

# O Orion-LD guarda o @context em cache no MongoDB: se o arquivo mudou depois do download, o broker segue com o antigo.
ctx_mod=$(curl -sI "$CONTEXT_URL" | tr -d '\r' | sed -n 's/^[Ll]ast-[Mm]odified: //p')
for entry in "natal $NATAL" "metro $METRO"; do
  read -r nome base <<<"$entry"
  cache=$(curl -sf "$base/ngsi-ld/v1/jsonldContexts?details=true") || fail "listar contextos do Orion $nome"
  situacao=$(python3 - "$cache" "$ORION_CONTEXT_URL" "$ctx_mod" <<'PY'
import json, sys
from datetime import datetime
from email.utils import parsedate_to_datetime
cache, url, modificado = json.loads(sys.argv[1]), sys.argv[2], sys.argv[3]
datas = [c["createdAt"] for c in cache if c.get("URL") == url]
if not datas or not modificado:
    print("ok")
else:
    baixado = datetime.fromisoformat(datas[0].replace("Z", "+00:00"))
    print("ok" if baixado >= parsedate_to_datetime(modificado) else f"desatualizado (baixado {datas[0]}, arquivo de {modificado})")
PY
)
  [ "$situacao" = ok ] || fail "contexto em cache no Orion $nome $situacao. Rode ./scripts/recarregar-contexto.sh"
done
ok "contexto em cache nos dois Orion igual ao arquivo servido"

natal_muni=$(curl -sf -H 'Accept: application/ld+json' -H "Link: $(orion_link)" -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/entities?type=Municipality&local=true")
echo "$natal_muni" | grep -q 'Municipality:Natal' || fail "Municipality natal"
ok "Municipality natal"

parna_muni=$(curl -sf -H 'Accept: application/ld+json' -H "Link: $(orion_link)" -H 'NGSILD-Tenant: parnamirim' \
  "$METRO/ngsi-ld/v1/entities?type=Municipality&local=true")
echo "$parna_muni" | grep -q 'Municipality:Parnamirim' || fail "Municipality parnamirim"
ok "Municipality parnamirim"

# Federação por tenant: CSR no mesmo NGSILD-Tenant da consulta
regs=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: parnamirim' \
  "$NATAL/ngsi-ld/v1/csourceRegistrations/")
echo "$regs" | grep -q 'MetroOnNatal:parnamirim' || fail "CSR MetroOnNatal@parnamirim"
ok "CSR no tenant parnamirim (broker Natal)"

# Consulta no broker Natal com tenant da Metro deve trazer entidade via federação
fed=$(curl -sf -H 'Accept: application/ld+json' -H "Link: $(orion_link)" -H 'NGSILD-Tenant: parnamirim' \
  "$NATAL/ngsi-ld/v1/entities?type=Municipality")
echo "$fed" | grep -q 'Municipality:Parnamirim' || fail "federação Natal→Metro (parnamirim)"
ok "federação Natal→Metro (Municipality Parnamirim)"

fed2=$(curl -sf -H 'Accept: application/ld+json' -H "Link: $(orion_link)" -H 'NGSILD-Tenant: natal' \
  "$METRO/ngsi-ld/v1/entities?type=Municipality")
echo "$fed2" | grep -q 'Municipality:Natal' || fail "federação Metro→Natal"
ok "federação Metro→Natal (Municipality Natal)"

# Atualiza temperatura e consulta QuantumLeap
curl -sf -X PATCH \
  -H 'Content-Type: application/ld+json' \
  -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs" \
  -d "{\"temperature\":{\"type\":\"Property\",\"value\":30.2},\"@context\":\"$ORION_CONTEXT_URL\"}" \
  >/dev/null || fail "PATCH WeatherObserved"

# Link pede representação compacta; Orion pode ainda devolver IRI expandido.
sub=$(curl -sf \
  -H 'Accept: application/ld+json' \
  -H "Link: $(orion_link)" \
  -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/subscriptions/urn:ngsi-ld:Subscription:QL:Natal" || true)
if ! echo "$sub" | grep -Eq 'Vehicle|Transportation/Vehicle'; then
  sub=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: natal' \
    "$NATAL/ngsi-ld/v1/subscriptions/urn:ngsi-ld:Subscription:QL:Natal")
fi
echo "$sub" | grep -Eq 'Vehicle|Transportation/Vehicle' || fail "subscription QL sem Vehicle"
ok "subscription QL cobre Vehicle"
echo "$sub" | grep -Eq 'CitizenReport|fala-grande-natal.br/CitizenReport' || fail "subscription QL sem CitizenReport"
ok "subscription QL cobre CitizenReport"

# O Orion pausa a subscription quando o QuantumLeap falha (ex.: CrateDB fora) e não retoma sozinho.
for entry in "natal $NATAL" "parnamirim $METRO" "saogoncalo $METRO" "macaiba $METRO" "extremoz $METRO"; do
  read -r tenant base <<<"$entry"
  subs=$(curl -sf -H "NGSILD-Tenant: $tenant" "$base/ngsi-ld/v1/subscriptions?limit=1000") || fail "listar subscriptions $tenant"
  grep -q 'urn:ngsi-ld:Subscription:QL:' <<<"$subs" || fail "subscription QL ausente em $tenant"
  # Só as do G1: outros grupos criam subscriptions próprias no core compartilhado.
  parada=$(echo "$subs" | python3 -c 'import json,sys;print(" ".join(s["id"] for s in json.load(sys.stdin) if s["id"].startswith("urn:ngsi-ld:Subscription:QL:") and s.get("status")!="active"))')
  [ -z "$parada" ] || fail "subscription QL não ativa em $tenant ($parada). Rode ./scripts/reativar-subscriptions.sh"
done
ok "subscriptions QL ativas nos 5 tenants"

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
