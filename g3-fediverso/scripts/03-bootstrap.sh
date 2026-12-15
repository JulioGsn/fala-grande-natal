#!/usr/bin/env bash
# Primeira subida: chaves VAPID, banco, contas oficiais (@natal, @parnamirim),
# contas de cidadãos fictícios para o simulador, tokens de API e follow cruzado.
# Senhas e tokens vão para credenciais/ (fora do git).
#
# Uso: ./scripts/03-bootstrap.sh [vapid|banco|subir|contas|federacao]...
# Sem argumentos, roda todas as etapas na ordem.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p credenciais data

dc() { docker compose "$@"; }

gerar_vapid() {
  local cidade="$1"
  if grep -q '^VAPID_PRIVATE_KEY=' "env/${cidade}.env"; then return; fi
  dc run --rm --no-deps "${cidade}-web" bin/rails mastodon:webpush:generate_vapid_key \
    | tr -d '\r' | grep '^VAPID_' >> "env/${cidade}.env"
}

preparar_banco() {
  local cidade="$1"
  dc run --rm "${cidade}-web" bin/rails db:setup
}

criar_conta() {
  # $1 cidade, $2 usuário, $3 papel (Owner ou vazio)
  local cidade="$1" usuario="$2" papel="${3:-}"
  local extra=()
  [[ -n "$papel" ]] && extra=(--role "$papel")
  dc exec -T "${cidade}-web" bin/tootctl accounts create "$usuario" \
    --email "${usuario}@${cidade}.fala.test" --confirmed ${extra[@]+"${extra[@]}"} \
    | tr -d '\r' | sed -n "s/^New password: /${usuario}@${cidade}.fala.test /p" \
    >> "credenciais/senhas.txt"
  dc exec -T "${cidade}-web" bin/tootctl accounts approve "$usuario" >/dev/null || true
}

gerar_token() {
  # Token OAuth (read write follow) para o bot ponte/simulador agir como $2
  local cidade="$1" usuario="$2"
  local token
  token=$(dc exec -T "${cidade}-web" bin/rails runner "
    app = Doorkeeper::Application.find_or_create_by!(name: 'ponte-g3') do |a|
      a.redirect_uri = 'urn:ietf:wg:oauth:2.0:oob'
      a.scopes = 'read write follow'
    end
    user = Account.find_local!('${usuario}').user
    puts Doorkeeper::AccessToken.create!(application_id: app.id, resource_owner_id: user.id, scopes: 'read write follow').token
  " | tr -d '\r' | tail -n1)
  local var
  var="$(echo "${cidade}_${usuario}" | tr '[:lower:]' '[:upper:]')_TOKEN"
  echo "${var}=${token}" >> credenciais/tokens.env
}

seguir() {
  # $1 cidade de origem, $2 usuário local, $3 handle remoto (usuario@dominio)
  dc exec -T "${1}-web" bin/rails runner "
    alvo = ResolveAccountService.new.call('${3}')
    FollowService.new.call(Account.find_local!('${2}'), alvo)
    puts \"${2}@${1} segue #{alvo.acct}\"
  "
}

esperar_saude() {
  local dominio="$1" limite=$((SECONDS + 300))
  until curl -sk --resolve "${dominio}:443:127.0.0.1" "https://${dominio}/health" | grep -q OK; do
    if (( SECONDS > limite )); then
      echo "ERRO: ${dominio} não respondeu em 5 min. Veja: docker compose ps; docker compose logs" >&2
      exit 1
    fi
    sleep 3
  done
  echo "Saudável: ${dominio}"
}

etapa_vapid() {
  echo '== 1/5 Chaves VAPID'
  gerar_vapid natal
  gerar_vapid parnamirim
}

etapa_banco() {
  echo '== 2/5 Banco de dados'
  dc up -d db
  until dc exec -T db pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done
  preparar_banco natal
  preparar_banco parnamirim
}

etapa_subir() {
  echo '== 3/5 Subindo tudo'
  dc up -d
  esperar_saude natal.fala.test
  esperar_saude parnamirim.fala.test
}

etapa_contas() {
  echo '== 4/5 Contas e tokens'
  : > credenciais/senhas.txt
  : > credenciais/tokens.env
  criar_conta natal natal Owner
  criar_conta natal maria
  criar_conta natal joao
  criar_conta parnamirim parnamirim Owner
  criar_conta parnamirim ana
  criar_conta parnamirim pedro
  gerar_token natal natal
  gerar_token natal maria
  gerar_token natal joao
  gerar_token parnamirim parnamirim
  gerar_token parnamirim ana
  gerar_token parnamirim pedro
}

etapa_federacao() {
  echo '== 5/5 Federação: @natal <-> @parnamirim'
  seguir natal natal parnamirim@parnamirim.fala.test
  seguir parnamirim parnamirim natal@natal.fala.test
}

etapas=("$@")
(( $# )) || etapas=(vapid banco subir contas federacao)
printf '%s\n' "${etapas[@]}" | grep -qvxE 'vapid|banco|subir|contas|federacao' \
  && { echo "Etapa desconhecida. Use: vapid banco subir contas federacao" >&2; exit 2; }
# fd 3: os comandos das etapas não podem consumir a lista pelo stdin
while read -r etapa <&3; do "etapa_${etapa}"; done 3< <(printf '%s\n' "${etapas[@]}")

echo
echo 'Concluído. Credenciais em credenciais/senhas.txt e credenciais/tokens.env'
echo 'No host: adicione "127.0.0.1 natal.fala.test parnamirim.fala.test" ao /etc/hosts'
echo 'e importe certs/ca.crt como CA confiável no navegador.'
