# G2 · Trânsito e Transporte Coletivo

Módulo de ingestão contínua (**tempo real** e **replay**) e simulação de cenários viários/transporte coletivo da Grande Natal, conectado diretamente aos brokers federados do **G1** (`orion-natal` e `orion-metro`) na rede Docker `fala-g1`.

> **Regra de ouro:** o G2 nunca chama G3, G4 ou G5 diretamente. Toda comunicação acontece via Orion-LD usando o contrato de `../contrato/context.jsonld`.

---

## Como subir integrado ao G1

### 1. Suba o núcleo do G1 (cria a rede `fala-g1` e os brokers)
```bash
cd g1-core
docker compose up -d --build
docker compose logs -f seed   # aguarde SEED_OK
```

### 2. Suba o G2
```bash
cd ../g2-transito
docker compose up -d --build
```

### 3. Acesse o painel de operação do G2
- Painel web: `http://localhost:8002`
- Documentação Swagger: `http://localhost:8002/docs`

---

## Entidades publicadas e roteamento no G1

| Município | Broker físico | `NGSILD-Tenant` | Entidades publicadas pelo G2 |
| :--- | :--- | :--- | :--- |
| Natal | `orion-natal:1026` (`localhost:1026`) | `natal` | `GtfsRoute`, `GtfsStop`, `Vehicle`, `TrafficFlowObserved`, `Alert` |
| Parnamirim | `orion-metro:1026` (`localhost:1027`) | `parnamirim` | `GtfsRoute`, `GtfsStop`, `Vehicle`, `TrafficFlowObserved`, `Alert` |
| São Gonçalo do Amarante | `orion-metro:1026` (`localhost:1027`) | `saogoncalo` | `GtfsRoute`, `GtfsStop`, `Vehicle`, `TrafficFlowObserved` |
| Macaíba | `orion-metro:1026` (`localhost:1027`) | `macaiba` | `GtfsRoute`, `GtfsStop`, `Vehicle`, `TrafficFlowObserved` |
| Extremoz | `orion-metro:1026` (`localhost:1027`) | `extremoz` | `GtfsRoute`, `GtfsStop`, `Vehicle`, `TrafficFlowObserved` |

Alinhamento semântico com o seed do G1:
- `municipality`: `Relationship` apontando para `urn:ngsi-ld:Municipality:<Slug>` (`Natal`, `Parnamirim`, `SaoGoncalo`, `Macaiba`, `Extremoz`).
- `refRoadSegment`: aponta para os `RoadSegment` semeados pelo G1 (`urn:ngsi-ld:RoadSegment:Natal:BR101`, `Parnamirim:BR101`, `SaoGoncalo:BR101`, `Macaiba:BR101`, `Extremoz:BR101`).
- `@context` / `Link`: `http://g1-context/context.jsonld` (padrão via `NGSILD_CONTEXT_URL`). Não use `localhost:8008` nesses headers — o Orion não alcança.

---

## Comandos rápidos de demonstração (Crise na BR-101)

```bash
# Disparar crise na BR-101 (Slide 13: acidente Parnamirim <-> Natal)
curl -X POST http://localhost:8002/scenario/br101_crisis

# Disparar problema intramunicipal em Natal (Slide 4: semáforo Av. Prudente)
curl -X POST http://localhost:8002/scenario/prudente_semaphore

# Voltar ao fluxo normal
curl -X POST http://localhost:8002/scenario/normal

# Alternar para modo Replay (reproduz data/replay_br101_crisis.jsonl)
curl -X POST http://localhost:8002/mode/replay
```

## Consultas diretas nos brokers do G1

O header `Link` é obrigatório para o Orion expandir o tipo curto (`Alert`, `Vehicle`, …) com o context da turma.

```bash
LINK='<http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"'

# Alertas da BR-101 em Natal (orion-natal:1026)
curl -s -H 'Accept: application/ld+json' -H "Link: $LINK" -H 'NGSILD-Tenant: natal' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Alert&local=true'

# Alertas da BR-101 em Parnamirim (orion-metro:1027)
curl -s -H 'Accept: application/ld+json' -H "Link: $LINK" -H 'NGSILD-Tenant: parnamirim' \
  'http://localhost:1027/ngsi-ld/v1/entities?type=Alert&local=true'

# Ônibus da Linha 54 em Parnamirim (orion-metro:1027)
curl -s -H 'Accept: application/ld+json' -H "Link: $LINK" -H 'NGSILD-Tenant: parnamirim' \
  'http://localhost:1027/ngsi-ld/v1/entities?type=Vehicle&local=true'
```
