# G5 · Cockpit dos Gestores (`g5-cockpit`)

Dashboard web metropolitano e BFF (Backend-for-Frontend) do **Grupo 5** do projeto **Fala, Grande Natal!** (PPGTI / UFRN).

O G5 **não chama diretamente** G2, G3 ou G4: toda leitura e decisão passa exclusivamente pelo **Orion-LD** e **QuantumLeap** do G1, garantindo conformidade NGSI-LD e o fluxo **"humano no circuito"**.

## Arquitetura de Containers (Docker Compose)

```mermaid
flowchart LR
  Browser["Navegador :3005"] --> Web["g5-web\nNginx + React/Vite/Leaflet\n:3005 -> :80"]
  Web -->|"/api/* proxy"| Api["g5-api\nFastAPI BFF\n:8005"]
  Api -->|"GET/PATCH NGSI-LD"| Natal["Orion Natal (G1)\nCodespace :1026"]
  Api -->|"GET/PATCH NGSI-LD"| Metro["Orion Metro (G1)\nCodespace :1027"]
  Api -.->|"Fiware-Service"| QL["QuantumLeap (G1)\n(quando exposto)"]
  Seed["g5-demo-seed\n(profile: demo, ids g5-*)"] -.-> Natal
  Seed -.-> Metro
```

| Serviço | Container | Porta (Host → Container) | Rede | Papel |
|---|---|---|---|---|
| `g5-api` | `g5-api` | `8005:8005` | `fala-g5` *(+ `fala-g1` no modo local)* | BFF FastAPI: agrega os 5 tenants em paralelo, valida JWT do Keycloak (quando ativo), registra auditoria SQLite, consulta QuantumLeap e envia `PATCH` atômico ao Orion-LD. |
| `g5-web` | `g5-web` | `3005:80` | `fala-g5` | SPA React + TypeScript + Leaflet + Recharts servida por Nginx, com proxy reverso de `/api/` para `g5-api:8005`. |
| `g5-demo-seed` | `g5-demo-seed` | — | `fala-g5` *(+ `fala-g1` no modo local)* | Utilitário sob demanda (`profiles: ["demo"]`) que popula `PolicyRecommendation` e `DiscussionSummary` fictícias com prefixo `g5-` para testar o G5 sem depender do G4. |

## Ambiente G1 no GitHub Codespace (Padrão)

O Compose padrão já está apontado para os brokers do G1 no Codespace:

| Recurso | URL |
|---|---|
| Orion Natal (`natal`) | `https://redesigned-potato-76vqg5r4x5cg5p-1026.app.github.dev` |
| Orion Metro (`parnamirim`, `saogoncalo`, `macaiba`, `extremoz`) | `https://redesigned-potato-76vqg5r4x5cg5p-1027.app.github.dev` |
| Contrato (somente consulta no navegador/host) | `https://redesigned-potato-76vqg5r4x5cg5p-8008.app.github.dev/context.jsonld` |

URLs públicas deste Codespace (G5):

| Serviço G5 | URL |
|---|---|
| Cockpit web (`g5-web`, `:3005`) | `https://urban-space-sniffle-x5v4x99q5j26vrw-3005.app.github.dev` |
| API / Webhook (`g5-api`, `:8005`) | `https://urban-space-sniffle-x5v4x99q5j26vrw-8005.app.github.dev/api/v1/notifications` |

Regras importantes do ambiente compartilhado:
- **`@context` e header `Link`** continuam sempre `http://g1-context/context.jsonld` — quem resolve esse endereço é o Orion dentro do Codespace.
- **Prefixo de IDs:** todas as entidades gravadas pelo `g5-demo-seed` e subscriptions do G5 usam prefixo `g5-` (ex.: `urn:ngsi-ld:PolicyRecommendation:g5-demo-br101-inter-01` e `urn:ngsi-ld:Subscription:g5-discussion-summary-natal`).
- **Subscriptions (`DiscussionSummary`):** o `g5-api` expõe webhook receptor e streaming SSE em tempo real. No modo Codespace, defina `G5_PUBLIC_WEBHOOK_URL` com uma URL pública HTTPS do backend G5 para o Orion-LD entregar notificações push. Sem essa variável, o cockpit continua operando via polling de 10s.
- **Autenticação:** no modo Codespace padrão, `AUTH_ENABLED=false` (pois apenas os brokers Orion foram expostos). Quando o Keycloak estiver disponível, ative `AUTH_ENABLED=true` ou use `docker-compose.local-g1.yml`.

## Como Subir

### 1. Modo Codespace (padrão)

```bash
cd g5-cockpit
docker compose up -d --build
```

Acesse: **http://localhost:3005**

Com recomendações de teste (prefixo `g5-`, sem esperar o G4):

```bash
cd g5-cockpit
docker compose --profile demo up -d --build
docker compose logs -f g5-demo-seed   # aguardar G5_DEMO_SEED_OK
```

### 2. Modo `g1-core` local (com rede `fala-g1` e Keycloak)

Com o `g1-core` rodando (ou após criar a rede com `docker network create fala-g1`):

```bash
cd g5-cockpit
docker compose -f docker-compose.yml -f docker-compose.local-g1.yml up -d --build
```

Credenciais demo do Keycloak local: `demo` / `demo` (realm `fala-grande-natal`, client `plataforma`).

### Variáveis de Ambiente

Copie `.env.example` para `.env` se precisar personalizar URLs, portas ou autenticação:

