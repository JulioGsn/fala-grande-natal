# G1 · Core FIWARE

Dois Orion-LD (Natal e Metro), QuantumLeap, Keycloak e seed das entidades base.

## Subir

```bash
cd g1-core
docker compose up -d --build
docker compose logs -f seed   # esperar SEED_OK
```

Se o CrateDB não subir: `sudo sysctl -w vm.max_map_count=262144` e rode o Compose de novo.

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

G2–G5 falam com os Orions no host (`localhost:1026` / `1027`) e baixam o context em `http://localhost:8008/context.jsonld`. Na rede `fala-g1`, o mesmo arquivo é `http://g1-context/context.jsonld`.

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

As subscriptions usam `QL_TYPES`: Municipality, RoadSegment, WeatherObserved, TrafficFlowObserved, Vehicle, Alert, GtfsRoute, GtfsStop.

O tenant do Orion vira `Fiware-Service` na consulta. Sem esse header (ou com valor diferente do tenant em que o dado foi escrito), a série temporal não aparece.

```bash
curl -s -H 'Fiware-Service: natal' \
  'http://localhost:8668/v2/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs/temperature'
```

## Contrato

Pasta `../contrato/`. É o acordo de dados da turma: quem publica/consome cada entidade (`publica-consome.md`), o `@context` JSON-LD (`context.jsonld`) e os JSON Schemas das extensões (`CitizenReport`, `DiscussionSummary`, `PolicyRecommendation`). O nginx `g1-context` serve essa pasta. Os grupos alinham os payloads a esses arquivos antes de gravar no Orion.

Clientes no host usam `http://localhost:8008/context.jsonld`. Pedidos que o Orion precisa resolver (campo `@context` e header `Link`) usam `http://g1-context/context.jsonld` na rede Docker: o broker baixa o documento de dentro do container. O seed grava com `NGSILD_CONTEXT_URL` (default `http://g1-context/context.jsonld`). O `scripts/verify.sh` busca o arquivo no host com `CONTEXT_URL` (default `http://localhost:8008/context.jsonld`) e, quando essa URL é `localhost:8008` ou `127.0.0.1:8008`, reescreve `ORION_CONTEXT_URL` para `http://g1-context/context.jsonld` antes de falar com o Orion.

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

Leitura em que o Orion resolve o `Link` (`ORION_CONTEXT_URL`):

```bash
curl -s -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  -H 'Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true'
```

Clientes no host citam o arquivo publicado em `:8008` com este header. A leitura em que o Orion baixa o context é o bloco anterior (`http://g1-context/context.jsonld`).

```bash
curl -s -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  -H 'Link: <http://localhost:8008/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true'
```

Depois desta mudança, rode o seed de novo (`docker compose up -d --build`). Se uma consulta com o context do contrato não achar entidades gravadas antes, apague os volumes (`docker compose down -v`) e suba de novo.

## Aviso aos grupos (context + federação + histórico)

1. O `@context` oficial no host é `http://localhost:8008/context.jsonld`. Pedidos que o Orion precisa resolver (campo `@context` e header `Link`) usam `http://g1-context/context.jsonld` na rede Docker; clientes no host usam `http://localhost:8008/context.jsonld`. G2: `CONTEXT_MODE=contract` ou `NGSILD_CONTEXT_URL=http://g1-context/context.jsonld` (na rede `fala-g1`) / `http://localhost:8008/context.jsonld` no host.
2. Federação: CSR é por tenant. Consulta cruzada Natal↔Metro exige `NGSILD-Tenant` do município alvo.
3. O contrato inclui `corridor`, `delaySeconds`, `occupancyStatus`, `refRoadSegment`, `refRoute`.
4. QuantumLeap passa a receber também TrafficFlowObserved, Vehicle, Alert, GtfsRoute e GtfsStop (além das entidades do seed).
