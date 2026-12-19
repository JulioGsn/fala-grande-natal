# G1 · Core FIWARE

Dois Orion-LD (Natal e Metro), QuantumLeap, Keycloak e seed das entidades base.

## Subir

```bash
cd g1-core
docker compose up -d --build
docker compose logs -f seed   # esperar SEED_OK
```

Se o CrateDB não subir: `sudo sysctl -w vm.max_map_count=262144` e rode o Compose de novo.

No Mac com Apple Silicon o CrateDB roda emulado (`platform: linux/amd64`), porque a imagem arm64 da 4.1.4 quebra.

Memória: o G1 sozinho usa cerca de 2,3 GB (Keycloak ~1,5 GB, CrateDB ~0,5 GB). Com o G3 (Mastodon) junto, o G3 mediu cerca de 4,3 GB. Reserve pelo menos 6 GB para o Docker.

## Containers

Todos os serviços sobem na rede Docker `fala-g1` e se alcançam pelo **nome do serviço** (ex.: `orion-natal:1026`, `mongo-metro:27017`, `g1-context`). Do host, só entram as portas publicadas (`1026`, `1027`, `8668`, `8080`, `4200`, `8008`).

Fluxo interno: cada Orion grava o estado atual no próprio Mongo; na federação, um Orion encaminha consulta ao outro via Context Source Registration. Subscriptions NGSI-LD notificam o QuantumLeap (`http://quantumleap:8668/v2/notify`), que persiste no CrateDB. O Keycloak não entra nesse caminho de dados. O `g1-context` (nginx) serve a pasta `contrato/`. O `seed` roda uma vez na mesma rede, espera esse context (`NGSILD_CONTEXT_URL`, default `http://g1-context/context.jsonld`), publica com esse `@context` e sai.

| Serviço | Container | Papel | Porta |
|---|---|---|---|
| `mongo-natal` | `g1-mongo-natal` | Banco do Orion Natal | — |
| `orion-natal` | `g1-orion-natal` | Broker Natal | 1026 |
| `mongo-metro` | `g1-mongo-metro` | Banco do Orion Metro | — |
| `orion-metro` | `g1-orion-metro` | Broker Metro | 1027 |
| `crate-db` | `g1-crate` | Banco do histórico | 4200 |
| `quantumleap` | `g1-quantumleap` | API de histórico | 8668 |
| `keycloak` | `g1-keycloak` | Login / tokens | 8080 |
| `g1-context` | `g1-context` | Serve `contrato/` (`context.jsonld`, schemas) | 8008 |
| `seed` | `g1-seed` | Popula dados e encerra | — |

G2–G5 falam com os Orions no host (`localhost:1026` / `1027`). Para o Orion, `@context` e header `Link` usam sempre `http://g1-context/context.jsonld` (hostname Docker). `http://localhost:8008/...` serve só para abrir o arquivo no navegador ou no host — **não** use `:8008` no `Link` nem no `@context` enviado ao broker.

## Tenants

Multi-tenancy do Orion-LD: o header `NGSILD-Tenant` isola o espaço de entidades. Sem ele (ou com valor errado), a consulta não vê os dados daquele município. Natal tem broker próprio; os outros quatro municípios compartilham o broker Metro, separados só pelo tenant.

Na escrita e na leitura use sempre o mesmo par URL + tenant. Em histórico no QuantumLeap, o tenant equivalente vai no header `Fiware-Service`.

| Tenant | Broker | URL |
|---|---|---|
| `natal` | Natal | `http://localhost:1026` |
| `parnamirim` | Metro | `http://localhost:1027` |
| `saogoncalo` | Metro | `http://localhost:1027` |
| `macaiba` | Metro | `http://localhost:1027` |
| `extremoz` | Metro | `http://localhost:1027` |

```bash
curl -s -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: natal' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true'
```

## Seed

Em cada município: `Municipality`, `RoadSegment` (BR-101), `WeatherObserved`. Também registra a federação e as subscriptions do QuantumLeap.

## Keycloak

Serviço de identidade (OpenID Connect) em `http://localhost:8080`. O realm `fala-grande-natal` e o client `plataforma` sobem importados com o Compose. Por enquanto o Orion **não exige** token: dá para gravar/consultar NGSI-LD sem Keycloak. Ele está aí para login da plataforma (ex.: cockpit). Não vamos estender com PEP/Bearer nesta entrega.

- Admin do Keycloak: `admin` / `admin`
- Realm: `fala-grande-natal`
- Client: `plataforma`
- Usuário demo: `demo` / `demo`

## QuantumLeap

Guarda o histórico. O Orion notifica em `http://quantumleap:8668/v2/notify` (subscriptions criadas pelo seed); o QL grava no CrateDB. A API de consulta no host é `http://localhost:8668`.

As subscriptions usam `QL_TYPES`: Municipality, RoadSegment, WeatherObserved, TrafficFlowObserved, Vehicle, Alert, GtfsRoute, GtfsStop, CitizenReport, DiscussionSummary, PolicyRecommendation.

