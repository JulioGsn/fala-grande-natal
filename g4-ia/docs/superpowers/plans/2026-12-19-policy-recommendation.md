# PolicyRecommendation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O G4 lê alertas e fluxo de trânsito do G2 e relatos do G3 em vários
tenants, correlaciona por corredor viário e publica `PolicyRecommendation` com
evidências rastreáveis para o G5 consumir.

**Architecture:** Quatro etapas isoladas — `coletar → correlacionar → redigir →
publicar`. A correlação é determinística e vive numa função própria com
assinatura fixa, que é o ponto de troca para a versão com LLM no futuro. O Groq
só redige o texto final e tem fallback. O I/O com o Orion sai do `webhook.py`
para um módulo próprio, reaproveitado pelos dois fluxos.

**Tech Stack:** Python 3.12, **somente biblioteca padrão** (o
`docker-compose.yml` roda `python:3.12-slim` sem `pip install`). Testes com
`unittest`. Orion-LD 1.14.0.

**Spec:** [`../specs/2026-12-19-policy-recommendation-design.md`](../specs/2026-12-19-policy-recommendation-design.md)

## Global Constraints

- Somente biblioteca padrão. Nenhuma dependência nova, nenhum `requirements.txt`.
- Testes rodam com `cd g4-ia && python3 -m unittest discover -v` e passam sem rede.
- `@context` e header `Link`: `http://g1-context/context.jsonld`, sempre.
- IDs publicados pelo G4 levam prefixo do grupo: `urn:ngsi-ld:<Tipo>:g4-...`.
- Nenhuma consulta ao Orion usa `local=true` (desliga a federação entre brokers).
- Atributo de escopo: nome vem de `SCOPE_ATTRIBUTE`, padrão `scopeLevel`. Valores
  `intra` e `inter`. Nunca `scope` — o Orion descarta em silêncio.
- `status` nasce `emAnalise`. Quem muda é o G5.
- Commits: Conventional Commits, descrição de 10 a 15 palavras, sem assinatura de IA.

## Review Focus

- **`evidence` com um único item volta como string, não lista.** Observado no
  Orion 1.14.0: `["teste"]` é relido como `"teste"`, e o G5 tipa `evidence` como
  `list[str]`. Garantir lista na leitura de volta. (Task 3)
- **`CitizenReport` sem `requested_datetime`** — o campo é opcional no schema. O
  filtro de janela deve cair para `createdAt` em vez de descartar ou quebrar. (Task 2)
- **`Alert` sem `corridor`** — o G2 sempre preenche, outro publicador pode não
  preencher. Deve ser ignorado, não derrubar a correlação. (Task 2)
- **Tenant fora do ar** — um broker inacessível não pode abortar a coleta dos
  outros; a recomendação sai com o que deu para ler. (Task 1)
- **Groq devolve texto vazio ou erro** — `summary` tem `minLength: 1` no schema;
  o fallback precisa entrar e a recomendação ser publicada mesmo assim. (Task 4)

---

## File Structure

| Arquivo | Responsabilidade |
|---|---|
| `g4-ia/orion.py` (criar) | Falar com o Orion: montar request, paginar, coletar por tenant, publicar entidade |
| `g4-ia/correlation.py` (criar) | A regra. `Candidate` + `correlate()`. Ponto de troca A↔B |
| `g4-ia/recommendation.py` (criar) | Montar a entidade `PolicyRecommendation` e redigir o texto |
| `g4-ia/webhook.py` (modificar) | Handler HTTP; passa a importar de `orion.py` e ganha a rota nova |
| `g4-ia/tests/` (criar) | `test_correlation.py`, `test_recommendation.py`, `test_orion.py` |

---

### Task 1: I/O com o Orion e coleta multi-tenant

Extrai o I/O que hoje vive no `webhook.py` e acrescenta a coleta em vários
tenants, sem `local=true`.

