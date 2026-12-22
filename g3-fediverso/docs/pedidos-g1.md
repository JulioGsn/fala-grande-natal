# Pedidos do G3 ao G1 (e combinados com G4 e G5)

Responsável: Welkson (G3) · 15/12/2026 · revisto em 16/12/2026 após o merge do G1 (`9734dbb`)

**Atualização de 17/12/2026 (commit `f71a90c`):** o G1 atendeu os itens 1, 2, 7 e 9, e o 8 já estava resolvido. Continuam abertos os itens 3 a 6, sobre `PolicyRecommendation`, que dependem de G4 e G5.

**Atualização de 19/12/2026:** o item 5 funciona com o G5, e o 6 está resolvido (valores confirmados; a devolutiva lê os 5 tenants). No item 4, bastam os ids em `evidence`, sem criar `sourceReports`. Falta o G1 incluir `citizenResponse` e `affectedMunicipalities` no schema e no `@context`, e tratar o `scope`, que o Orion 1.14 descarta ao gravar.

**Atualização de 21/12/2026: todos os itens estão resolvidos.** O G1 incluiu `citizenResponse`, `affectedMunicipalities` e `sourceReports` no contrato e trocou `scope` por `scopeLevel`. No item 4 valeu `sourceReports`, e não `evidence`: é onde o G4 publica os ids desde o PR #16 (a devolutiva lê os dois). O PEP do G1 fica só em observação, a pedido do G3, para não atrapalhar a demo.

Contexto: lemos `contrato/` do repositório central (commit `c3a488c`) e validamos o esboço do `CitizenReport` contra o schema. Os pedidos abaixo seguem o roteiro do README: tipo afetado, tipo de atributo, obrigatório ou opcional, quem publica e quem consome, e um payload de exemplo em NGSI-LD normalized.

| # | Tipo afetado | Pedido | Decide |
|---|---|---|---|
| 1 | `CitizenReport` | Aceitar atributos extras do G3 (**parcial**: `refRoadSegment` entrou) | G1 |
| 2 | `CitizenReport` | Regra de `location` para relato sem local | G1 e G4 |
| 3 | `PolicyRecommendation` | Lista de municípios afetados | G1 e G4 |
| 4 | `PolicyRecommendation` | Referência aos `CitizenReport` de origem | G1 e G4 |
| 5 | `PolicyRecommendation` | Campo com o texto de resposta ao cidadão | G1 e G5 |
| 6 | `PolicyRecommendation` | Tenant onde a recomendação é gravada e valores do `status` | G4 e G5 |
| 7 | `RoadSegment` e schemas | Nome do campo de município (**aberto**) | G1 |
| 8 | seed e federação | ~~Dúvidas sobre `@context` do seed e registrations~~ **resolvido em 16/12** | G1 |

---

## 1. CitizenReport: atributos extras do G3

- **Grupo:** G3 · **Operação:** atributos novos (opcionais) em `CitizenReport`
- **Publica:** G3 · **Consome:** G4, G5
- **Motivo:** o schema diz "base Open311" mas não usa nomes do Open311. Como aceita campos extras (`additionalProperties: true`), propomos acrescentar os abaixo, todos **opcionais**.

| Atributo | Tipo | Valores / formato | Uso |
|---|---|---|---|
| `service_request_id` | Property | texto (o mesmo hash do `id`) | identificador do Open311 |
| `requested_datetime` | Property | DateTime ISO 8601 | quando o relato foi feito |
| `status` | Property | `open` ou `closed` | ciclo do relato; passa a `closed` na devolutiva |
| `address_string` | Property | texto livre | endereço ou via citada no relato |
| `reporterPseudonym` | Property | hash com salt | autor pseudonimizado (LGPD) |
| `refRoadSegment` | Relationship | `urn:ngsi-ld:RoadSegment:...` | liga o relato ao trecho da via |

Fora do `CitizenReport` por LGPD: `email`, `first_name`, `last_name`, `phone`, `account_id`, `device_id` e `media_url`.

Pedido ao G1: incluir os termos no `@context` e citar os extras no schema (como opcionais).

**Situação em 16/12:** `refRoadSegment` entrou no `@context` (e `status` já existia). Faltam `service_request_id`, `requested_datetime`, `address_string` e `reporterPseudonym`, que hoje caem no `@vocab` default do core, e a menção aos extras no schema.

