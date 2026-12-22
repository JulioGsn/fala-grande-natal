# CLAUDE.md — G3 · Fediverso cidadão ("Fala, Grande Natal!")

Responda e comente código em **português do Brasil**. Em shell, evite laços `for` quando houver alternativa (funções chamadas explicitamente, `xargs`, etc.).

Git: quando pedirem commit/push, fazer **sempre direto na `main`**, sem criar branch. Aqui isso vale para o fork (`origin`). Enviar algo ao repositório central (`upstream`) só se o usuário pedir.

## Onde estamos (retomar daqui)

- **Trabalho continua no monorepo da turma**, pasta `g3-fediverso/`. O repositório antigo (`ppgti-engsw3-g3`, em `~/Research/engsw3/g3-fediverso`) foi só o ponto de partida: não usar mais. Em 15/12/2026 todo o código e o estado local (`certs/`, `env/`, `data/`, `credenciais/`) foram movidos para cá, e a stack Mastodon subiu e federou normalmente a partir desta pasta.
- Repositório central: `github.com/raduanoliveira/fala-grande-natal` (upstream). Fork do usuário: `github.com/welkson/fala-grande-natal` (`origin`, por SSH). Clone local: `/Users/welkson/Research/fala-grande-natal`. O remoto `upstream` ainda não foi configurado.
- A raiz do monorepo tem `.gitignore` próprio que **não** cobre nossos segredos. O `g3-fediverso/.gitignore` cobre `certs/`, `data/` e `credenciais/`. **`env/` é versionado de propósito** desde 16/12/2026 (PoC acadêmica, pedido do usuário) para os colegas subirem a stack sem gerar segredos; não reutilizar esses segredos fora do ambiente local. Conferir com `git status` antes de commitar.
- Só mexer em `g3-fediverso/`. `contrato/` e `g1-core/` são do G1: mudança de schema ou `@context` vira **pedido no Docs do projeto** (seção do grupo ou "Pedidos ao G1"), não edição direta. Docs: https://docs.google.com/document/d/1KeN6VBO9b5P9a6g1peKhIYmDU5CA1Jj1OwXcUNKnkug/edit
- Feito: instâncias Mastodon federadas, contas, tokens, `ponte/` e `simulador/` (18/12/2026). Devolutiva validada no ambiente local com o cockpit do G5 (19/12) e ciclo completo local com a recomendação do G4 (21/12). **Falta** o ensaio na nuvem com os cinco grupos e a instalação em outra máquina.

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

- `docker-compose.yml`: duas instâncias **Mastodon v4.7.9**, Natal e Parnamirim, cada uma com web, streaming, sidekiq e o próprio redis. Também sobe Postgres 16 compartilhado (bancos `mastodon_natal` e `mastodon_parnamirim`, auth `trust`), Mailpit (:8025) e Caddy (:443). A rede `fala` usa 172.16.0.0/24, com `ip_range` 172.16.0.128/25 para os IPs automáticos. O nome do projeto Compose é `g3-fediverso` (nome da pasta).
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
- O Caddy tem IP fixo (`.10`). Sem o `ip_range`, outro container pegava esse endereço numa instalação do zero (`Address already in use`). Achado e corrigido em 18/12/2026, testando numa cópia limpa.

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
3. **`location` é obrigatória.** Sem local reconhecido, vai o centroide do `Municipality`, sem `address_string` nem `refRoadSegment` (regra aceita pelo G1 em 17/12, está no schema).
4. **IDs com maiúscula** (`Municipality:Parnamirim`, `RoadSegment:Parnamirim:BR101`). Nosso esboço usava minúsculas e `br101-km95`: não existe segmento por km, só um `RoadSegment` BR101 por município, posicionado no centroide.
5. **`PolicyRecommendation` (21/12):** `citizenResponse`, `affectedMunicipalities` e `sourceReports` estão no contrato, e `scopeLevel` substituiu `scope` (que o Orion 1.14 descartava). Recomendações gravadas antes da inclusão dos termos têm nomes expandidos antigos: recriar. O G1 deixa `CitizenReport` fora da federação e o PEP só em observação (pedido do G3, para não atrapalhar a demo).
6. **Tudo é por tenant**, inclusive as consultas: a devolutiva lê os 5. Não assumir que a federação propaga subscrições.
7. ~~`refMunicipality` no seed~~ e ~~extras do `CitizenReport` fora do `@context`~~: resolvidos pelo G1 em 17/12 (commit `f71a90c`). O schema agora descreve os extras; `CitizenReport.status` é `open` ou `closed`.

### Suspeitas sobre o G1 (resolvidas pelo G1 em 16/12/2026, commits `028ec5c` e `39fb9a7`)