**Files:**
- Create: `g4-ia/orion.py`
- Create: `g4-ia/tests/__init__.py`, `g4-ia/tests/test_orion.py`
- Modify: `g4-ia/webhook.py` — remover `broker_request`, `broker_items`,
  `CONTEXT_URL`; importar de `orion`; tirar `local="true"` de
  `sync_citizen_reports` ([webhook.py:193](../../webhook.py))

**Interfaces:**
- Consumes: nada.
- Produces:
  - `CONTEXT_URL: str`
  - `broker_request(broker_uri, tenant, path, *, method="GET", payload=None)` — comportamento idêntico ao atual
  - `broker_items(broker_uri, tenant, resource, **filters)` — gerador paginado
  - `collect(broker_uri, tenants: list[str], types: list[str]) -> dict[str, list[dict]]`
    — chave é o tipo, valor são as entidades de todos os tenants, cada uma com a
    chave extra `"_tenant"`
  - `upsert_entity(broker_uri, tenant, entity: dict) -> int` — POST; em 409, faz
    `PATCH /entities/{id}/attrs`. Devolve o status HTTP final.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_collect_nao_usa_local_true(self):
    # fake urlopen registra as URLs pedidas
    orion.collect("http://b", ["natal", "parnamirim"], ["Alert"])
    for url in self.urls_pedidas:
        self.assertNotIn("local=true", url)

def test_collect_marca_o_tenant_de_origem(self):
    resultado = orion.collect("http://b", ["natal", "parnamirim"], ["Alert"])
    self.assertEqual(
        {e["_tenant"] for e in resultado["Alert"]}, {"natal", "parnamirim"}
    )

def test_collect_segue_com_tenant_fora_do_ar(self):
    # o fake levanta URLError para "parnamirim"
    resultado = orion.collect("http://b", ["natal", "parnamirim"], ["Alert"])
    self.assertEqual([e["_tenant"] for e in resultado["Alert"]], ["natal"])

def test_upsert_faz_patch_quando_ja_existe(self):
    # o fake devolve 409 no POST
    status = orion.upsert_entity("http://b", "natal", {"id": "urn:x", "type": "T"})
    self.assertEqual(self.ultimo_metodo, "PATCH")
    self.assertEqual(self.ultimo_path, "entities/urn:x/attrs")
    self.assertEqual(status, 204)
```

Dublê de `urllib.request.urlopen` via `unittest.mock.patch` em `orion.urlopen`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd g4-ia && python3 -m unittest tests.test_orion -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'g4-ia.orion'` (ou `AttributeError`)

- [ ] **Step 3: Criar `g4-ia/orion.py`**

Mover `broker_request`, `broker_items` e `CONTEXT_URL` do `webhook.py` sem alterar
comportamento. Escrever `collect` e `upsert_entity` com as assinaturas acima.
`collect` captura `OSError` e `ValueError` por tenant, registra em log e continua.
No `PATCH` o id vai `quote(entity_id, safe=":")`, como já se faz em
`ensure_subscription`.

- [ ] **Step 4: Ajustar o `webhook.py`**

Trocar as definições por `from orion import CONTEXT_URL, broker_items, broker_request`
e remover `local="true"` da chamada em `sync_citizen_reports`.

- [ ] **Step 5: Rodar os testes e subir o webhook para ver que não quebrou**

Run: `cd g4-ia && python3 -m unittest discover -v`
Expected: PASS
Run: `cd g4-ia && python3 -c "import webhook"`
Expected: sem erro de import

- [ ] **Step 6: Commit**

```bash
git add g4-ia/orion.py g4-ia/tests/ g4-ia/webhook.py
git commit -m "refactor(g4-ia): extrai cliente Orion e coleta entidades em varios tenants"
```

---

### Task 2: A regra de correlação

**Files:**
- Create: `g4-ia/correlation.py`
- Create: `g4-ia/tests/test_correlation.py`