```json
{
  "id": "urn:ngsi-ld:CitizenReport:3f9a0c",
  "type": "CitizenReport",
  "theme": {"type": "Property", "value": "transito"},
  "description": {"type": "Property", "value": "Ônibus parado há 40 min na BR-101 sentido Natal"},
  "channel": {"type": "Property", "value": "fediverse"},
  "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
  "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.263, -5.916]}},
  "service_request_id": {"type": "Property", "value": "3f9a0c"},
  "requested_datetime": {"type": "Property", "value": {"@type": "DateTime", "@value": "2026-12-20T07:42:00Z"}},
  "status": {"type": "Property", "value": "open"},
  "address_string": {"type": "Property", "value": "BR-101 sentido Natal, Parnamirim"},
  "reporterPseudonym": {"type": "Property", "value": "a81c5e"},
  "refRoadSegment": {"type": "Relationship", "object": "urn:ngsi-ld:RoadSegment:Parnamirim:BR101"}
}
```

(`id` e hashes abreviados no exemplo; na prática o `id` usa o sha256 completo.)

## 2. CitizenReport: `location` para relato sem local

- **Grupo:** G3 · **Operação:** decisão de regra sobre atributo existente (`location`, GeoProperty, obrigatório)
- **Problema:** posts do fediverso quase nunca trazem coordenadas, e o nosso gazetteer de bairros e vias não vai reconhecer todos os textos. Com `location` obrigatória, esses relatos ficariam de fora.
- **Proposta:** quando não houver local reconhecido, o G3 grava o **centroide do `Municipality`** (já é aproximado, o que ajuda na LGPD) e deixa `address_string` vazio. Quando houver local reconhecido, as coordenadas saem arredondadas a 3 casas decimais (cerca de 100 m).
- **Pergunta ao G1 e G4:** vocês aceitam o centroide? O G4 precisa saber distinguir "local de verdade" de "centroide" ao correlacionar. Sugestão: presença ou ausência de `address_string` e `refRoadSegment`.

## 3. PolicyRecommendation: lista de municípios afetados

- **Grupo:** G3 (precisa para a devolutiva) · **Operação:** atributo novo ou mudança de `municipality`
- **Publica:** G4 · **Consome:** G5, G3
- **Problema:** hoje `municipality` é um único Relationship, mas `scope` pode ser `inter` (vários municípios). Sem a lista, o bot não sabe em quais instâncias publicar a resposta.
- **Proposta:** `affectedMunicipalities`, Relationship com `object` em lista (NGSI-LD 1.6) ou um Relationship por município com `datasetId`, conforme o que o Orion-LD 1.14 aceitar. **Obrigatório**; com `scope = intra` tem um elemento.
- **Pergunta ao G1:** qual forma o Orion-LD 1.14 aceita bem? Mantemos o `municipality` atual como município principal?

```json
{
  "id": "urn:ngsi-ld:PolicyRecommendation:br101-2026-12-20",
  "type": "PolicyRecommendation",
  "scope": {"type": "Property", "value": "inter"},
  "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
  "affectedMunicipalities": {
    "type": "Relationship",
    "object": ["urn:ngsi-ld:Municipality:Parnamirim", "urn:ngsi-ld:Municipality:Natal"]
  }
}
```

## 4. PolicyRecommendation: referência aos relatos de origem

- **Grupo:** G3 · **Operação:** atributo novo (Relationship) ou formalizar o uso de `evidence`
- **Publica:** G4 · **Consome:** G3, G5
- **Problema:** `evidence` é uma lista de textos sem dizer o que contém. Para responder na thread certa, o G3 precisa dos `id` dos `CitizenReport` usados na recomendação (o mapeamento de cada relato para o post original fica privado no bot, por LGPD).
- **Proposta:** `sourceReports`, Relationship com lista de `urn:ngsi-ld:CitizenReport:...`. **Obrigatório** quando a recomendação nasce de relatos. `evidence` continua para outras evidências (alertas, fluxo etc.).
- **Pergunta ao G4:** vocês já guardam os IDs dos relatos usados? Cabe em `evidence` se preferirem, desde que fique documentado que são `id` de `CitizenReport`.

```json
"sourceReports": {
  "type": "Relationship",
  "object": ["urn:ngsi-ld:CitizenReport:3f9a0c", "urn:ngsi-ld:CitizenReport:77be12"]
}
```

## 5. PolicyRecommendation: texto de resposta ao cidadão

