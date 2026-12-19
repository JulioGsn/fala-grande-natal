#!/usr/bin/env bash
# Sobe G1 + G2 + G3 (Mastodon e ponte) num Codespace ou numa máquina limpa.
# Pode rodar de novo a cada vez que o Codespace religar.
set -euo pipefail
cd "$(dirname "$0")/.."
RAIZ="$(cd .. && pwd)"

echo '== 1/4 G1: core FIWARE'
(cd "$RAIZ/g1-core" && docker compose up -d --build)
# O seed roda a cada subida; "docker wait" devolve o código de saída dele.
codigo=$(docker wait g1-seed)
[ "$codigo" = 0 ] || { echo "ERRO: seed do G1 falhou. Veja: cd g1-core && docker compose logs seed" >&2; exit 1; }

echo '== 2/4 G2: trânsito'
(cd "$RAIZ/g2-transito" && docker compose up -d --build)

echo '== 3/4 G3: Mastodon'
[ -f certs/ca.crt ] || ./scripts/01-certs.sh
# Contas e tokens só existem depois do bootstrap (6 tokens).
if [ -f credenciais/tokens.env ] && [ "$(grep -c _TOKEN= credenciais/tokens.env)" -ge 6 ]; then
  docker compose up -d
elif [ ! -d data/postgres ]; then
  ./scripts/03-bootstrap.sh
else
  echo 'ERRO: um bootstrap anterior parou no meio. Para recomeçar do zero (apaga os dados do Mastodon):' >&2
  echo '  docker compose down && sudo rm -rf data credenciais && ./scripts/codespace.sh' >&2
  exit 1
fi
# No Linux o Docker cria as pastas de mídia como root; o Mastodon roda como uid 991.
if [ "$(uname -s)" = Linux ]; then
  sudo chown -R 991:991 data/natal-system data/parnamirim-system
fi

echo '== 4/4 G3: ponte'
docker compose --profile ponte up -d --build

echo
echo 'Simular a crise: docker compose --profile demo run --rm simulador'
echo 'Senhas das contas: credenciais/senhas.txt'