**Interfaces:**
- Consumes: as entidades no formato que `orion.collect` devolve.
- Produces:
  - `@dataclass Candidate` com: `corridor: str`, `municipality: str` (URN),
    `municipalities: list[str]` (URNs, ordenado), `alerts: list[dict]`,
    `flows: list[dict]`, `reports: list[dict]`, `evidence: list[str]`,
    `scope_value: str` (`"intra"` ou `"inter"`)
  - `correlate(entities: dict[str, list[dict]], *, now: datetime, window_minutes: int = 30, speed_threshold: float = 20.0, min_reports: int = 2) -> list[Candidate]`

**Regra.** Agrupa `Alert` por `corridor`. Um candidato existe quando, na janela:
(1) há ao menos um `Alert` com `corridor`; (2) há `TrafficFlowObserved` do mesmo
corredor com `congested == True` **ou** `averageVehicleSpeed < speed_threshold`;
(3) há ao menos `min_reports` `CitizenReport` ligados — por `refRoadSegment`
presente entre os dos alertas e fluxos, ou, **só quando o relato não tem
`refRoadSegment`**, por `theme` em (`transito`, `transporte`) com `municipality`
entre os do corredor. Timestamp de cada entidade: `dateIssued` (Alert),
`dateObserved` (fluxo), `requested_datetime` (relato), caindo para `createdAt`, e
entidade sem nenhum dos dois conta como dentro da janela. `municipality` do
candidato é o do alerta mais severo (`critical > high > medium > low`), desempate
pelo `id` em ordem alfabética. `scope_value` é `inter` se `municipalities` tem
mais de um, senão `intra`. Saída ordenada por `corridor`.

**Evidências**, nesta ordem e nestes formatos exatos:

```
f"Alerta de {sub_category} na {corridor}, severidade {severity} ({alert_id})"
f"Velocidade média de {speed} km/h no trecho {name}, via congestionada ({flow_id})"
f"{n} relatos de cidadãos sobre {corridor} em {municipios}"   # municipios: nomes, ordenados, separados por " e "
```

- [ ] **Step 1: Escrever os testes que falham**

Fixtures espelhando o cenário real verificado em 19/12 (dois alertas BR-101 em
Parnamirim e Natal, dois fluxos congestionados a 13.1 e 10.6 km/h, cinco relatos
de BR-101, mais o ruído: relato da Prudente de Morais, um de saúde, um de
segurança, e um fluxo da Prudente a 42.5 km/h sem alerta).

