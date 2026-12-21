#!/usr/bin/env bash
# Confere se contrato/context.jsonld só ganhou termos em relação a uma versão anterior (padrão: HEAD).
# Mudar a URI de um termo, ou remover um termo, deixa os dados já gravados órfãos no Orion.
# Uso: ./scripts/checar-contrato.sh [ref-do-git]
set -euo pipefail
cd "$(dirname "$0")/../.."

REF="${1:-HEAD}"
ARQ=contrato/context.jsonld

anterior=$(git show "$REF:$ARQ") || { echo "ERRO: não achei $ARQ em $REF" >&2; exit 1; }

python3 - "$anterior" "$ARQ" "$REF" <<'PY'
import json, sys

def termos(doc):
    ctx = doc["@context"]
    ctx = ctx if isinstance(ctx, list) else [ctx]
    mapa = {}
    for parte in ctx:
        if isinstance(parte, dict):
            mapa.update({k: (v["@id"] if isinstance(v, dict) else v) for k, v in parte.items()})
        else:
            mapa[f"(import) {parte}"] = parte
    return mapa

antes = termos(json.loads(sys.argv[1]))
agora = termos(json.load(open(sys.argv[2])))
ref = sys.argv[3]

removidos = sorted(set(antes) - set(agora))
mudados = sorted(k for k in antes.keys() & agora.keys() if antes[k] != agora[k])
novos = sorted(set(agora) - set(antes))

for k in removidos:
    print(f"REMOVIDO: {k} ({antes[k]})")
for k in mudados:
    print(f"URI MUDOU: {k}: {antes[k]} -> {agora[k]}")
for k in novos:
    print(f"novo: {k} -> {agora[k]}")

if removidos or mudados:
    print(f"CONTRATO_QUEBRA: mudança incompatível em relação a {ref}. Publique como context-v2.jsonld em vez de editar o atual.")
    sys.exit(1)
print(f"CONTRATO_OK: só acréscimos em relação a {ref} ({len(novos)} termo(s) novo(s))")
PY
