#!/usr/bin/env bash
# Gera uma CA local, o certificado das instâncias (*.fala.test) e o bundle de CAs
# que os containers do Mastodon vão usar para confiar uns nos outros.
set -euo pipefail
cd "$(dirname "$0")/.."
source .env

mkdir -p certs
cd certs

# Extensões explícitas: o LibreSSL do macOS não acrescenta nenhuma sozinho, e sem
# CA:TRUE o navegador e o Python 3.13+ recusam a CA.
if [[ ! -f ca.key ]]; then
  cat > ca.cnf <<'EOF'
[req]
distinguished_name=dn
x509_extensions=v3_ca
[dn]
[v3_ca]
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign
subjectKeyIdentifier=hash
EOF
  openssl req -x509 -newkey rsa:4096 -sha256 -days 3650 -nodes -config ca.cnf \
    -keyout ca.key -out ca.crt -subj "/CN=Fala Grande Natal - CA de laboratorio"
  rm -f ca.cnf
fi

openssl req -newkey rsa:2048 -nodes -keyout fala.test.key -out fala.test.csr \
  -subj "/CN=fala.test"

cat > fala.test.ext <<'EOF'
basicConstraints=CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
subjectAltName=DNS:fala.test,DNS:*.fala.test,DNS:natal.fala.test,DNS:parnamirim.fala.test
EOF

openssl x509 -req -in fala.test.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out fala.test.crt -days 825 -sha256 -extfile fala.test.ext
rm -f fala.test.csr fala.test.ext

# Bundle = CAs públicas que já vêm na imagem do Mastodon + a nossa CA
docker run --rm --entrypoint cat "ghcr.io/mastodon/mastodon:${MASTODON_VERSION}" \
  /etc/ssl/certs/ca-certificates.crt > bundle.crt
cat ca.crt >> bundle.crt

# A chave fica legível pelo Caddy, que roda com outro usuário no container
chmod 644 fala.test.key

echo "OK: certs/ca.crt (importe no navegador), certs/fala.test.{crt,key}, certs/bundle.crt"
