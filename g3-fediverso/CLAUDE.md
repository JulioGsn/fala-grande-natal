# CLAUDE.md — G3 · Fediverso cidadão ("Fala, Grande Natal!")

Responda e comente código em **português do Brasil**. Em shell, evite laços `for` quando houver alternativa (funções chamadas explicitamente, `xargs`, etc.).

Git: quando pedirem commit/push, fazer **sempre direto na `main`**, sem criar branch. Aqui isso vale para o fork (`origin`). Enviar algo ao repositório central (`upstream`) só se o usuário pedir.

## Onde estamos (retomar daqui)

- **Trabalho continua no monorepo da turma**, pasta `g3-fediverso/`. O repositório antigo (`ppgti-engsw3-g3`, em `~/Research/engsw3/g3-fediverso`) foi só o ponto de partida: não usar mais. Em 15/12/2026 todo o código e o estado local (`certs/`, `env/`, `data/`, `credenciais/`) foram movidos para cá, e a stack Mastodon subiu e federou normalmente a partir desta pasta.
- Repositório central: `github.com/raduanoliveira/fala-grande-natal` (upstream). Fork do usuário: `github.com/welkson/fala-grande-natal` (`origin`, por SSH). Clone local: `/Users/welkson/Research/fala-grande-natal`. O remoto `upstream` ainda não foi configurado.
- A raiz do monorepo tem `.gitignore` próprio que **não** cobre nossos segredos. O `g3-fediverso/.gitignore` cobre `certs/`, `data/` e `credenciais/`. **`env/` é versionado de propósito** desde 16/12/2026 (PoC acadêmica, pedido do usuário) para os colegas subirem a stack sem gerar segredos; não reutilizar esses segredos fora do ambiente local. Conferir com `git status` antes de commitar.
- Só mexer em `g3-fediverso/`. `contrato/` e `g1-core/` são do G1: mudança de schema ou `@context` vira **pedido no Docs do projeto** (seção do grupo ou "Pedidos ao G1"), não edição direta. Docs: https://docs.google.com/document/d/1KeN6VBO9b5P9a6g1peKhIYmDU5CA1Jj1OwXcUNKnkug/edit
- Feito: instâncias Mastodon federadas, contas, tokens. **Falta**: `ponte/`, webhook de devolutiva, `simulador/`, integração com o Orion do G1 (ver "Próximos passos").

## Contexto acadêmico

- Disciplina Engenharia de Software 3, doutorado PPGTI/IMD/UFRN. Profs. Frederico Lopes e Valerio Jr.
- Projeto final: plataforma FIWARE para a região metropolitana de Natal (Natal, Parnamirim, São Gonçalo do Amarante, Macaíba, Extremoz). Dura 4 semanas e envolve 5 grupos de 2 a 3 pessoas.
- **Regra de ouro:** nenhum grupo chama outro diretamente. Toda a integração passa pelo **Orion-LD** (NGSI-LD), com entidades e subscrições.
- Grupos:
  - G1: core FIWARE. Orion-LD, `@context`, JSON Schemas, QuantumLeap e Keycloak. É de outro grupo.
  - G2: trânsito. Publica GtfsRoute, GtfsStop, Vehicle, TrafficFlowObserved e Alert.
  - **G3 (nós): fediverso cidadão.**
  - G4: agentes de IA. Consome CitizenReport e dados de trânsito e publica DiscussionSummary e PolicyRecommendation.
  - G5: cockpit dos gestores. Aprova ou rejeita recomendações e publica `PolicyRecommendation.status`.
- Regras do professor:
  - simulador obrigatório;
  - LGPD: relatos pseudonimizados e localização aproximada;
  - humano no circuito: nada chega ao cidadão sem aprovação do gestor;
  - mudou o contrato, avisa a turma;
  - LLM local quando possível;
  - `docker compose up` sobe tudo, com README por grupo.
- Avaliação: conformidade NGSI-LD (30%), entrega do módulo (35%) e integração ponta a ponta na semana 4 (35%, nota da turma inteira).

## Entregáveis do G3

1. Canais federados ativos por município (ex.: `@natal`, `@parnamirim`).
2. Bot ActivityPub → NGSI-LD que publica `CitizenReport`.
3. Geolocalização e categorização inicial.
4. Devolutiva automática das propostas aprovadas.