O tenant do Orion vira `Fiware-Service` na consulta. Sem esse header (ou com valor diferente do tenant em que o dado foi escrito), a série temporal não aparece.

```bash
curl -s -H 'Fiware-Service: natal' \
  'http://localhost:8668/v2/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs/temperature'
```

## Contrato

Pasta `../contrato/`. É o acordo de dados da turma: quem publica/consome cada entidade (`publica-consome.md`), o `@context` JSON-LD (`context.jsonld`) e os JSON Schemas das extensões (`CitizenReport`, `DiscussionSummary`, `PolicyRecommendation`). O nginx `g1-context` serve essa pasta. Os grupos alinham os payloads a esses arquivos antes de gravar no Orion.

Regra: no campo `@context` e no header `Link`, use sempre `http://g1-context/context.jsonld`. O Orion baixa o documento de dentro da rede Docker; `localhost:8008` **não existe** nesse container. No host/navegador, para só ler o arquivo, use `http://localhost:8008/context.jsonld` (e o core ETSI espelhado em `/ngsi-ld-core-context.jsonld`, sem depender da internet).

O seed grava com `NGSILD_CONTEXT_URL` (default `http://g1-context/context.jsonld`). O `scripts/verify.sh` lê o arquivo no host via `CONTEXT_URL` (`localhost:8008`) e fala com o Orion via `ORION_CONTEXT_URL` (`g1-context`).

```mermaid
flowchart LR
  subgraph g1 [g1-core]
    nginx["nginx :8008"]
    seed[seed]
    natal[orion-natal]
    metro[orion-metro]
    ql[QuantumLeap]
  end
  contrato["contrato/"]
  apps[G2-G5]
  nginx --> contrato
  seed -->|"@context"| nginx
  seed --> natal
  seed --> metro
  natal --> ql
  metro --> ql
  apps --> nginx
  apps --> natal
  apps --> metro
```

Leitura (Orion resolve o `Link` — use só `g1-context`):

```bash
curl -s -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  -H 'Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true'
```

Só para inspecionar o arquivo no host (não é Link pro Orion):

```bash
curl -s http://localhost:8008/context.jsonld | head
curl -sI http://localhost:8008/ngsi-ld-core-context.jsonld | head
```

Depois desta mudança, rode o seed de novo (`docker compose up -d --build`). Se uma consulta com o context do contrato não achar entidades gravadas antes, apague os volumes (`docker compose down -v`) e suba de novo.

## Codespace central

Para sessões de integração com os outros grupos, o core roda num GitHub Codespace (configuração `G1 · Core FIWARE (Codespace central)`, em `.devcontainer/g1-core/`). A stack sobe sozinha quando o Codespace liga. No começo da sessão, no terminal do Codespace:

```bash
cd g1-core && ./scripts/codespace-sessao.sh
```

O script confere a stack, reativa subscriptions pausadas, deixa públicas só as portas 1026, 1027, 8008 e 8668 e imprime o texto com as URLs para o grupo. Guia para os grupos: [`docs/conectar-via-codespace.md`](docs/conectar-via-codespace.md).

Se o histórico do QuantumLeap parar (ex.: CrateDB reiniciou), rode `./scripts/reativar-subscriptions.sh`.

Cuidados do G1 com o Codespace:

- O timeout de inatividade padrão é 30 min, e tráfego nas portas encaminhadas não conta como atividade. Antes da sessão, aumente (até 240 min) nas configurações do GitHub (Settings > Codespaces > Default idle timeout).
- A visibilidade das portas continua depois de parar e religar o Codespace. No fim da sessão, volte para privado: `gh codespace ports visibility 1026:private 1027:private 8008:private 8668:private -c "$CODESPACE_NAME"` (ou pela aba PORTS).
- Orion público significa que qualquer um com a URL pode sobrescrever ou apagar entidades, apagar as subscriptions QL (restaure com `docker compose up -d seed`) e criar subscriptions que fazem o Orion chamar hosts internos. Só durante as sessões e só com dados sintéticos.
- Use a máquina de 2 cores (8 GB): o core do G1 usa cerca de 2,3 GB e a cota gratuita rende 60 h/mês, contra 30 h na de 4 cores.

## Aviso aos grupos (context + federação + histórico)

1. No `@context` e no header `Link`, usem sempre `http://g1-context/context.jsonld`. `localhost:8008` é só para abrir o JSON no navegador — o Orion não alcança essa URL. G2: `NGSILD_CONTEXT_URL=http://g1-context/context.jsonld` (ou `CONTEXT_MODE=contract` com essa URL).
2. Federação: CSR é por tenant. Consulta cruzada Natal↔Metro exige `NGSILD-Tenant` do município alvo.
3. O contrato inclui `corridor`, `delaySeconds`, `occupancyStatus`, `refRoadSegment`, `refRoute`. O core ETSI está espelhado em `g1-context` (sem depender da internet na resolução).
4. QuantumLeap historiará também TrafficFlowObserved, Vehicle, Alert, GtfsRoute, GtfsStop, CitizenReport, DiscussionSummary e PolicyRecommendation (além do seed).
