#!/bin/bash
# Roda na subida do container do navegador (/custom-cont-init.d).
# Faz o Chromium confiar na CA local: abre as instâncias sem aviso de certificado.
set -euo pipefail
mkdir -p /etc/chromium/policies/managed
# O corpo do PEM, sem cabeçalhos, já é o DER em base64 que a política CACertificates espera.
ca=$(grep -v -- '-----' /certs/ca.crt | tr -d '\r\n')
cat > /etc/chromium/policies/managed/fala.json <<JSON
{
  "CACertificates": ["${ca}"]
}
JSON
