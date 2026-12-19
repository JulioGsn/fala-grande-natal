# G3 · Fediverso cidadão — "Fala, Grande Natal!"

Duas instâncias **Mastodon v4.7.9** (`natal.fala.test` e `parnamirim.fala.test`) federando
entre si numa rede Docker isolada, com TLS emitido por uma CA local e terminado no Caddy.

Este módulo faz parte do monorepo da turma. O contrato de dados (`@context`, schemas e quem
publica o quê) está em [`../contrato/`](../contrato/) e o Orion-LD, em [`../g1-core/`](../g1-core/).
Os grupos só conversam via Orion-LD.

```
              ┌──────────── rede fala (172.16.0.0/24) ─────────────┐
 navegador ──►│ caddy :443  (aliases natal.fala.test, parnamirim…) │
              │   ├─► natal-web / natal-streaming      ┐           │
              │   └─► parnamirim-web / …-streaming     │ ActivityPub│
              │ natal-sidekiq ──── HTTPS ──► caddy ◄───┘ via Caddy  │
              │ db (Postgres 16, um banco por cidade) · redis-*     │
              │ mailpit (:8025)                                     │
              └────────────────────────────────────────────────────┘
```

## Subir pela primeira vez

```bash
./scripts/01-certs.sh      # CA local + certificado *.fala.test + bundle de CAs
./scripts/02-secrets.sh    # só se env/ não existir: env/ já vem versionado (PoC acadêmica)
./scripts/03-bootstrap.sh  # VAPID, db:setup, contas, tokens e follow cruzado
```

O bootstrap também roda por etapas, na ordem `vapid banco subir contas federacao`
(ex.: `./scripts/03-bootstrap.sh federacao`). A etapa `contas` é só para a primeira vez:
ela zera `credenciais/` e falha se as contas já existirem.

Depois disso, `docker compose up -d` basta.

No host, para abrir no navegador:

```bash
echo '127.0.0.1 natal.fala.test parnamirim.fala.test' | sudo tee -a /etc/hosts
```

e importe `certs/ca.crt` como autoridade confiável (ou aceite o aviso do navegador).

## O que o bootstrap cria

| Instância | Conta oficial | Cidadãos fictícios (simulador) |
|---|---|---|
| natal.fala.test | `@natal` (Owner) | `@maria`, `@joao` |
| parnamirim.fala.test | `@parnamirim` (Owner) | `@ana`, `@pedro` |

- Senhas: `credenciais/senhas.txt`
- Tokens de API (para o bot ponte e o simulador): `credenciais/tokens.env`
- `@natal` e `@parnamirim` já se seguem, então posts de uma chegam à outra.

## Ponte e simulador (precisam do `g1-core` no ar)

A ponte lê as hashtags `#transito`, `#onibus`, `#transporte`, `#saude` e `#seguranca` e as menções
a `@natal` e `@parnamirim`, e grava cada post como `CitizenReport` no Orion-LD do município.

```bash
docker compose --profile ponte up -d --build      # sobe a ponte (e o Mastodon)
docker compose --profile ponte logs -f ponte
docker compose --profile demo run --rm simulador  # crise no G2 + posts dos cidadãos
```

O simulador aceita `--sem-g2` (só os posts) e `--rapido` (sem pausas). O roteiro está em
`simulador/roteiro.json`, e os bairros e vias reconhecidos, em `ponte/gazetteer.json`.

Para parar tudo, inclua o profile: `docker compose --profile ponte down`. Faça isso antes de
derrubar o `g1-core`, porque a ponte usa a rede `fala-g1`.

O vínculo entre relato e post e o salt dos pseudônimos ficam só em `data/ponte/ponte.db`, fora
do git. Não apague esse arquivo: sem ele não dá para responder na thread original.

Testes: `cd ponte && python3 -m unittest`.

### Apontar a ponte para um Orion externo

Nas sessões de integração do G1 (ver `../g1-core/docs/conectar-via-codespace.md`):

```bash
docker network create fala-g1   # só se o g1-core local não estiver no ar
docker compose --profile ponte run --rm \
  -e ORION_NATAL=https://<codespace>-1026.app.github.dev \
  -e ORION_METRO=https://<codespace>-1027.app.github.dev \
  ponte
docker compose --profile demo run --rm simulador --sem-g2 --roteiro roteiro-municipios.json
```

O Orion de lá é público e compartilhado: use só os posts do simulador.

## Devolutiva ao cidadão

Quando o gestor aprova uma `PolicyRecommendation` no cockpit do G5, a devolutiva publica o
`citizenResponse` na conta oficial do município e responde aos posts dos relatos citados em
`evidence`. Sem `citizenResponse`, nada é publicado. Cada relato respondido passa a `closed`.
Se a recomendação trouxer `affectedMunicipalities`, as contas oficiais desses municípios também publicam.

```bash
# Ensaio (padrão): mostra o que sairia, sem postar
docker compose --profile devolutiva run --rm devolutiva
# Publica uma recomendação específica
docker compose --profile devolutiva run --rm devolutiva --id <urn> --publicar
# Contínua: publica só o que for aprovado depois da primeira execução
docker compose --profile devolutiva run -d --name g3-devolutiva devolutiva --publicar
```

Com o Orion do Codespace do G1, passe `-e ORION_NATAL=...` e `-e ORION_METRO=...`, como na ponte.

Para rodar tudo num Codespace (experimental), veja [`docs/codespaces.md`](docs/codespaces.md).

## Teste rápido de federação

```bash
source credenciais/tokens.env
curl -sk --resolve parnamirim.fala.test:443:127.0.0.1 \
  -H "Authorization: Bearer $PARNAMIRIM_PARNAMIRIM_TOKEN" \
  -d 'status=Teste de federação #transito #br101' \
  https://parnamirim.fala.test/api/v1/statuses
# alguns segundos depois, o post aparece na home de @natal em https://natal.fala.test
```

## Por que funciona localmente

- **`ALLOWED_PRIVATE_ADDRESSES=172.16.0.0/24`**: por padrão o Mastodon bloqueia
  conexões de saída para IPs privados (proteção contra SSRF), o que mataria a federação.
- **`certs/bundle.crt` montado como `/etc/ssl/certs/ca-certificates.crt`** no web e no
  sidekiq: as entregas ActivityPub exigem HTTPS válido; o bundle soma a CA local às públicas.
- **Aliases do Caddy na rede**: dentro do Docker, `natal.fala.test` resolve para o Caddy.

## Cuidados

- **Privacidade:** o texto do relato segue quase literal para o Orion. Como o post é público, buscar esse texto no Mastodon pode levar ao autor: o hash protege o identificador, não o conteúdo.
  Use só dados fictícios.
- `LOCAL_DOMAIN` é a identidade da instância na federação; não mude depois do primeiro boot.
- `02-secrets.sh` não sobrescreve env existente: trocar `SECRET_KEY_BASE` ou as chaves
  `ACTIVE_RECORD_ENCRYPTION_*` depois corrompe dados.
- Postgres em modo `trust` e certificados de laboratório: **não exponha isto na internet**.
- Recursos: conte com ~1,5–2 GB de RAM por instância (web + sidekiq + streaming).

## Próximos passos do G3

1. Repetir a devolutiva com o Orion do G1 na nuvem (no ambiente local, já funciona com o cockpit do G5).
2. Ensaio geral com o G4: ele precisa listar em `evidence` os ids dos `CitizenReport` usados.