- O seed agora grava com o `@context` da turma (`NGSILD_CONTEXT_URL`, default `http://g1-context/context.jsonld`).
- As `csourceRegistrations` são criadas por tenant, e o `verify.sh` faz consulta cruzada Natal↔Metro. Consulta federada exige o `NGSILD-Tenant` do município alvo.
- O QuantumLeap passou a historiar também `CitizenReport`, `DiscussionSummary` e `PolicyRecommendation` (e os tipos do G2). Nada a fazer do nosso lado.
- **Testado em 16/12/2026** (G1 e G3 juntos no Mac):
  - consulta com `Link` do contrato acha `Municipality`/`RoadSegment` do seed; **sem o `Link` volta vazio**;
  - federação por tenant funciona nos dois sentidos (Parnamirim pelo :1026, Natal pelo :1027);
  - `CitizenReport` do esboço passou no `jsonschema`, upsert no tenant `parnamirim` deu 201, voltou com todos os campos (extras inclusive, via `@vocab`), saiu na consulta federada, no filtro `q=theme=="transito"` + `georel=near` e no QuantumLeap (`Fiware-Service: parnamirim`). A entidade de teste foi apagada do Orion; o histórico dela continua no QL.
- O `crate:4.1.4` quebrava no Mac arm64; o G1 pôs `platform: linux/amd64` no compose em 17/12. O override não é mais necessário.
- Memória com G1 + G3 no ar: cerca de 2,1 GB do G1 (Keycloak 1,1 GB, CrateDB 0,7 GB) + 2,2 GB do G3, de 5,8 GB da VM. Com G2 e G4 juntos, deve ser preciso aumentar a memória do Docker Desktop.

### O que o G2 publica e nos interessa (merge de 16/12/2026)

- Na crise da BR-101 (`POST http://localhost:8002/scenario/br101_crisis`), publica `Alert` `urn:ngsi-ld:Alert:Parnamirim:BR101-acidente` na divisa Parnamirim/Natal (`[-35.236, -5.8865]`) e `TrafficFlowObserved:<Município>:BR101` ligados a `RoadSegment:<Município>:BR101` por `refRoadSegment`.
- Usa `municipality` (Relationship) e `@context` `http://g1-context/context.jsonld`, igual ao que planejamos.
- Entra na rede `fala-g1` como externa, o mesmo modelo da ponte e da devolutiva. O `simulador/` dispara o cenário do G2 antes de postar.

## Orion público do G1 e Codespaces (18/12/2026)

- O G1 liga um Codespace central em sessões combinadas (`g1-core/docs/conectar-via-codespace.md`): porta 1026 = Natal, 1027 = Metro, sem senha e compartilhado. Só dados sintéticos. O `@context` continua `http://g1-context/context.jsonld`.
- Testado: 13 relatos simulados nos 5 tenants. A porta 1027 ficou privada (401) por alguns minutos; os relatos esperaram na fila e chegaram depois.
- Sem o G1 local, a rede `fala-g1` precisa ser criada à mão (`docker network create fala-g1`) e removida antes de subir o `g1-core` de novo.
- **Ambiente próprio em Codespace (experimental, `docs/codespaces.md`):** `.devcontainer/g3-fediverso/` e `scripts/codespace.sh`. O serviço `navegador` (Chromium em container, `navegador/politicas.sh`) está **comentado no compose**, a pedido do usuário: as abas às vezes travam em "Carregando" depois de recriar o container. Falta resolver isso e testar num Codespace de verdade.

## Próximos passos do G3

1. **`ponte/` — feita em 18/12/2026.** Serviço no profile `ponte` do compose, só com `requests`.
   - **Polling** a cada 5 s, com cursor por fonte (decisão do usuário; sem streaming). O cursor só avança depois de gravar no Orion, então queda de rede não perde post. Na primeira execução não importa o histórico.
   - **Limite do Mastodon (achado na VPS em 22/12):** a regra `throttle_authenticated_paging` permite só 300 consultas paginadas (`min_id`, `max_id`, `since_id`, `page`) por conta a cada 15 min. Com `min_id` em toda consulta, a ponte fazia 540 e travava com 429 depois de ~8 min (nos testes locais curtos nunca apareceu). Agora a consulta normal pede os 40 mais recentes sem `min_id` e filtra pelo cursor; só pagina quando os 40 vêm todos novos. Não voltar a usar `min_id` em todo ciclo.
   - Lê as hashtags `transito`, `onibus`, `transporte`, `saude` e `seguranca` em dois grupos (o Mastodon considera só 4 por consulta, contando a principal, e descarta as demais sem avisar; ele ignora acentos) com `local=true`, e as menções às contas oficiais.
   - Ignora posts restritos e diretos, e os das contas oficiais (senão a devolutiva viraria relato).
   - Município, nesta ordem: hashtag, bairro ou via, conta @cidade mencionada, instância do autor.
   - ID e pseudônimo são **HMAC com salt**, não `sha256(uri)`: os posts são públicos e daria para refazer o hash. O salt fica em `data/ponte/ponte.db`; **apagar esse arquivo muda os IDs e perde o vínculo relato-post**.
   - A tabela `relato` guarda `instancia`, `status_id` e `acct`, que a devolutiva usa para responder na thread.
   - Limitações conhecidas de privacidade: nomes escritos por extenso não são removidos, e o texto quase literal permite achar o post público (e o autor) por busca.
   - `gazetteer.json`: bairros e vias do OpenStreetMap; pontos da BR-101 iguais aos do G2.
   - Testes: `cd ponte && python3 -m unittest`.
   - Só descarta post quando o Orion diz que o dado é inválido (207, 400, 422). 401, 404, 429, 5xx e queda de rede são tentados de novo.
   - Usa `certs/bundle.crt` (CAs públicas + local) para também falar HTTPS com um Orion externo, apontado por `ORION_NATAL` e `ORION_METRO`.