```python
def test_cenario_br101_gera_um_candidato_inter(self):
    candidatos = correlate(self.entidades, now=self.agora)
    self.assertEqual(len(candidatos), 1)
    self.assertEqual(candidatos[0].corridor, "BR-101")
    self.assertEqual(candidatos[0].scope_value, "inter")

def test_prudente_sem_alerta_nao_vira_candidato(self):
    corredores = [c.corridor for c in correlate(self.entidades, now=self.agora)]
    self.assertNotIn("Av. Prudente de Morais", corredores)

def test_relatos_de_outro_corredor_e_de_outros_temas_ficam_de_fora(self):
    ids = {r["id"] for r in correlate(self.entidades, now=self.agora)[0].reports}
    self.assertNotIn("urn:ngsi-ld:CitizenReport:g4-nat-prudente-01", ids)
    self.assertNotIn("urn:ngsi-ld:CitizenReport:g4-nat-saude-01", ids)
    self.assertNotIn("urn:ngsi-ld:CitizenReport:g4-nat-seguranca-01", ids)

def test_municipality_vem_do_alerta_mais_severo(self):
    # o alerta de Parnamirim é "high", o de Natal rebaixado para "medium"
    candidato = correlate(self.entidades_natal_menos_severo, now=self.agora)[0]
    self.assertEqual(candidato.municipality, "urn:ngsi-ld:Municipality:Parnamirim")

def test_poucos_relatos_nao_viram_candidato(self):
    self.assertEqual(correlate(self.entidades_um_relato_so, now=self.agora), [])

def test_alerta_sem_corridor_e_ignorado_sem_quebrar(self):
    self.assertEqual(correlate({"Alert": [{"id": "urn:a", "type": "Alert"}]}, now=self.agora), [])

def test_relato_sem_requested_datetime_usa_createdAt(self):
    candidato = correlate(self.entidades_relato_so_com_createdAt, now=self.agora)[0]
    self.assertEqual(len(candidato.reports), 2)

def test_relato_antigo_fica_fora_da_janela(self):
    candidato = correlate(self.entidades_um_relato_de_ontem, now=self.agora)
    self.assertEqual(candidato, [])

def test_evidencias_no_formato_combinado(self):
    evidencias = correlate(self.entidades, now=self.agora)[0].evidence
    self.assertIn(
        "Alerta de trafficJam na BR-101, severidade high "
        "(urn:ngsi-ld:Alert:Parnamirim:BR101-acidente)", evidencias)
    self.assertIn(
        "5 relatos de cidadãos sobre BR-101 em Natal e Parnamirim", evidencias)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd g4-ia && python3 -m unittest tests.test_correlation -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implementar `Candidate` e `correlate` em `g4-ia/correlation.py`**

Função pura, sem rede. Leitura de atributo tolerante aos dois formatos de chave
(curta e expandida), reaproveitando o padrão de `report_attribute`
([webhook.py:237](../../webhook.py)) — vale extrair para cá e importar no
`webhook.py` se ficar duplicado.

- [ ] **Step 4: Rodar os testes**

Run: `cd g4-ia && python3 -m unittest tests.test_correlation -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add g4-ia/correlation.py g4-ia/tests/test_correlation.py
git commit -m "feat(g4-ia): correlaciona alertas, fluxo e relatos por corredor viario"
```

---

### Task 3: Montagem da entidade

**Files:**
- Create: `g4-ia/recommendation.py`
- Create: `g4-ia/tests/test_recommendation.py`

**Interfaces:**
- Consumes: `correlation.Candidate`.
- Produces:
  - `SCOPE_ATTRIBUTE: str` — de `os.environ`, padrão `"scopeLevel"`
  - `recommendation_id(candidate, now, window_minutes) -> str`
  - `build_entity(candidate: Candidate, summary: str, *, now: datetime, window_minutes: int = 30, model: str | None = None) -> dict`

**ID determinístico:** `urn:ngsi-ld:PolicyRecommendation:g4-{slug}-{carimbo}`.
`slug` é o corredor em minúsculas com tudo que não for letra ou número virando
`-` (`"BR-101"` → `br-101`, `"Av. Prudente de Morais"` → `av-prudente-de-morais`).
`carimbo` é `now` truncado para baixo no múltiplo de `window_minutes`, formato
`%Y%m%d%H%M`.

**Entidade:** `municipality` e `affectedMunicipalities` como `Relationship`
(o segundo com lista em `object`); `sourceReports` como `Relationship` com a
lista de ids dos relatos; `corridor`, `status` (`"emAnalise"`), `summary` e
`evidence` como `Property`; o escopo sob a chave `SCOPE_ATTRIBUTE`; `llmModel`
como `Property` quando `model` não é `None`; `@context` igual a `CONTEXT_URL`.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_id_e_estavel_dentro_da_mesma_janela(self):
    a = recommendation_id(self.candidato, datetime(2026,12,19,16,44, tzinfo=timezone.utc), 30)
    b = recommendation_id(self.candidato, datetime(2026,12,19,16,59, tzinfo=timezone.utc), 30)
    self.assertEqual(a, b)
    self.assertEqual(a, "urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630")

def test_id_muda_na_janela_seguinte(self):
    a = recommendation_id(self.candidato, datetime(2026,12,19,16,44, tzinfo=timezone.utc), 30)
    b = recommendation_id(self.candidato, datetime(2026,12,19,17,5, tzinfo=timezone.utc), 30)
    self.assertNotEqual(a, b)

def test_entidade_tem_todos_os_campos_exigidos_pelo_schema(self):
    entidade = build_entity(self.candidato, "texto", now=self.agora)
    for campo in ("id", "type", "municipality", "summary", "status", "evidence"):
        self.assertIn(campo, entidade)
    self.assertEqual(entidade["status"]["value"], "emAnalise")

def test_escopo_sai_sob_o_nome_configurado_e_nunca_como_scope(self):
    entidade = build_entity(self.candidato, "texto", now=self.agora)
    self.assertNotIn("scope", entidade)
    self.assertEqual(entidade["scopeLevel"]["value"], "inter")

def test_evidence_continua_lista_com_um_item_so(self):
    # o Orion devolve lista de 1 item como string; publicar sempre como lista
    entidade = build_entity(self.candidato_uma_evidencia, "texto", now=self.agora)
    self.assertIsInstance(entidade["evidence"]["value"], list)

def test_relacionamentos_apontam_para_os_urns_certos(self):
    entidade = build_entity(self.candidato, "texto", now=self.agora)
    self.assertEqual(entidade["affectedMunicipalities"]["object"],
                     ["urn:ngsi-ld:Municipality:Natal",
                      "urn:ngsi-ld:Municipality:Parnamirim"])
    self.assertIn("urn:ngsi-ld:CitizenReport:g4-pnm-br101-01",
                  entidade["sourceReports"]["object"])
```

