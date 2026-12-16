# Contract Context + QuantumLeap Ampliado Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrar o G1 para o `@context` do contrato servido por nginx, ampliar subscriptions do QuantumLeap aos tipos do G2, documentar o fluxo (diagrama + Link) e deixar `verify.sh` cobrindo context e QL.

**Architecture:** Serviço `g1-context` (nginx) monta `../contrato/` na porta host `8008`. Seed usa `NGSILD_CONTEXT_URL=http://g1-context/context.jsonld` em entidades, CSR e subscriptions. `QL_TYPES` cobre seed + tipos G2. READMEs e `publica-consome.md` passam a apontar o servidor local.

**Tech Stack:** Docker Compose, nginx:alpine, Orion-LD 1.14, QuantumLeap, Python seed (`requests`), bash `verify.sh`.

**Spec:** [`../specs/2026-12-16-contract-context-ql-design.md`](../specs/2026-12-16-contract-context-ql-design.md)

## Global Constraints

- Não alterar `g2-transito/` nem o PR #2.
- Não adicionar RoadSegment PrudenteDeMorais.
- Não mexer em G3–G5 além de docs na raiz/`contrato`/`g1-core`.
- Sem commit/push salvo pedido explícito do usuário.
- CSR por tenant (já no main) permanece; só troca `@context`.
- Ambiente antigo no core ETSI: documentar re-seed / `docker compose down -v` se necessário.

## File map

| Path | Responsibility |
|---|---|
| `g1-core/context-nginx/default.conf` | nginx: root estático + CORS GET |
| `g1-core/docker-compose.yml` | Serviço `g1-context`; seed depends_on + env |
| `contrato/context.jsonld` | Termos `corridor`, `delaySeconds`, `occupancyStatus`, `refRoadSegment`, `refRoute` |
| `contrato/publica-consome.md` | Servidor local de context |
| `g1-core/seed/app.py` | CONTEXT URL + `QL_TYPES` |
| `g1-core/scripts/verify.sh` | Context HTTP, PATCH com contrato, sub QL |
| `g1-core/README.md` | Diagrama, porta 8008, Link, QL types, migração |
| `README.md` (raiz) | Aponta servidor local `:8008` |

---

### Task 1: nginx servindo `contrato/`

**Files:**
- Create: `fala-grande-natal/g1-core/context-nginx/default.conf`
- Modify: `fala-grande-natal/g1-core/docker-compose.yml`

**Interfaces:**
- Produces: host `http://localhost:8008/context.jsonld`; Docker `http://g1-context/context.jsonld`

- [ ] **Step 1: Criar config nginx**

```nginx
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    autoindex off;

    location / {
        add_header Access-Control-Allow-Origin *;
        add_header Access-Control-Allow-Methods "GET, HEAD, OPTIONS";
        add_header Access-Control-Allow-Headers "*";
        if ($request_method = OPTIONS) {
            return 204;
        }
        try_files $uri $uri/ =404;
    }

    location = /health {
        default_type text/plain;
        return 200 'ok';
    }
}
```

- [ ] **Step 2: Adicionar serviço no compose (antes do `seed`)**

```yaml
  g1-context:
    image: nginx:alpine
    container_name: g1-context
    ports:
      - "8008:80"
    volumes:
      - ../contrato:/usr/share/nginx/html:ro
      - ./context-nginx/default.conf:/etc/nginx/conf.d/default.conf:ro
    networks:
      - g1
    healthcheck:
      test: ["CMD", "wget", "-qO-", "http://127.0.0.1/health"]
      interval: 5s
      timeout: 3s
      retries: 10
```

- [ ] **Step 3: Seed depende do context + env**

No serviço `seed`, acrescentar:

```yaml
    depends_on:
      orion-natal:
        condition: service_healthy
      orion-metro:
        condition: service_healthy
      quantumleap:
        condition: service_healthy
      g1-context:
        condition: service_healthy
    environment:
      ORION_NATAL: http://orion-natal:1026
      ORION_METRO: http://orion-metro:1026
      QUANTUMLEAP: http://quantumleap:8668
      NGSILD_CONTEXT_URL: http://g1-context/context.jsonld
```

- [ ] **Step 4: Subir só o context e validar**

```bash
cd fala-grande-natal/g1-core
docker compose up -d g1-context
curl -sf http://localhost:8008/context.jsonld | head
curl -sf http://localhost:8008/health
```

Expected: JSON do contrato; `ok` no health.

- [ ] **Step 5: Commit (só se o usuário pedir)**

```bash
git add g1-core/context-nginx/default.conf g1-core/docker-compose.yml
# git commit só com pedido explícito
```

---

### Task 2: Termos no `context.jsonld` + `publica-consome.md`

**Files:**
- Modify: `fala-grande-natal/contrato/context.jsonld`
- Modify: `fala-grande-natal/contrato/publica-consome.md`

**Interfaces:**
- Produces: termos curtos resolvíveis no contrato para payloads G2

- [ ] **Step 1: Acrescentar termos no mapa do context**

Dentro do objeto do segundo elemento de `@context`, após `"summary"`, incluir:

```json
      "corridor": "https://uri.fala-grande-natal.br/corridor",
      "delaySeconds": "https://uri.fala-grande-natal.br/delaySeconds",
      "occupancyStatus": "https://uri.fala-grande-natal.br/occupancyStatus",
      "refRoadSegment": "https://uri.fala-grande-natal.br/refRoadSegment",
      "refRoute": "https://uri.fala-grande-natal.br/refRoute"
```

Manter vírgulas JSON válidas (vírgula após `"summary"`).

- [ ] **Step 2: Validar JSON**

```bash
python3 -m json.tool fala-grande-natal/contrato/context.jsonld > /dev/null
```

Expected: exit 0.

- [ ] **Step 3: Atualizar `publica-consome.md`**

Substituir o parágrafo que diz que o `@context` vive só no GitHub / não sobe serviço por:

```markdown
O `@context` está em `context.jsonld` neste repositório e é servido pelo G1 em
`http://localhost:8008/context.jsonld` (container `g1-context`). A URL raw do GitHub
continua válida como espelho do arquivo.
```

- [ ] **Step 4: Commit (só se o usuário pedir)**

---

### Task 3: Seed no context do contrato + `QL_TYPES`

**Files:**
- Modify: `fala-grande-natal/g1-core/seed/app.py`

**Interfaces:**
- Consumes: `NGSILD_CONTEXT_URL` (default `http://g1-context/context.jsonld`)
- Produces: entidades/CSR/subs com `@context` = URL do contrato; subs com tipos G2

- [ ] **Step 1: Trocar CONTEXT e definir QL_TYPES**

Substituir:

```python
CONTEXT = "https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld"
```

por:

```python
CONTEXT = os.environ.get(
    "NGSILD_CONTEXT_URL",
    "http://g1-context/context.jsonld",
).rstrip("/")
```

Nota: a URL completa já inclui `/context.jsonld`; **não** concatenar de novo. Usar:

```python
CONTEXT = os.environ.get(
    "NGSILD_CONTEXT_URL",
    "http://g1-context/context.jsonld",
)
```

Manter `SEED_TYPES` para documentação das entidades criadas. Acrescentar:

```python
QL_TYPES = [
    "Municipality",
    "RoadSegment",
    "WeatherObserved",
    "TrafficFlowObserved",
    "Vehicle",
    "Alert",
    "GtfsRoute",
    "GtfsStop",
]
```

- [ ] **Step 2: Subscriptions usam QL_TYPES**

Em `ensure_ql_subscription`, trocar:

```python
        "entities": [{"type": t} for t in SEED_TYPES],
```

por:

```python
        "entities": [{"type": t} for t in QL_TYPES],
```

- [ ] **Step 3: Aguardar context no `main`**