| Variável | Padrão | Descrição |
|---|---|---|
| `G5_WEB_PORT` | `3005` | Porta do cockpit no host |
| `G5_API_PORT` | `8005` | Porta da API FastAPI no host |
| `ORION_NATAL_URL` | `https://redesigned-potato-76vqg5r4x5cg5p-1026.app.github.dev` | Broker Orion-LD do tenant `natal` |
| `ORION_METRO_URL` | `https://redesigned-potato-76vqg5r4x5cg5p-1027.app.github.dev` | Broker Orion-LD dos tenants metropolitanos |
| `NGSILD_CONTEXT_URL` | `http://g1-context/context.jsonld` | Contexto NGSI-LD enviado em `Link` e `@context` |
| `QUANTUMLEAP_URL` | `https://redesigned-potato-76vqg5r4x5cg5p-8668.app.github.dev` | API de histórico do G1 |
| `ORION_TIMEOUT_SECONDS` | `15` | Timeout HTTP nas chamadas ao Orion/QuantumLeap |
| `AUTH_ENABLED` | `false` *(true no override local)* | Ativa/desativa exigência de JWT do Keycloak |
| `KEYCLOAK_INTERNAL_URL` | `http://keycloak:8080` | URL interna usada pelo `g5-api` para buscar JWKS |
| `KEYCLOAK_PUBLIC_URL` | `http://localhost:8080` | URL pública usada pelo navegador (validação de `iss`) |
| `KEYCLOAK_REALM` | `fala-grande-natal` | Realm OIDC do G1 |
| `KEYCLOAK_CLIENT_ID` | `plataforma` | Client OIDC do G1 |
| `KEYCLOAK_REQUIRED_ROLE` | `user` | Role exigida para aprovar/rejeitar (pronta para `gestor`) |
| `CITIZEN_RESPONSE_MAX_LEN` | `400` | Limite de caracteres do campo `citizenResponse` |
| `G5_PUBLIC_WEBHOOK_URL` | `https://urban-space-sniffle-x5v4x99q5j26vrw-8005.app.github.dev/api/v1/notifications` *(no local: `http://g5-api:8005/api/v1/notifications`)* | URL pública acessível pelo Orion-LD para entregar notificações push |
| `G5_AUTO_REGISTER_SUBSCRIPTIONS` | `true` | Registra automaticamente as subscriptions no startup quando `G5_PUBLIC_WEBHOOK_URL` estiver definida |
| `G5_SUBSCRIPTION_TYPES` | `DiscussionSummary` | Lista (separada por vírgula) dos tipos NGSI-LD inscritos |

## Subscriptions NGSI-LD (`DiscussionSummary`)

Endpoints expostos pelo `g5-api` (também acessíveis via proxy Nginx em `http://localhost:3005`):

- `POST /api/v1/notifications` — webhook receptor das notificações NGSI-LD normalized enviadas pelo Orion-LD.
- `GET /api/v1/notifications/recent` — últimas notificações recebidas (buffer em memória).
- `GET /api/v1/notifications/stream` — stream Server-Sent Events (SSE) consumido pelo frontend para atualizar a tela em tempo real.
- `GET /api/v1/subscriptions` — status das subscriptions `urn:ngsi-ld:Subscription:g5-discussion-summary-<tenant>` nos 5 tenants.
- `POST /api/v1/subscriptions/register` — registra/atualiza as 5 subscriptions (aceita `{ "endpointUri": "https://..." }`).
- `DELETE /api/v1/subscriptions` — remove as subscriptions do G5 nos 5 tenants.

Exemplo para testar o webhook localmente (sem gravar nada no broker do G1):

```bash
curl -s -X POST http://localhost:3005/api/v1/notifications \
  -H 'Content-Type: application/ld+json' \
  -H 'NGSILD-Tenant: parnamirim' \
  -d '{
    "subscriptionId": "urn:ngsi-ld:Subscription:g5-discussion-summary-parnamirim",
    "data": [{
      "id": "urn:ngsi-ld:DiscussionSummary:g4-teste-br101",
      "type": "DiscussionSummary",
      "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
      "scope": {"type": "Property", "value": "inter"},
      "corridor": {"type": "Property", "value": "BR-101"},
      "summary": {"type": "Property", "value": "Fila na BR-101 sentido Natal."}
    }]
  }'
```

## Contrato do `PATCH` Atômico (G5 → Orion-LD → G3)

Na aprovação, o backend valida `citizenResponse` (obrigatório, `<= 400` caracteres) e envia **um único `PATCH`** de *Merge Entity* (**sem `/attrs`**, exigindo **HTTP 204**; **HTTP 207** é tratado como falha) na mesma entidade `PolicyRecommendation` e no **mesmo `NGSILD-Tenant` de origem**:

```http
PATCH /ngsi-ld/v1/entities/{id}
NGSILD-Tenant: parnamirim
Content-Type: application/ld+json
```

```json
{
  "status": {"type": "Property", "value": "aprovada"},
  "citizenResponse": {"type": "Property", "value": "Acidente na BR-101 em atendimento. Use o desvio por Nova Parnamirim."},
  "@context": "http://g1-context/context.jsonld"
}
```

Na rejeição, o backend envia **somente** `"status": {"type": "Property", "value": "rejeitada"}` e `@context` (motivo/auditoria ficam no SQLite local do G5).

## Testes Automatizados

```bash
docker compose build g5-api
docker run --rm --entrypoint pytest g5-cockpit-g5-api -v
```

## Verificação Rápida

```bash
docker compose ps
curl -s http://localhost:3005/healthz
curl -s http://localhost:3005/api/v1/health | python3 -m json.tool
```