2. **`ponte/devolutiva.py` — feita em 18/12/2026.** Testada em 19/12 num clone limpo com os cinco módulos: aprovação pela API do G5 com login, posts nas duas cidades, resposta na thread e relato `closed`. Falta repetir com o G1 na nuvem.
   - Ponte, devolutiva e simulador usam **uma só imagem** (`g3-fediverso-ponte`). Com uma por serviço, o `--build` da ponte deixava a devolutiva com código antigo, sem aviso.
   - **Polling** das `PolicyRecommendation` com `status = aprovada` nos 5 tenants, e não subscrição: o Orion do Codespace não alcança um webhook no Mac.
   - **Sem `--publicar`, só ensaia** (inclusive pelo compose). O modo contínuo ignora aprovações anteriores à primeira execução; para essas, usar `--id`.
   - Publica só o `citizenResponse` (G5: obrigatório, até 400 caracteres, gravado junto com o status). Posta nas contas oficiais do município, dos `affectedMunicipalities` (opcional, usado pelo G5) e dos relatos citados, e responde nas threads.
   - Relatos de origem: ids de `CitizenReport` em `sourceReports` (onde o G4 publica desde o PR #16) ou `evidence`. O G4 só cita relatos de trânsito/transporte com `refRoadSegment`.
   - A tabela `devolutiva` e o `Idempotency-Key` evitam post repetido. Depois de responder, o `CitizenReport` passa a `closed`.
   - O post é registrado **antes** de fechar o relato. Se o fechamento falhar, o relato fica na tabela `fechamento` e só ele é tentado de novo: o `Idempotency-Key` do Mastodon dura cerca de 1 h e não basta (corrigido em 21/12).
   - Recomendação malformada (ex.: sem `municipality`) é ignorada com um aviso no log, sem parar as outras: o Orion da nuvem é compartilhado (21/12).
   - No Orion 1.14, lista de um item volta como valor simples.
3. **`simulador/` — feito em 18/12/2026.** Posta `roteiro.json` (ou `--roteiro roteiro-municipios.json`, que cobre os 5 municípios) com as contas de cidadãos, depois de disparar a crise no G2 (`--sem-g2` e `--rapido` são opcionais).
4. **Compose integrado.** Ponte, devolutiva e simulador ficam em profiles porque a rede externa `fala-g1` só existe com o G1 no ar.

### Esboço do CitizenReport (válido no schema do G1, conferido em 15/12/2026)

Obrigatórios do contrato + extras da turma/Open311. `service_request_id`, `requested_datetime`, `status`, `address_string`, `reporterPseudonym` e `refRoadSegment` são extras, aceitos pelo G1 em 17/12. Por LGPD, nunca usar `email`, `first_name`, `last_name`, `phone`, `account_id`, `device_id` nem `media_url`.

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

- ~~**G4:** publicar a `PolicyRecommendation` com relatos e municípios, atendendo também Parnamirim~~ (resolvido no PR #16, 21/12). Na nuvem: `BROKER_TENANTS` com as URLs públicas e chamar `/policy-recommendation` até 30 min depois dos posts.
- **G1:** ~~contrato e `scope`~~ (resolvidos); falta ligar o Codespace com portas públicas para o ensaio.
- **G5:** aprovar pela tela no ensaio na nuvem e ligar o login na demo.
- ~~**G1:** extras do `CitizenReport`, regra de `location`, `municipality` no seed, contexto do seed e registrations~~ (tudo resolvido até 17/12).
- Detalhe completo em `docs/pedidos-g1.md`.