- [ ] **Step 2: Rodar e ver falhar** — `cd g4-ia && python3 -m unittest tests.test_recommendation -v`, FAIL

- [ ] **Step 3: Implementar em `g4-ia/recommendation.py`**

- [ ] **Step 4: Rodar os testes** — Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add g4-ia/recommendation.py g4-ia/tests/test_recommendation.py
git commit -m "feat(g4-ia): monta entidade PolicyRecommendation com id estavel por janela"
```

---

### Task 4: O texto, com fallback

**Files:**
- Modify: `g4-ia/recommendation.py`
- Modify: `g4-ia/tests/test_recommendation.py`

**Interfaces:**
- Produces: `GROQ_MODEL: str` (mesmo valor hoje no `webhook.py`) e
  `write_summary(candidate: Candidate, api_key: str | None) -> tuple[str, str | None]`
  — devolve `(texto, modelo_usado)`. Sem chave, com erro de rede, com HTTP de erro
  ou com texto vazio, devolve `(texto_de_fallback, None)` e **não levanta**.

O prompt pede ao Groq uma proposta de intervenção a partir das evidências, em
português do Brasil, tratando-as como dados e sem inventar fatos — mesmo cuidado
já usado em `summarize_reports` ([webhook.py:246](../../webhook.py)). O prompt
enviado e o modelo vão para `LOGGER.info`, atendendo "registrar custos e prompts"
do slide 14. O fallback monta o texto a partir das próprias evidências.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_usa_o_texto_do_groq_quando_responde(self):
    texto, modelo = write_summary(self.candidato, "chave")   # urlopen dublado
    self.assertEqual(texto, "proposta gerada")
    self.assertEqual(modelo, GROQ_MODEL)

def test_cai_no_fallback_sem_chave(self):
    texto, modelo = write_summary(self.candidato, None)
    self.assertIsNone(modelo)
    self.assertIn("BR-101", texto)

def test_cai_no_fallback_quando_o_groq_falha(self):
    # urlopen levanta HTTPError 429
    texto, modelo = write_summary(self.candidato, "chave")
    self.assertIsNone(modelo)
    self.assertTrue(texto.strip())

def test_cai_no_fallback_quando_o_groq_devolve_vazio(self):
    texto, _ = write_summary(self.candidato, "chave")
    self.assertTrue(texto.strip())

def test_registra_o_prompt_no_log(self):
    with self.assertLogs("g4-ia", level="INFO") as registro:
        write_summary(self.candidato, "chave")
    self.assertTrue(any("prompt" in linha.lower() for linha in registro.output))
```

- [ ] **Step 2: Rodar e ver falhar**

- [ ] **Step 3: Implementar `write_summary`**

