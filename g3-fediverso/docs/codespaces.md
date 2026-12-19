# Rodar G1 + G2 + G3 num Codespace (experimental)

> **Ainda não testado num Codespace de verdade.** O script passou numa instalação do zero em um Mac.
> Se algo falhar, anote a mensagem e avise o G3.

## Subir

1. No GitHub: **Code → Codespaces → ... → New with options**, e escolha a configuração
   **"G3 · Ambiente completo (G1 + G2 + G3)"**.
2. No terminal do Codespace:

```bash
./g3-fediverso/scripts/codespace.sh
```

A primeira vez baixa várias imagens e cria os bancos, as contas e os certificados. Rode o mesmo
comando sempre que o Codespace religar.

## Validar

Em `g3-fediverso/`:

```bash
docker compose --profile demo run --rm simulador          # crise no G2 + posts dos cidadãos
docker compose --profile ponte logs ponte | grep relato   # relatos gravados no Orion

curl -s 'http://localhost:1027/ngsi-ld/v1/entities?type=CitizenReport&local=true&options=keyValues' \
  -H 'NGSILD-Tenant: parnamirim' -H 'Accept: application/json' \
  -H 'Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"'
```

O painel do G2 abre pela porta 8002, na aba **Ports**. Deixe as portas privadas: o Orion não pede senha.

## Navegador em container (desativado)

Para ver as instâncias do Mastodon sem mexer em `/etc/hosts`, há um Chromium em container. O serviço
`navegador` está comentado no `docker-compose.yml`, porque as abas às vezes travam em "Carregando".
Para experimentar, descomente o bloco, rode `docker compose --profile navegador up -d navegador` e
abra a porta 3000 (mantenha-a privada: não tem senha). A configuração do certificado está em
`navegador/politicas.sh`.