Cronograma: S1 instâncias e contas · S2 bot → CitizenReport · S3 devolutiva automática · S4 ajustes da demo.

Demo final (crise na BR-101):
1. G2 alerta um acidente entre Parnamirim e Natal.
2. **G3:** cidadãos postam em @parnamirim e @natal com #trânsito → CitizenReport.
3. G4 correlaciona e recomenda.
4. G5 aprova.
5. **G3:** o bot publica a resposta nas duas instâncias.

## Estado atual da stack Mastodon

**Primeira subida real em 14/12/2026** (Mac arm64): as duas instâncias ficaram saudáveis e a federação funcionou nos dois sentidos.

- `docker-compose.yml`: duas instâncias **Mastodon v4.7.9**, Natal e Parnamirim, cada uma com web, streaming, sidekiq e o próprio redis. Também sobe Postgres 16 compartilhado (bancos `mastodon_natal` e `mastodon_parnamirim`, auth `trust`), Mailpit (:8025) e Caddy (:443). A rede `fala` usa 172.16.0.0/24. O nome do projeto Compose é `g3-fediverso` (nome da pasta).
- `caddy/Caddyfile`: termina o TLS com `certs/fala.test.{crt,key}` e roteia `/api/v1/streaming*` para `*-streaming:4000` e o resto para `*-web:3000`.
- `scripts/01-certs.sh`: cria a CA local, o certificado SAN `*.fala.test` e o `certs/bundle.crt`, que junta as CAs da imagem do Mastodon à CA local.
- `scripts/02-secrets.sh`: gera `env/<cidade>.env` com `SECRET_KEY_BASE` e `ACTIVE_RECORD_ENCRYPTION_*`. Não sobrescreve arquivo existente.
- `scripts/03-bootstrap.sh` (aceita etapas como argumento: `vapid banco subir contas federacao`; sem argumento roda todas; `contas` é só para a primeira vez, pois zera `credenciais/` e falha se as contas existirem):
  - gera VAPID e roda `db:setup`;
  - sobe tudo e espera o `/health` via Caddy;
  - cria as contas `natal`, `maria`, `joao`, `parnamirim`, `ana` e `pedro` com `tootctl`;
  - gera tokens OAuth via `rails runner` com Doorkeeper e grava em `credenciais/tokens.env`, com variáveis no formato `NATAL_MARIA_TOKEN`;
  - faz o follow cruzado @natal ↔ @parnamirim via `rails runner` (ResolveAccountService + FollowService).
- `docs/secao-g3.md`: texto da seção G3 para o Google Docs (arquitetura, contrato, cronograma e checklist de pendências). **Precisa ser revisado** à luz do contrato real do G1 (abaixo).

### Decisões que fazem a federação local funcionar (não remover)

- **Mastodon é escolha do usuário** (preferência). Não propor troca por GoToSocial, mesmo que documentos do projeto ainda o citem.
- `ALLOWED_PRIVATE_ADDRESSES=172.16.0.0/24`. Sem ele, o Mastodon bloqueia saída para IP privado (`PrivateNetworkAddressError`).
- `certs/bundle.crt` montado como `/etc/ssl/certs/ca-certificates.crt` em web e sidekiq, mais `SSL_CERT_FILE`. ActivityPub exige HTTPS válido.
- O Caddy tem os aliases `natal.fala.test` e `parnamirim.fala.test` na rede Docker, então os domínios resolvem para ele também por dentro.
- `LOCAL_DOMAIN` não pode mudar após o primeiro boot. Os segredos não podem mudar depois de criados.

### Ambiente e resultados da primeira execução

- Runtime: **Docker Desktop** (OrbStack não está instalado). VM com 4 CPUs e 5,8 GB de RAM; a stack Mastodon usa cerca de 2 GB. A stack do G1 ainda não foi medida junto: pode ser preciso aumentar a memória do Docker Desktop.
- Riscos que **não** se confirmaram: as imagens `mastodon(-streaming):v4.7.9` têm arm64, os snippets de `rails runner` funcionam na 4.7.9 e o TLD `.test` não foi rejeitado.
- Erros esperados nos logs da primeira subida: `connection refused` no Caddy antes de o web responder e `database ... does not exist` no Postgres durante o `db:setup`.

### Armadilhas já corrigidas (não regredir)