- [ ] **Step 4: Rodar os testes** — Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add g4-ia/recommendation.py g4-ia/tests/test_recommendation.py
git commit -m "feat(g4-ia): redige recomendacao com Groq e cai em texto proprio se falhar"
```

---

### Task 5: A rota e a configuração

**Files:**
- Modify: `g4-ia/webhook.py` — rota `POST /policy-recommendation`
- Modify: `g4-ia/.env.example`, `g4-ia/docker-compose.yml`, `g4-ia/README.md`

**Interfaces:**
- Consumes: `orion.collect`, `orion.upsert_entity`, `correlation.correlate`,
  `recommendation.build_entity`, `recommendation.write_summary`.
- Produces: `POST /policy-recommendation` → `200` com
  `{"candidatos": N, "publicadas": [ids]}`; `404` quando não há candidato;
  `503` sem `BROKER_URI`/`BROKER_TENANTS`.

Variáveis novas: `BROKER_TENANTS` (padrão `natal,parnamirim`), `SCOPE_ATTRIBUTE`
(padrão `scopeLevel`), `CORRELATION_WINDOW_MINUTES` (padrão `30`),
`CORRELATION_MIN_REPORTS` (padrão `2`), `CORRELATION_SPEED_THRESHOLD` (padrão `20`).
Todas entram no `.env.example` e no bloco `environment` do compose.

- [ ] **Step 1: Escrever o teste que falha**

```python
def test_rota_publica_e_responde_com_os_ids(self):
    # collect, write_summary e upsert_entity dublados
    status, corpo = self.post("/policy-recommendation")
    self.assertEqual(status, 200)
    self.assertEqual(corpo["publicadas"],
                     ["urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630"])

def test_rota_responde_404_sem_candidato(self):
    status, _ = self.post("/policy-recommendation")   # collect devolve vazio
    self.assertEqual(status, 404)
```

- [ ] **Step 2: Rodar e ver falhar**

- [ ] **Step 3: Implementar a rota e atualizar `.env.example`, compose e README**

O README ganha a seção da rota nova e a nota de que `scope` virou `scopeLevel`,
com o porquê em uma linha e link para o desenho.

- [ ] **Step 4: Rodar a suíte inteira**

Run: `cd g4-ia && python3 -m unittest discover -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add g4-ia/
git commit -m "feat(g4-ia): expoe rota que gera e publica PolicyRecommendation"
```

---

### Task 6: Verificação ponta a ponta no ambiente local

Sem teste automatizado: exercita o módulo contra o G1 e o G2 que já rodam na
máquina. Pré-requisito: `g1-core` e `g2-transito` de pé, cenário `br101_crisis`
disparado, relatos semeados.

- [ ] **Step 1: Subir o G4 apontando para o Orion local**

```bash
cd g4-ia && docker compose up -d --build && docker compose logs --tail 20
```

- [ ] **Step 2: Gerar a recomendação**

Run: `curl -s -X POST http://localhost:8004/policy-recommendation`
Expected: `200` com um id em `publicadas`

- [ ] **Step 3: Reler do Orion e conferir o que o G5 vai ver**

```bash
curl -s "http://localhost:1027/ngsi-ld/v1/entities?type=PolicyRecommendation" \
  -H 'NGSILD-Tenant: parnamirim' -H "Link: $LINK"
```

Conferir, na resposta: `scopeLevel` presente com `inter`; `evidence` é lista;
`status` é `emAnalise`; `sourceReports` traz só relatos de BR-101; nenhum relato
de saúde, segurança ou da Prudente de Morais.

- [ ] **Step 4: Rodar duas vezes e confirmar que não duplica**

Repetir o `POST` e conferir que a listagem continua com uma entidade só, agora
com `modifiedAt` mais recente.

- [ ] **Step 5: Confirmar o fallback**

Subir com `GROQ_API_KEY` vazia, gerar de novo, e conferir que a entidade sai com
`summary` preenchido e sem `llmModel`.

- [ ] **Step 6: Commit do registro da verificação**

```bash
git add g4-ia/README.md
git commit -m "docs(g4-ia): registra verificacao ponta a ponta no ambiente local"
```
