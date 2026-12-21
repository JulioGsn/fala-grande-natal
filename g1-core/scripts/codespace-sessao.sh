#!/usr/bin/env bash
# Início de uma sessão de integração no Codespace central do G1.
# Confere a stack, deixa as portas 1026, 1027, 8008 e 8668 públicas e imprime as URLs para os grupos.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${CODESPACE_NAME:-}" ]; then
  echo "ERRO: rode este script dentro do Codespace do G1 (CODESPACE_NAME não definido)." >&2
  exit 1
fi
DOMINIO="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
url() { echo "https://${CODESPACE_NAME}-$1.${DOMINIO}"; }

echo "== Esperando os brokers"
brokers_ok=0
for _ in $(seq 1 60); do
  if curl -sf localhost:1026/version >/dev/null && curl -sf localhost:1027/version >/dev/null; then
    brokers_ok=1
    break
  fi
  sleep 5
done
[ "$brokers_ok" = 1 ] \
  || { echo "ERRO: Orion não respondeu em localhost:1026/1027. Veja: cd g1-core && docker compose ps" >&2; exit 1; }

# depois A B: A é posterior a B. Docker dá RFC3339 com nanossegundos; o Python só aceita até microssegundos.
depois() {
  python3 - "$1" "$2" <<'PY'
import re, sys
from datetime import datetime
def t(s):
    return datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", s).replace("Z", "+00:00"))
sys.exit(0 if t(sys.argv[1]) > t(sys.argv[2]) else 1)
PY
}

# Um "exited 0" de um boot anterior não vale: o seed tem que ter terminado depois do Orion subir.
echo "== Esperando o seed terminar"
seed_ok=0
for _ in $(seq 1 90); do
  read -r status codigo fim < <(docker inspect g1-seed --format '{{.State.Status}} {{.State.ExitCode}} {{.State.FinishedAt}}' 2>/dev/null || echo "ausente 0 -")
  if [ "$status" = exited ] && [ "$codigo" != 0 ]; then
    echo "ERRO: seed saiu com código $codigo. Veja: cd g1-core && docker compose logs seed" >&2
    exit 1
  fi
  if [ "$status" = exited ]; then
    inicio=$(docker inspect g1-orion-natal --format '{{.State.StartedAt}}')
    if depois "$fim" "$inicio"; then
      seed_ok=1
      break
    fi
  fi
  sleep 5
done
[ "$seed_ok" = 1 ] \
  || { echo "ERRO: seed não terminou depois do último start do Orion. Veja: cd g1-core && docker compose logs seed (ou rode de novo: docker compose up -d seed)" >&2; exit 1; }

echo "== @context nos brokers (o git pull pode ter trazido contrato novo)"
./scripts/recarregar-contexto.sh

echo "== Subscriptions do QuantumLeap"
./scripts/reativar-subscriptions.sh

# O Keycloak é o último a responder, sobretudo no primeiro boot do Codespace.
echo "== Esperando o Keycloak"
for _ in $(seq 1 36); do
  curl -s -o /dev/null --max-time 5 localhost:8080 && break
  sleep 5
done

echo "== verify.sh"
./scripts/verify.sh

echo "== Portas públicas (1026, 1027, 8008, 8668)"
if ! gh codespace ports visibility 1026:public 1027:public 8008:public 8668:public -c "$CODESPACE_NAME"; then
  cat >&2 <<'EOF'
AVISO: não consegui deixar as portas públicas pelo gh.
Faça na mão: aba PORTS > clique direito em 1026, 1027, 8008 e 8668 > Port Visibility > Public.
EOF
fi

cat <<EOF

== Texto para o grupo
Core do G1 no ar para a sessão de integração:
- Orion Natal (tenant natal): $(url 1026)
- Orion Metro (parnamirim, saogoncalo, macaiba, extremoz): $(url 1027)
- Contrato, só para ler: $(url 8008)/context.jsonld
- QuantumLeap (histórico, só leitura): $(url 8668)
No @context e no Link continuem usando http://g1-context/context.jsonld.
Guia: g1-core/docs/conectar-via-codespace.md
EOF
