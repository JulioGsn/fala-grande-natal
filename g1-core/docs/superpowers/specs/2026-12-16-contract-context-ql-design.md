# G1 · Context do contrato + QuantumLeap ampliado

**Data:** 2026-12-16  
**Tipo:** delta sobre [`2026-12-15-g1-core-design.md`](2026-12-15-g1-core-design.md)  
**Motivo:** alinhamento ao PR/Docs do G2 e à decisão Opção B (todos usam `contrato/context.jsonld`).

## Objetivo

Fazer o stack G1 **usar de fato** o `@context` da turma:

1. Servir `contrato/` por HTTP (nginx no Compose).
2. Seed, CSR e subscriptions do QuantumLeap gravam/registram com esse `@context` (não só o core ETSI).
3. Ampliar as subscriptions do QL para os tipos que o G2 publica e o G5 precisa no histórico.
4. Incluir no `context.jsonld` os termos extras que o G2 já envia (`corridor` e correlatos).
5. Atualizar `verify.sh` e READMEs (com diagrama) e preparar aviso único à turma.

## Contexto e motivação

O Orion-LD expande nomes curtos (`RoadSegment`, `Vehicle`, …) para URIs via `@context` da requisição. O core ETSI e o `contrato/context.jsonld` (Smart Data Models + extensões) produzem URIs diferentes. Quem grava com um e consulta com o outro não acha o dado.

Hoje o seed e o G2 (padrão `CONTEXT_MODE=core`) usam só o core ETSI. O arquivo `contrato/context.jsonld` existe, mas quase não entra nas requisições. Conformidade NGSI-LD / contrato vale **30%** da nota; o PDF pede `@context` próprio.

**Decisão:** Opção B — todo o G1 e os demais grupos alinhados ao contrato, com URL HTTP estável via nginx.

## Fora de escopo

- Alterar o PR #2 do G2 (`g2-transito/`)
- Adicionar `RoadSegment` Av. Prudente de Morais no seed
- Mudanças em G3–G5 além do aviso documental
- Troca de Orion-LD, QuantumLeap ou Keycloak
- Commit/push salvo pedido explícito

## Arquitetura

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
  g2[G2 CONTEXT_MODE=contract]
  nginx --> contrato
  seed -->|"NGSILD_CONTEXT_URL"| nginx
  seed --> natal
  seed --> metro
  natal -->|subscriptions| ql
  metro -->|subscriptions| ql
  g2 --> nginx
  g2 --> natal
  g2 --> metro
```

| Peça | Detalhe |
|---|---|
| Serviço Compose | `g1-context` (nginx:alpine) |
| Volume | `../contrato` montado como document root |
| Porta host | `8008:80` |
| URL host | `http://localhost:8008/context.jsonld` |
| URL interna | `http://g1-context/context.jsonld` |
| Schemas | também servidos em `/schemas/...` (mesmo volume) |

CORS: permitir `GET` (e `HEAD`) de qualquer origem no nginx do context, para Swagger/painéis usarem o `Link`/URL sem bloqueio de browser.

O seed depende do `g1-context` healthy antes de publicar.

## Contrato (`context.jsonld`)

Manter o array atual (core ETSI + mapa Smart Data Models / extensões) e **acrescentar** propriedades usadas pelo G2 e filtradas por G4/G5:

| Termo | Papel | URI |
|---|---|---|
| `corridor` | Property (ex.: `"BR-101"`) | `https://uri.fala-grande-natal.br/corridor` |
| `delaySeconds` | Property (atraso do veículo) | `https://uri.fala-grande-natal.br/delaySeconds` |
| `occupancyStatus` | Property | `https://uri.fala-grande-natal.br/occupancyStatus` |
| `refRoadSegment` | Relationship → RoadSegment | `https://uri.fala-grande-natal.br/refRoadSegment` |
| `refRoute` | Relationship → GtfsRoute | `https://uri.fala-grande-natal.br/refRoute` |

URIs no namespace da turma (mesmo padrão de `theme` / `municipality`), para não inventar bindings SDM inexistentes. Tipos de entidade (`Vehicle`, `Alert`, …) já estão no arquivo.

Atualizar `contrato/publica-consome.md`: o `@context` **passa a ser servido** pelo nginx do G1 (além do arquivo no GitHub).

## Seed

Arquivo: `g1-core/seed/app.py`.

- Variável de ambiente `NGSILD_CONTEXT_URL` com default interno `http://g1-context/context.jsonld`.
- Substituir o `CONTEXT` fixo do core ETSI por essa URL (string) em: entidades seedadas, CSR, subscriptions e PATCH de warm-up do QL.
- Entidades base do seed **não mudam** (Municipality, RoadSegment BR-101, WeatherObserved por tenant).
- CSR por tenant (já no main) permanece; só troca o `@context`.