- O `openssl` do macOS é LibreSSL e gera CA sem extensões (nem `CA:TRUE`), recusada por navegador e Python 3.13+. Por isso o `01-certs.sh` declara as extensões explicitamente.
- O `bash` do macOS é 3.2: expandir array vazio com `set -u` quebra. Usar `${arr[@]+"${arr[@]}"}`.

### Como testar sem `/etc/hosts`

- `curl --cacert certs/ca.crt --resolve natal.fala.test:443:127.0.0.1 https://natal.fala.test/...`, com os tokens de `credenciais/tokens.env`.

### Pendências no host (quem roda é o usuário, pedem sudo)

- `echo '127.0.0.1 natal.fala.test parnamirim.fala.test' | sudo tee -a /etc/hosts`
- `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain certs/ca.crt`
- Ainda não confirmado se já foram executados.
- A porta 443 está aberta na rede local. Para restringir ao Mac, usar `'127.0.0.1:443:443'` no compose (ainda não aplicado).

## O que o G1 entregou (análise em 15/12/2026, commit `c3a488c`; revista em 16/12/2026 após o merge `9734dbb`)

**Como conectar** (README da raiz e `g1-core/README.md`): dois brokers Orion-LD 1.14.0 com tenant por município (header `NGSILD-Tenant`, sempre minúsculo).

| Município | URL no host | Tenant |
|---|---|---|
| Natal | `http://localhost:1026` | `natal` |
| Parnamirim | `http://localhost:1027` | `parnamirim` |
| São Gonçalo, Macaíba, Extremoz | `http://localhost:1027` | `saogoncalo`, `macaiba`, `extremoz` |

Headers: `Content-Type: application/ld+json` e `Accept: application/ld+json`. QuantumLeap em :8668 (header `Fiware-Service` = tenant), Keycloak em :8080 (o Orion **não exige** token), CrateDB em :4200. Rede Docker: `fala-g1`, com serviços `orion-natal:1026` e `orion-metro:1026` (porta interna 1026 nos dois). Sobe com `cd g1-core && docker compose up -d --build` (esperar `SEED_OK` nos logs do `seed`). Não há conflito de portas com a nossa stack (443 e 8025) nem com o G2 (8002).

**Contrato** (`contrato/`): `context.jsonld`, servido pelo nginx `g1-context` do G1 (desde 16/12). No `@context` e no header `Link` enviados ao Orion, usar **sempre** `http://g1-context/context.jsonld` (quem baixa é o Orion, de dentro da rede `fala-g1`); `http://localhost:8008/context.jsonld` é só para ler no host. O core ETSI também é servido localmente (`ngsi-ld-core-context.jsonld`). A URL raw do GitHub **não deve mais ser usada** (aviso do G1 em 16/12). Na leitura, o header `Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"` é obrigatório, senão a consulta não acha os tipos do contrato. Ao atualizar o `g1-core` depois de um pull: `cd g1-core && docker compose down -v && docker compose up -d --build` (apaga só os bancos do G1). Além disso: `schemas/` (CitizenReport, DiscussionSummary, PolicyRecommendation) e `publica-consome.md`. Seed publica em cada tenant `Municipality`, `RoadSegment` e `WeatherObserved`, com IDs como `urn:ngsi-ld:Municipality:Parnamirim` e `urn:ngsi-ld:RoadSegment:Parnamirim:BR101` (slugs: `Natal`, `Parnamirim`, `SaoGoncalo`, `Macaiba`, `Extremoz`).

### Divergências entre o contrato do G1 e o nosso plano (resolver antes de codar a ponte)