Após waits dos Orions/QL:

```python
    wait_http(CONTEXT if CONTEXT.endswith(".jsonld") else f"{CONTEXT}/context.jsonld")
```

Como `CONTEXT` já é a URL do arquivo, usar:

```python
    wait_http(CONTEXT)
```

Ajustar `wait_http` se necessário: hoje aceita qualquer status menor que 500; nginx 200 serve.

- [ ] **Step 4: Rebuild seed e verificar SEED_OK**

```bash
cd fala-grande-natal/g1-core
docker compose up -d --build seed
docker compose logs seed | tail -20
```

Expected: `SEED_OK` (sem `SEED_FAIL`).

- [ ] **Step 5: Commit (só se o usuário pedir)**

---

### Task 4: `verify.sh`

**Files:**
- Modify: `fala-grande-natal/g1-core/scripts/verify.sh`

**Interfaces:**
- Consumes: `CONTEXT_URL` default `http://localhost:8008/context.jsonld`

- [ ] **Step 1: Variável e checagem do nginx**

Após as variáveis iniciais:

```bash
CONTEXT_URL="${CONTEXT_URL:-http://localhost:8008/context.jsonld}"
```

Após ok dos Orions:

```bash
ctx=$(curl -sf "$CONTEXT_URL") || fail "context $CONTEXT_URL"
echo "$ctx" | grep -q 'corridor' || fail "context sem corridor"
echo "$ctx" | grep -q 'smartdatamodels.org' || fail "context sem smartdatamodels"
ok "context contrato ($CONTEXT_URL)"
```

- [ ] **Step 2: PATCH com context do contrato**

Trocar o `@context` do PATCH WeatherObserved de:

`https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld`

para a URL do contrato. Exemplo:

```bash
curl -sf -X PATCH \
  -H 'Content-Type: application/ld+json' \
  -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs" \
  -d "{\"temperature\":{\"type\":\"Property\",\"value\":30.2},\"@context\":\"$CONTEXT_URL\"}" \
  >/dev/null || fail "PATCH WeatherObserved"
```

- [ ] **Step 3: Subscription QL inclui Vehicle**

```bash
sub=$(curl -sf -H 'Accept: application/ld+json' -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/subscriptions/urn:ngsi-ld:Subscription:QL:Natal")
echo "$sub" | grep -q 'Vehicle' || fail "subscription QL sem Vehicle"
ok "subscription QL cobre Vehicle"
```

Se o Orion devolver tipos expandidos (URI longa) em vez de `Vehicle`, o grep pode falhar. Nesse caso gravar a subscription pedindo representação compacta com header Link:

```bash
sub=$(curl -sf \
  -H 'Accept: application/ld+json' \
  -H "Link: <$CONTEXT_URL>; rel=\"http://www.w3.org/ns/json-ld#context\"; type=\"application/ld+json\"" \
  -H 'NGSILD-Tenant: natal' \
  "$NATAL/ngsi-ld/v1/subscriptions/urn:ngsi-ld:Subscription:QL:Natal")
```

Se ainda vier expandido, aceitar grep por `Transportation/Vehicle` **ou** `Vehicle`.

- [ ] **Step 4: Rodar verify**

```bash
cd fala-grande-natal/g1-core
./scripts/verify.sh
```

Expected: `VERIFY_OK`.

- [ ] **Step 5: Commit (só se o usuário pedir)**

---

### Task 5: READMEs + texto de aviso

**Files:**
- Modify: `fala-grande-natal/g1-core/README.md`
- Modify: `fala-grande-natal/README.md`

**Interfaces:**
- Produces: doc operacional alinhada à spec; bloco de aviso copiável

- [ ] **Step 1: Atualizar tabela de containers em `g1-core/README.md`**

Incluir linha:

| `g1-context` | `g1-context` | Serve `contrato/` (`context.jsonld`, schemas) | 8008 |

Atualizar a frase das portas publicadas para incluir `8008`.