### Tipos nas subscriptions QuantumLeap

Constante `QL_TYPES` em `app.py`, usada por `ensure_ql_subscription` no campo `entities`:

| Grupo | Tipos |
|---|---|
| Seed G1 | `Municipality`, `RoadSegment`, `WeatherObserved` |
| G2 (histórico Cockpit) | `TrafficFlowObserved`, `Vehicle`, `Alert`, `GtfsRoute`, `GtfsStop` |

Motivo: o G2 publica ônibus/alertas/fluxo no Orion; o histórico é entregável do G1 (`g1-core/seed`); o README da raiz reserva `g1-core/` e `contrato/` ao G1.

Subscriptions continuam **por tenant**, idempotentes (delete + create), endpoint `http://quantumleap:8668/v2/notify`.

## Verify

Arquivo: `g1-core/scripts/verify.sh`.

Acrescentar / ajustar:

1. `GET http://localhost:8008/context.jsonld` → HTTP 200 e corpo contendo ao menos um termo do contrato (ex.: `smartdatamodels.org` ou `corridor`).
2. PATCH (e leituras que enviam `@context`) usam a URL do contrato (`http://localhost:8008/context.jsonld`), não o core ETSI hard-coded.
3. `GET` da subscription QL do tenant `natal` contém `Vehicle` (prova de cobertura ampliada), sem exigir o G2 no ar.
4. Manter checagens atuais: Orions, Municipality, CSR por tenant, federação cruzada, histórico QL de WeatherObserved, Keycloak.

Variável opcional `CONTEXT_URL` (default `http://localhost:8008/context.jsonld`) para o script.

## Documentação operacional

### `g1-core/README.md`

- Diagrama Mermaid (mesmo fluxo da seção Arquitetura, versão enxuta).
- Porta `8008` e URLs do context.
- Exemplo de escrita com `"@context": "http://localhost:8008/context.jsonld"`.
- Exemplo de leitura com header `Link: <http://localhost:8008/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"`.
- Lista de tipos cobertos pelas subscriptions QL.
- Nota de migração: ambiente antigo no core ETSI precisa re-seed (`docker compose up -d --build` e reexecução do seed; se tipos expandirem errado, `down -v` e sobe de novo).

### README da raiz e `publica-consome.md`

Corrigir a frase de que **não há servidor local** de context. Passar a apontar: arquivo em `contrato/` + HTTP via G1 em `:8008`.

### Aviso à turma (texto entregável na implementação)

Um único bloco para WhatsApp/Docs cobrindo:

1. Context obrigatório: URL `http://localhost:8008/context.jsonld` (G2: `CONTEXT_MODE=contract` ou `NGSILD_CONTEXT_URL`).
2. Federação: CSR por tenant; consultas cruzadas exigem `NGSILD-Tenant` correto (já no main).
3. Termos novos no contrato (`corridor`, etc.).
4. QL agora historiará Vehicle / Alert / TrafficFlowObserved / GTFS quando publicados no Orion.

## Relação com o G2

O G2 já tem `CONTEXT_MODE=core|contract` e `NGSILD_CONTEXT_URL`. Após o G1 subir o nginx e o seed no contrato, o aviso pede `CONTEXT_MODE=contract` (ou a URL do nginx). **Não editar o PR #2** nesta entrega; adequação é do lado deles após o aviso.

`refRoadSegment` para Prudente (`urn:ngsi-ld:RoadSegment:Natal:PrudenteDeMorais`) continua sem entidade seedada — pendência explícita fora desta spec.

## Critérios de pronto

1. Spec e plan gravados em `g1-core/docs/superpowers/`.
2. Após implementação: `docker compose up -d --build` → logs do seed com `SEED_OK`.
3. `./scripts/verify.sh` → `VERIFY_OK` (context + sub QL + federação).
4. READMEs e `publica-consome.md` atualizados com diagrama/URL.
5. Texto de aviso à turma disponível (README ou bloco no plan/spec).
6. Nenhum arquivo fora de `g1-core/`, `contrato/` e docs superpowers (exceto README da raiz).

## Riscos e migração

| Risco | Mitigação |
|---|---|
| Dados antigos expandidos no core ETSI misturados com contrato | Documentar re-seed / `down -v` |
| G2 ainda em `CONTEXT_MODE=core` | Aviso claro; até alinharem, consultas com context do contrato podem não ver entidades G2 antigas |
| nginx sobe depois do seed | `depends_on` + healthcheck HTTP no context |
| Orion não resolve URL interna do context | Seed usa hostname Docker `g1-context`; verify usa `localhost:8008` |