1. **Nomes dos campos.** O schema do `CitizenReport` exige `theme`, `municipality` (Relationship), `location`, `channel` e `description`. Nosso esboço anterior usava `service_code`/`refMunicipality` e **falha** na validação (conferido com `jsonschema`). O texto do schema diz "base Open311", mas nenhum campo é do Open311. Como `additionalProperties` é `true`, dá para manter os campos Open311 como extras opcionais.
2. **`theme`** é enum: `transito`, `transporte`, `saude`, `seguranca`, `outro` (sem acento). `#onibus` mapeia para `transporte`.
3. **`location` é obrigatória.** Posts sem local reconhecido precisam de fallback (ex.: centroide do `Municipality`, já arredondado, o que também serve à LGPD). Decidir.
4. **IDs com maiúscula** (`Municipality:Parnamirim`, `RoadSegment:Parnamirim:BR101`). Nosso esboço usava minúsculas e `br101-km95`: não existe segmento por km, só um `RoadSegment` BR101 por município, posicionado no centroide.
5. **`PolicyRecommendation` não cobre a devolutiva**: `municipality` é um único Relationship (sem lista de afetados, ainda que `scope` possa ser `inter`), `evidence` é lista de strings sem dizer que são IDs de `CitizenReport`, e **não há campo com o texto de resposta aprovado**. Status do G5: `emAnalise`, `aprovada`, `rejeitada` (nossos exemplos antigos usavam `pending`/`approved`/`rejected`).
6. **Subscrições são por tenant**: para ouvir `PolicyRecommendation` aprovada, criar uma subscrição em cada tenant que G4/G5 usarem (5 no total). Não assumir que a federação propaga subscrições.
7. **Inconsistência interna do G1** (ainda aberta em 16/12): o `RoadSegment` do seed usa `refMunicipality` (termo que nem está no `@context`), enquanto os schemas e o G2 usam `municipality`.
8. **Extras do `CitizenReport` no `@context`** (16/12): só `refRoadSegment` entrou (e `status` já existia). `service_request_id`, `requested_datetime`, `address_string` e `reporterPseudonym` ainda caem no `@vocab` default; continuam pedidos ao G1.

### Suspeitas sobre o G1 (resolvidas pelo G1 em 16/12/2026, commits `028ec5c` e `39fb9a7`)

- O seed agora grava com o `@context` da turma (`NGSILD_CONTEXT_URL`, default `http://g1-context/context.jsonld`).
- As `csourceRegistrations` são criadas por tenant, e o `verify.sh` faz consulta cruzada Natal↔Metro. Consulta federada exige o `NGSILD-Tenant` do município alvo.
- O QuantumLeap passou a historiar também `CitizenReport`, `DiscussionSummary` e `PolicyRecommendation` (e os tipos do G2). Nada a fazer do nosso lado.
- **Testado em 16/12/2026** (G1 e G3 juntos no Mac):
  - consulta com `Link` do contrato acha `Municipality`/`RoadSegment` do seed; **sem o `Link` volta vazio**;
  - federação por tenant funciona nos dois sentidos (Parnamirim pelo :1026, Natal pelo :1027);
  - `CitizenReport` do esboço passou no `jsonschema`, upsert no tenant `parnamirim` deu 201, voltou com todos os campos (extras inclusive, via `@vocab`), saiu na consulta federada, no filtro `q=theme=="transito"` + `georel=near` e no QuantumLeap (`Fiware-Service: parnamirim`). A entidade de teste foi apagada do Orion; o histórico dela continua no QL.
- **Problema no Mac arm64:** a imagem `crate:4.1.4` tem uma variante arm64 quebrada (`rosetta error: failed to open elf at /lib64/ld-linux-x86-64.so.2`), e o `g1-core` não sobe. Contorno sem mexer na pasta do G1: um override com `services: crate-db: platform: linux/amd64`, passado com `docker compose -f docker-compose.yml -f <override> up -d --build`. Pedido ao G1 para pôr o `platform` no compose deles.
- Memória com G1 + G3 no ar: cerca de 2,1 GB do G1 (Keycloak 1,1 GB, CrateDB 0,7 GB) + 2,2 GB do G3, de 5,8 GB da VM. Com G2 e G4 juntos, deve ser preciso aumentar a memória do Docker Desktop.

### O que o G2 publica e nos interessa (merge de 16/12/2026)

- Na crise da BR-101 (`POST http://localhost:8002/scenario/br101_crisis`), publica `Alert` `urn:ngsi-ld:Alert:Parnamirim:BR101-acidente` na divisa Parnamirim/Natal (`[-35.236, -5.8865]`) e `TrafficFlowObserved:<Município>:BR101` ligados a `RoadSegment:<Município>:BR101` por `refRoadSegment`.
- Usa `municipality` (Relationship) e `@context` `http://g1-context/context.jsonld`, igual ao que planejamos.
- Entra na rede `fala-g1` como externa, o mesmo modelo previsto para a ponte e o webhook. O `simulador/` pode disparar o cenário do G2 antes de postar.

## Próximos passos do G3

