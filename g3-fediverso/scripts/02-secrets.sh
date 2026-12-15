#!/usr/bin/env bash
# Gera env/<cidade>.env com segredos próprios por instância.
# Não sobrescreve um arquivo existente: trocar os segredos depois corrompe dados.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p env

gerar_env() {
  local cidade="$1"
  local arquivo="env/${cidade}.env"
  if [[ -f "$arquivo" ]]; then
    echo "Mantido: $arquivo já existe"
    return
  fi
  cat > "$arquivo" <<EOF
# ---- Identidade (NÃO mude depois do primeiro boot) ----
LOCAL_DOMAIN=${cidade}.fala.test

# ---- Runtime ----
RAILS_ENV=production
NODE_ENV=production
RAILS_SERVE_STATIC_FILES=true
DEFAULT_LOCALE=pt-BR
SINGLE_USER_MODE=false

# Permite federar com endereços da rede Docker (sem isso: Mastodon::PrivateNetworkAddressError)
ALLOWED_PRIVATE_ADDRESSES=172.16.0.0/24
SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

# ---- Banco e Redis ----
DB_HOST=db
DB_PORT=5432
DB_USER=postgres
DB_PASS=
DB_NAME=mastodon_${cidade}
REDIS_HOST=redis-${cidade}
REDIS_PORT=6379

# ---- Serviços opcionais desligados ----
ES_ENABLED=false
S3_ENABLED=false

# ---- E-mail (capturado pelo Mailpit) ----
SMTP_SERVER=mailpit
SMTP_PORT=1025
SMTP_AUTH_METHOD=none
SMTP_OPENSSL_VERIFY_MODE=none
SMTP_ENABLE_STARTTLS=never
SMTP_FROM_ADDRESS=notificacoes@${cidade}.fala.test

# ---- Segredos ----
SECRET_KEY_BASE=$(openssl rand -hex 64)
ACTIVE_RECORD_ENCRYPTION_DETERMINISTIC_KEY=$(openssl rand -hex 16)
ACTIVE_RECORD_ENCRYPTION_KEY_DERIVATION_SALT=$(openssl rand -hex 16)
ACTIVE_RECORD_ENCRYPTION_PRIMARY_KEY=$(openssl rand -hex 16)
# VAPID_* são acrescentadas pelo 03-bootstrap.sh
EOF
  echo "Criado: $arquivo"
}

gerar_env natal
gerar_env parnamirim