- **Grupo:** G3 · **Operação:** atributo novo (Property, texto)
- **Publica:** G5 (texto aprovado pelo gestor, e pode partir de uma sugestão do G4) · **Consome:** G3
- **Motivo:** a regra do projeto é "nada vai ao cidadão sem aprovação". O bot só pode publicar texto que um gestor aprovou, então precisa de um campo separado de `summary`, que é o texto interno da recomendação.
- **Proposta:** `citizenResponse`, Property com texto. **Obrigatório quando `status = aprovada`**, ausente nos demais casos. O G3 não publica nada se o campo estiver vazio.
- **Limite sugerido:** até 400 caracteres, que cabem no post do Mastodon (500) com a menção ao município.

```json
"status": {"type": "Property", "value": "aprovada"},
"citizenResponse": {
  "type": "Property",
  "value": "Houve um acidente na BR-101 entre Parnamirim e Natal. A prefeitura reforçou a sinalização e o ônibus da linha 12 será desviado até as 10h."
}
```

## 6. PolicyRecommendation: tenant e valores de `status`

- **Grupo:** G3 · **Operação:** combinar (sem mudança de schema)
- **Pergunta ao G5:** o `status` será exatamente `emAnalise`, `aprovada` ou `rejeitada` (como está no schema)? O G3 só age em `aprovada`.
- **Pergunta ao G4 e G5:** em qual **tenant** uma recomendação intermunicipal é gravada? As subscrições do Orion-LD são por tenant, então o G3 criará uma subscrição em `PolicyRecommendation` com `status = aprovada` em cada tenant (`natal`, `parnamirim`, `saogoncalo`, `macaiba`, `extremoz`). Se vocês gravarem tudo em um tenant só, basta uma. Também precisamos saber se a mudança de status é um PATCH da mesma entidade (é o que esperamos) ou uma entidade nova.

## 7. Nome do campo de município

- **Grupo:** G3 · **Operação:** padronização (sem urgência)
- **Situação em 16/12:** ainda aberto. O G2 já usa `municipality`; o seed continua com `refMunicipality`, termo que nem está no `@context`.
- **Observação:** o `RoadSegment` publicado pelo seed usa `refMunicipality`, e os schemas de `CitizenReport`, `DiscussionSummary` e `PolicyRecommendation` usam `municipality`. Como o G3 liga `CitizenReport` a `RoadSegment` e a `Municipality`, é melhor escolher um nome só e documentar no `@context`.

## 8. Dúvidas sobre o seed e a federação

**Resolvido pelo G1 em 16/12** (commits `028ec5c` e `39fb9a7`): o seed grava com `http://g1-context/context.jsonld`, as registrations são por tenant e o `verify.sh` faz consulta cruzada. Texto original mantido abaixo como histórico.

Lemos o código do `g1-core` e queremos confirmar duas coisas antes de depender delas. Não rodamos a stack do G1 ainda, então são dúvidas e não bugs.

- **`@context` do seed.** O `seed/app.py` grava as entidades só com o contexto core do NGSI-LD, e não com `contrato/context.jsonld`. O Orion-LD guarda os tipos expandidos. Uma consulta `type=RoadSegment` feita com o contexto da turma encontra as entidades do seed? Se não, sugerimos gravar o seed com o contexto da turma.
- **Registrations da federação.** O seed cria as `csourceRegistrations` sem o header `NGSILD-Tenant`, ou seja, no tenant padrão, e as entidades ficam nos tenants `natal` e `parnamirim`. Uma consulta federada com `NGSILD-Tenant: natal` (sem `local=true`) alcança o broker Metro? O `verify.sh` só confere se o registro existe. Um teste de consulta cruzada por tenant ajudaria todos os grupos.

## 9. CrateDB não sobe em Mac com Apple Silicon (16/12/2026)

- **Grupo:** G3 · **Operação:** ajuste no `g1-core/docker-compose.yml`
- **Problema:** a imagem `crate:4.1.4` tem uma variante arm64 quebrada. O container sai com código 133 e `rosetta error: failed to open elf at /lib64/ld-linux-x86-64.so.2`, e por dependência nada mais sobe (Orion, QuantumLeap, seed).
- **Pedido:** acrescentar `platform: linux/amd64` ao serviço `crate-db`. Testamos assim e tudo funcionou (`SEED_OK`, consultas com o `@context`, federação por tenant e histórico no QuantumLeap). Em máquinas x86 a linha não muda nada.