- [ ] **Step 2: Substituir seção Contrato + acrescentar diagrama**

Incluir Mermaid:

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

Texto: URL `http://localhost:8008/context.jsonld`; na rede Docker `http://g1-context/context.jsonld`.

Exemplo Link na leitura:

```bash
curl -s -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  -H 'Link: <http://localhost:8008/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true'
```

Na seção QuantumLeap, listar tipos das subscriptions: Municipality, RoadSegment, WeatherObserved, TrafficFlowObserved, Vehicle, Alert, GtfsRoute, GtfsStop.

Nota de migração: após esta mudança, reexecute o seed (`docker compose up -d --build`); se consultas com o context do contrato não acharem entidades antigas, `docker compose down -v` e suba de novo.

- [ ] **Step 3: README da raiz**

Trocar a linha do `@context` que nega servidor local por apontar `http://localhost:8008/context.jsonld` e link para `g1-core/README.md`.

- [ ] **Step 4: Bloco de aviso à turma (colar no final de `g1-core/README.md` ou seção "Aviso aos grupos")**

```markdown
## Aviso aos grupos (context + federação + histórico)

1. O `@context` oficial é `http://localhost:8008/context.jsonld`. Nas escritas, use esse URL no campo `@context`. Nas leituras, envie o header `Link` com o mesmo URL. G2: `CONTEXT_MODE=contract` ou `NGSILD_CONTEXT_URL=http://g1-context/context.jsonld` (na rede `fala-g1`) / `http://localhost:8008/context.jsonld` no host.
2. Federação: CSR é por tenant. Consulta cruzada Natal↔Metro exige `NGSILD-Tenant` do município alvo.
3. O contrato inclui `corridor`, `delaySeconds`, `occupancyStatus`, `refRoadSegment`, `refRoute`.
4. QuantumLeap passa a receber também TrafficFlowObserved, Vehicle, Alert, GtfsRoute e GtfsStop (além das entidades do seed).
```

- [ ] **Step 5: Commit (só se o usuário pedir)**

---

### Task 6: Aceite ponta a ponta

**Files:** nenhum novo

- [ ] **Step 1: Stack completa**

```bash
cd fala-grande-natal/g1-core
docker compose down
docker compose up -d --build
docker compose logs -f seed
# Ctrl+C após SEED_OK
```

- [ ] **Step 2: Verify**

```bash
./scripts/verify.sh
```

Expected: `VERIFY_OK` com linhas `ok: context contrato`, `ok: subscription QL cobre Vehicle`, federação e QL histórico.

- [ ] **Step 3: Checagem manual rápida do context**

```bash
curl -sf http://localhost:8008/schemas/CitizenReport.schema.json | head -c 80
```

Expected: JSON do schema (prova de que o volume `contrato/` inteiro está servido).

---

## Spec coverage checklist

| Requisito da spec | Task |
|---|---|
| nginx `:8008` + volume contrato | Task 1 |
| termos corridor / delaySeconds / occupancyStatus / refRoadSegment / refRoute | Task 2 |
| seed `NGSILD_CONTEXT_URL` + mesmo CONTEXT em entidades/CSR/subs | Task 3 |
| `QL_TYPES` com tipos G2 | Task 3 |
| verify context + PATCH contrato + sub Vehicle | Task 4 |
| README diagrama + Link + migração | Task 5 |
| raiz + publica-consome servidor local | Tasks 2 e 5 |
| aviso turma | Task 5 |
| SEED_OK + VERIFY_OK | Task 6 |
| Fora: PR G2, Prudente | — não há task |

## Self-review notes

- Nomes travados: serviço/container `g1-context`, porta `8008`, env `NGSILD_CONTEXT_URL`, script `CONTEXT_URL`, constante `QL_TYPES`.
- Sem TBD/TODO no plan.
- Subscription ID existente: `urn:ngsi-ld:Subscription:QL:Natal` (slug do tenant natal).