1. **`ponte/` — bot de ingestão (Python + Mastodon.py):**
   - Um token por instância, ouvindo `stream_hashtag(tag, local=True)` para não duplicar posts federados. Fallback por polling em `/api/v1/timelines/tag/:tag` com `since_id`.
   - Também ouve as menções às contas oficiais (notificações).
   - Grava no Orion-LD do G1 por upsert (`POST /ngsi-ld/v1/entityOperations/upsert`), com `NGSILD-Tenant` do município (Natal em :1026, os demais em :1027) e `"@context": "http://g1-context/context.jsonld"` (nunca `localhost:8008`).
   - ID idempotente: `urn:ngsi-ld:CitizenReport:<sha256(uri do status)>`.
   - `theme` por hashtag e palavras-chave, com e sem acento: `#transito`/`#trânsito`, `#onibus`, `#saude`, `#seguranca`. Classificação por LLM é tarefa do G4.
   - Geolocalização por gazetteer de bairros e vias; `RoadSegment` do G1 só existe como BR101 por município.
   - LGPD:
     - autor só como hash com salt;
     - coordenadas arredondadas a 3 casas decimais;
     - não publicar handle nem texto com menções a pessoas;
     - o mapeamento CitizenReport → status original fica num SQLite privado do bot, nunca no Orion.
2. **Webhook de devolutiva (FastAPI):**
   - Subscrição NGSI-LD em `PolicyRecommendation` com `status = aprovada`, uma por tenant.
   - Responder nas threads originais e postar em @natal e @parnamirim.
   - O bot só publica o texto aprovado pelo gestor (campo ainda inexistente, ver divergência 5).
3. **`simulador/`:** roteiro da demo da BR-101 postando com as contas de cidadãos. Serve também aos outros grupos para testar desde a semana 2.
4. **Integrar ao compose.** O Orion-LD do G1 já existe, então o `docker-compose.orion-dev.yml` só vale se o G1 não estiver de pé. Para os containers do G3 alcançarem o Orion (e o Orion chamar nosso webhook), entrar na rede externa `fala-g1` (`networks: fala-g1: {external: true}`) ou usar `host.docker.internal`. A rede `fala-g1` só existe com o G1 no ar.

### Esboço do CitizenReport (válido no schema do G1, conferido em 15/12/2026)

Obrigatórios do contrato + extras da turma/Open311. `service_request_id`, `requested_datetime`, `status`, `address_string`, `reporterPseudonym` e `refRoadSegment` são extras (decisão a confirmar com o G1). Por LGPD, nunca usar `email`, `first_name`, `last_name`, `phone`, `account_id`, `device_id` nem `media_url`.

```json
{
  "id": "urn:ngsi-ld:CitizenReport:<sha256>",
  "type": "CitizenReport",
  "theme": {"type": "Property", "value": "transito"},
  "description": {"type": "Property", "value": "Ônibus parado há 40 min na BR-101 sentido Natal"},
  "channel": {"type": "Property", "value": "fediverse"},
  "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
  "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.263, -5.916]}},
  "service_request_id": {"type": "Property", "value": "<sha256>"},
  "requested_datetime": {"type": "Property", "value": {"@type": "DateTime", "@value": "2026-12-20T07:42:00Z"}},
  "status": {"type": "Property", "value": "open"},
  "address_string": {"type": "Property", "value": "BR-101 sentido Natal, Parnamirim"},
  "reporterPseudonym": {"type": "Property", "value": "<hash>"},
  "refRoadSegment": {"type": "Relationship", "object": "urn:ngsi-ld:RoadSegment:Parnamirim:BR101"}
}
```

### Pedidos pendentes (vão pelo Docs, para o G1 atualizar `contrato/`)

- **G4/G1:** `PolicyRecommendation` com lista de municípios afetados e referência explícita aos `CitizenReport` de origem.
- **G5/G1:** campo com o texto de resposta ao cidadão, aprovado pelo gestor, e confirmar o enum `emAnalise`/`aprovada`/`rejeitada`.
- **G1:** pôr no `@context` os extras do `CitizenReport` que faltam (`refRoadSegment` já entrou), a regra de `location` para relatos sem local e padronizar `refMunicipality` → `municipality` no `RoadSegment` do seed.
- ~~**G1:** contexto do seed e tenant das registrations~~ (resolvido em 16/12).
- Detalhe completo em `docs/pedidos-g1.md`.
