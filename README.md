# Fala, Grande Natal!

Projeto final da disciplina (PPGTI / UFRN). Cada pasta é um grupo. Os grupos não se chamam entre si: leem e escrevem no Orion-LD.

## Pastas

| Pasta | Grupo | O que tem |
|---|---|---|
| `g1-core/` | G1 | Brokers, QuantumLeap, Keycloak, context (`:8008`) |
| `g2-transito/` | G2 | Trânsito e transporte |
| `g3-fediverso/` | G3 | Fediverso / relatos |
| `g4-ia/` | G4 | Agentes de IA |
| `g5-cockpit/` | G5 | Cockpit dos gestores |
| `contrato/` | G1 | `@context`, schemas e tabela de quem publica o quê |

## Como contribuir (fork + PR)

Vale para **G2, G3, G4 e G5**. Repo central (G1): [raduanoliveira/fala-grande-natal](https://github.com/raduanoliveira/fala-grande-natal).

1. Faça um **fork** do repositório.
2. Trabalhe só na pasta do seu grupo (`g2-transito/`, `g3-fediverso/`, …). Pode criar, apagar e reorganizar arquivos **dessa pasta** (incluindo o `README.md` vazio). Não mexa na pasta de outro grupo.
3. `contrato/` e `g1-core/`: só o G1 altera (ou via PR combinado). Pedido de schema/`@context`/tenant vai no Docs.
4. README da raiz: não reescreva no PR do seu grupo; se precisar de trecho novo (link, aviso), peçam ao G1 ou abram PR só com esse ajuste, sem misturar com o código do módulo.
5. Abra um **Pull Request** do seu fork para `main` deste repo.

Assim cada grupo integra sem commit direto no `main` e sem sobrescrever o código dos outros.

## Como conectar no Orion

| Município | URL | Header `NGSILD-Tenant` |
|---|---|---|
| Natal | `http://localhost:1026` | `natal` |
| Parnamirim | `http://localhost:1027` | `parnamirim` |
| São Gonçalo | `http://localhost:1027` | `saogoncalo` |
| Macaíba | `http://localhost:1027` | `macaiba` |
| Extremoz | `http://localhost:1027` | `extremoz` |

Em toda chamada use também:

```http
Content-Type: application/ld+json
Accept: application/ld+json
```

Exemplo:

```bash
curl -s -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: natal' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true'
```

## O que o G1 já publica

Em cada município: `Municipality`, `RoadSegment` (BR-101) e `WeatherObserved`.

## Quem publica o quê

Detalhe em [`contrato/publica-consome.md`](contrato/publica-consome.md). Resumo:

| Grupo | Publica |
|---|---|
| G1 | Municipality, RoadSegment, WeatherObserved |
| G2 | GtfsRoute, GtfsStop, Vehicle, TrafficFlowObserved, Alert |
| G3 | CitizenReport |
| G4 | DiscussionSummary, PolicyRecommendation |
| G5 | status da PolicyRecommendation (`emAnalise`, `aprovada`, `rejeitada`) |

Schemas das extensões: [`contrato/schemas/`](contrato/schemas/).  
`@context`: [`contrato/context.jsonld`](contrato/context.jsonld). No Orion, `@context` e `Link` usam `http://g1-context/context.jsonld`. No navegador/host, para só ver o arquivo: `http://localhost:8008/context.jsonld`. Detalhes: [`g1-core/README.md`](g1-core/README.md).

## Detalhes do ambiente

Portas, containers, tenants, Keycloak e QuantumLeap: [`g1-core/README.md`](g1-core/README.md).

Sessões de integração pelo Codespace do G1: [`g1-core/docs/conectar-via-codespace.md`](g1-core/docs/conectar-via-codespace.md).

```bash
cd g1-core
docker compose up -d --build
```

## Pedidos ao G1

Mudança de schema, `@context`, tenant, entidade base ou dúvida de conexão: registrem no Docs do projeto (não só no WhatsApp).

[Docs · Projeto Fala Natal!](https://docs.google.com/document/d/1KeN6VBO9b5P9a6g1peKhIYmDU5CA1Jj1OwXcUNKnkug/edit?tab=t.0)

No Docs, na seção do seu grupo (ou em “Pedidos ao G1”), escrevam:

- grupo (G2–G5) e responsável
- tipo NGSI-LD afetado (`CitizenReport`, `PolicyRecommendation`, …) e operação: atributo novo, enum, Relationship, entidade base (`RoadSegment`, etc.) ou termo no `@context`
- se é Property, GeoProperty ou Relationship; required ou opcional; valores do enum se houver
- quem publica / quem consome (subscription ou consulta)
- (opcional) payload de exemplo em NGSI-LD normalized (`application/ld+json`), se for atributo ou entidade nova

O G1 atualiza `contrato/` (schema + `@context`) e avisa no repo.
