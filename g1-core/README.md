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

Todos os serviços sobem na rede Docker `fala-g1` e se alcançam pelo **nome do serviço** (ex.: `orion-natal:1026`, `mongo-metro:27017`). Do host, só entram as portas publicadas (`1026`, `1027`, `8668`, `8080`, `4200`).

Fluxo interno: cada Orion grava o estado atual no próprio Mongo; na federação, um Orion encaminha consulta ao outro via Context Source Registration. Subscriptions NGSI-LD notificam o QuantumLeap (`http://quantumleap:8668/v2/notify`), que persiste no CrateDB. O Keycloak não entra nesse caminho de dados. O `seed` roda uma vez na mesma rede, popula os brokers e sai.

| Serviço | Container | Papel | Porta |
|---|---|---|---|
| `mongo-natal` | `g1-mongo-natal` | Banco do Orion Natal | — |
| `orion-natal` | `g1-orion-natal` | Broker Natal | 1026 |
| `mongo-metro` | `g1-mongo-metro` | Banco do Orion Metro | — |
| `orion-metro` | `g1-orion-metro` | Broker Metro | 1027 |
| `crate-db` | `g1-crate` | Banco do histórico | 4200 |
| `quantumleap` | `g1-quantumleap` | API de histórico | 8668 |
| `keycloak` | `g1-keycloak` | Login / tokens | 8080 |
| `seed` | `g1-seed` | Popula dados e encerra | — |

G2–G5 falam só com os Orions no host (`localhost:1026` / `1027`).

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

O tenant do Orion vira `Fiware-Service` na consulta. Sem esse header (ou com valor diferente do tenant em que o dado foi escrito), a série temporal não aparece.

```bash
curl -s -H 'Fiware-Service: natal' \
  'http://localhost:8668/v2/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs/temperature'
```

## Contrato

Pasta `../contrato/`. É o acordo de dados da turma: quem publica/consome cada entidade (`publica-consome.md`), o `@context` JSON-LD (`context.jsonld`) e os JSON Schemas das extensões (`CitizenReport`, `DiscussionSummary`, `PolicyRecommendation`). O `@context` fica no repositório (URL raw do GitHub); não há servidor local de context. Os grupos alinham os payloads a esses arquivos antes de gravar no Orion.
