# G1 · Core FIWARE

Dois Orion-LD (Natal e Metro), cada um atrás de um PEP em modo observação, QuantumLeap, Keycloak e seed das entidades base.

Respostas às questões do prof. Valério (versionamento do contrato e regra de compartilhamento entre municípios) e o que mudou por causa delas: [`docs/questoes-valerio.md`](docs/questoes-valerio.md).

## Subir

```bash
cd g1-core
docker compose up -d --build
docker compose logs -f seed   # esperar SEED_OK
```

Se o CrateDB não subir: `sudo sysctl -w vm.max_map_count=262144` e rode o Compose de novo.

No Mac com Apple Silicon o CrateDB roda emulado (`platform: linux/amd64`), porque a imagem arm64 da 4.1.4 quebra.

Memória: o G1 sozinho usa cerca de 2,3 GB (Keycloak ~1,5 GB, CrateDB ~0,5 GB). Com o G3 (Mastodon) junto, o G3 mediu cerca de 4,3 GB. Reserve pelo menos 6 GB para o Docker.

## Containers

Todos os serviços sobem na rede Docker `fala-g1` e se alcançam pelo **nome do serviço** (ex.: `orion-natal:1026`, `mongo-metro:27017`, `g1-context`). Do host, só entram as portas publicadas (`1026`, `1027`, `8668`, `8080`, `4200`, `8008`).

Do host, as portas 1026 e 1027 chegam aos PEPs, que repassam tudo ao Orion correspondente. Na rede `fala-g1`, `orion-natal:1026` e `orion-metro:1026` continuam falando direto com o Orion.

Fluxo interno: cada Orion grava o estado atual no próprio Mongo; na federação, um Orion encaminha consulta ao outro via Context Source Registration. Subscriptions NGSI-LD notificam o QuantumLeap (`http://quantumleap:8668/v2/notify`), que persiste no CrateDB. O Keycloak não entra nesse caminho de dados. O `g1-context` (nginx) serve a pasta `contrato/`. O `seed` roda uma vez na mesma rede, espera esse context (`NGSILD_CONTEXT_URL`, default `http://g1-context/context.jsonld`), publica com esse `@context` e sai.

| Serviço | Container | Papel | Porta |
|---|---|---|---|
| `mongo-natal` | `g1-mongo-natal` | Banco do Orion Natal | — |
| `orion-natal` | `g1-orion-natal` | Broker Natal | — |
| `pep-natal` | `g1-pep-natal` | PEP na frente do Orion Natal | 1026 |
| `mongo-metro` | `g1-mongo-metro` | Banco do Orion Metro | — |
| `orion-metro` | `g1-orion-metro` | Broker Metro | — |
| `pep-metro` | `g1-pep-metro` | PEP na frente do Orion Metro | 1027 |
| `crate-db` | `g1-crate` | Banco do histórico | 4200 |
| `quantumleap` | `g1-quantumleap` | API de histórico | 8668 |
| `keycloak` | `g1-keycloak` | Login / tokens | 8080 |
| `g1-context` | `g1-context` | Serve `contrato/` (`context.jsonld`, schemas) | 8008 |
| `seed` | `g1-seed` | Popula dados e encerra | — |

G2–G5 falam com os Orions no host (`localhost:1026` / `1027`). Para o Orion, `@context` e header `Link` usam sempre `http://g1-context/context.jsonld` (hostname Docker). `http://localhost:8008/...` serve só para abrir o arquivo no navegador ou no host — **não** use `:8008` no `Link` nem no `@context` enviado ao broker.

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

A federação (`FED_TYPES` em `seed/app.py`) deixa um broker consultar o outro em todos os tipos do contrato, **menos `CitizenReport`**: relato de cidadão se lê no broker do próprio município. Isso só tira o relato da consulta por tipo; a consulta pelo id ainda atravessa (Orion-LD 1.14). Quem decide acesso é o [PEP](#pep-em-modo-observação).

## Keycloak

Serviço de identidade (OpenID Connect) em `http://localhost:8080`. O realm `fala-grande-natal` e o client `plataforma` sobem importados com o Compose. Por enquanto o Orion **não exige** token: dá para gravar/consultar NGSI-LD sem Keycloak. Ele está aí para login da plataforma (ex.: cockpit). O PEP lê o token quando ele vem, mas só para registrar decisões (ver [PEP em modo observação](#pep-em-modo-observação)).

- Admin do Keycloak: `admin` / `admin`
- Realm: `fala-grande-natal`
- Client: `plataforma`
- Usuário demo: `demo` / `demo`

## QuantumLeap

Guarda o histórico. O Orion notifica em `http://quantumleap:8668/v2/notify` (subscriptions criadas pelo seed); o QL grava no CrateDB. A API de consulta no host é `http://localhost:8668`.

As subscriptions usam `QL_TYPES`: Municipality, RoadSegment, WeatherObserved, TrafficFlowObserved, Vehicle, Alert, GtfsRoute, GtfsStop, CitizenReport, DiscussionSummary, PolicyRecommendation.

O tenant do Orion vira `Fiware-Service` na consulta. Sem esse header (ou com valor diferente do tenant em que o dado foi escrito), a série temporal não aparece.

```bash
curl -s -H 'Fiware-Service: natal' \
  'http://localhost:8668/v2/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs/temperature'
```

## Contrato

Pasta `../contrato/`. É o acordo de dados da turma: quem publica/consome cada entidade (`publica-consome.md`), o `@context` JSON-LD (`context.jsonld`) e os JSON Schemas das extensões (`CitizenReport`, `DiscussionSummary`, `PolicyRecommendation`). O nginx `g1-context` serve essa pasta. Os grupos alinham os payloads a esses arquivos antes de gravar no Orion.

Regra: no campo `@context` e no header `Link`, use sempre `http://g1-context/context.jsonld`. O Orion baixa o documento de dentro da rede Docker; `localhost:8008` **não existe** nesse container. No host/navegador, para só ler o arquivo, use `http://localhost:8008/context.jsonld` (e o core ETSI espelhado em `/ngsi-ld-core-context.jsonld`, sem depender da internet).

O seed grava com `NGSILD_CONTEXT_URL` (default `http://g1-context/context.jsonld`). O `scripts/verify.sh` lê o arquivo no host via `CONTEXT_URL` (`localhost:8008`) e fala com o Orion via `ORION_CONTEXT_URL` (`g1-context`).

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

Leitura (Orion resolve o `Link` — use só `g1-context`):

```bash
curl -s -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  -H 'Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"' \
  'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true'
```

Só para inspecionar o arquivo no host (não é Link pro Orion):

```bash
curl -s http://localhost:8008/context.jsonld | head
curl -sI http://localhost:8008/ngsi-ld-core-context.jsonld | head
```

Depois desta mudança, rode o seed de novo (`docker compose up -d --build`). Se uma consulta com o context do contrato não achar entidades gravadas antes, apague os volumes (`docker compose down -v`) e suba de novo.

### Versões do contrato

O Orion grava a URI completa de cada atributo, não o nome curto. Por isso, mudar o contrato quebra sem dar erro: dados somem das consultas ou voltam com a URI longa. Regras:

- `context.jsonld` é a **versão 1** e só aceita **acréscimo** de termos.
- Remover um termo ou mudar a URI de um termo ou tipo é quebra: publique `context-v2.jsonld` ao lado e não edite o atual.
- Antes de commitar mudança no contrato, rode `./scripts/checar-contrato.sh` (compara com o último commit; `./scripts/checar-contrato.sh <ref>` compara com outro). Ele imprime `CONTRATO_OK` ou falha com `CONTRATO_QUEBRA`.
- O Orion guarda o `@context` em cache no MongoDB, e o cache sobrevive a reinício. Depois de mudar o arquivo, rode `./scripts/recarregar-contexto.sh` para os dois brokers baixarem a versão nova. O `verify.sh` acusa cache desatualizado, e o `codespace-sessao.sh` já recarrega.
- Termo novo vale para dados gravados daqui em diante. Atributo gravado com esse nome antes de o termo existir ficou com a URI padrão do core ETSI e precisa ser regravado.

## PEP em modo observação

O PEP (Policy Enforcement Point, `pep/`) é um proxy na frente de cada Orion: `pep-natal` responde na porta 1026 e `pep-metro` na 1027, os mesmos endereços de antes. Ele repassa **todas** as requisições ao Orion sem mudar nada e não exige token.

Em cada leitura com `NGSILD-Tenant`, o PEP descobre o tipo consultado (`type=`, o id `urn:ngsi-ld:<Tipo>:...` ou o corpo de `entityOperations/query`) e quem pede (claim `municipio` do token, se vier um; a assinatura ainda não é conferida). Compara com as políticas ODRL de [`../contrato/politicas/`](../contrato/politicas/) e registra se **bloquearia** ou **permitiria**. A política atual: Parnamirim deixa Natal ler `Vehicle` e proíbe ler `CitizenReport`.

```bash
curl -s 'http://localhost:1026/pep/decisoes' | python3 -m json.tool              # contagem e últimas 20
curl -s 'http://localhost:1027/pep/decisoes?decisao=bloquearia&limite=50' | python3 -m json.tool
docker compose logs -f pep-natal pep-metro                                        # cada "bloquearia" sai no log
```

- Quem está na rede `fala-g1` e usa `orion-natal:1026` / `orion-metro:1026` passa direto, sem PEP (seed, QuantumLeap, federação entre os brokers, módulos no mesmo host). Quem vem pelas portas do host ou pelas URLs do Codespace passa pelo PEP.
- Na consulta federada, o Orion de Natal chama o Metro por dentro; quem avalia é o PEP de Natal, na entrada.
- As decisões ficam em memória (últimas 500) e zeram quando o container reinicia.
- Política nova ou alterada em `contrato/politicas/`: `docker compose restart pep-natal pep-metro`.
- Testes: `cd pep && python3 -m unittest` (precisa de `pip install -r requirements.txt` e `PEP_POLITICAS=../../contrato/politicas`).

Para bloquear de verdade faltam: exigir o token, validar a assinatura no Keycloak e cadastrar a claim `municipio` nos usuários. Detalhes em [`docs/questoes-valerio.md`](docs/questoes-valerio.md#o-que-falta-e-por-quê).

## VM de integração

A stack inteira (G1 a G5) roda numa VM temporária mantida pelo Welkson (G3), em `/opt/fala-grande-natal`. Da internet só entram as portas 1026 e 1027 (os PEPs); o resto fica na rede interna. Para atualizar o G1 depois de um merge:

```bash
cd /opt/fala-grande-natal && sudo git pull
cd g1-core && sudo docker compose up -d --build && sudo ./scripts/recarregar-contexto.sh && sudo ./scripts/verify.sh
```

Se a VM tiver alteração local num arquivo que veio no merge, descarte antes do pull (`sudo git checkout -- <arquivo>`).

## Codespace central (reserva)

Se a VM cair, o core roda num GitHub Codespace (configuração `G1 · Core FIWARE (Codespace central)`, em `.devcontainer/g1-core/`). A stack sobe sozinha quando o Codespace liga. No começo da sessão, no terminal do Codespace:

```bash
cd g1-core && ./scripts/codespace-sessao.sh
```

O script confere a stack, recarrega o `@context` nos brokers (o `git pull` pode ter trazido contrato novo), reativa subscriptions pausadas, deixa públicas só as portas 1026, 1027, 8008 e 8668 e imprime o texto com as URLs para o grupo. Guia para os grupos: [`docs/conectar-via-codespace.md`](docs/conectar-via-codespace.md).

Se o histórico do QuantumLeap parar (ex.: CrateDB reiniciou), rode `./scripts/reativar-subscriptions.sh`.

Cuidados do G1 com o Codespace:

- O timeout de inatividade padrão é 30 min, e tráfego nas portas encaminhadas não conta como atividade. Antes da sessão, aumente (até 240 min) nas configurações do GitHub (Settings > Codespaces > Default idle timeout).
- A visibilidade das portas continua depois de parar e religar o Codespace. No fim da sessão, volte para privado: `gh codespace ports visibility 1026:private 1027:private 8008:private 8668:private -c "$CODESPACE_NAME"` (ou pela aba PORTS).
- Orion público significa que qualquer um com a URL pode sobrescrever ou apagar entidades, apagar as subscriptions QL (restaure com `docker compose up -d seed`) e criar subscriptions que fazem o Orion chamar hosts internos. Só durante as sessões e só com dados sintéticos.
- Use a máquina de 2 cores (8 GB): o core do G1 usa cerca de 2,3 GB e a cota gratuita rende 60 h/mês, contra 30 h na de 4 cores.

## Aviso aos grupos (context + federação + histórico)

1. No `@context` e no header `Link`, usem sempre `http://g1-context/context.jsonld`. `localhost:8008` é só para abrir o JSON no navegador — o Orion não alcança essa URL. G2: `NGSILD_CONTEXT_URL=http://g1-context/context.jsonld` (ou `CONTEXT_MODE=contract` com essa URL).
2. Federação: CSR é por tenant. Consulta cruzada Natal↔Metro exige `NGSILD-Tenant` do município alvo.
3. O contrato inclui `corridor`, `delaySeconds`, `occupancyStatus`, `refRoadSegment`, `refRoute`. O core ETSI está espelhado em `g1-context` (sem depender da internet na resolução).
4. QuantumLeap historiará também TrafficFlowObserved, Vehicle, Alert, GtfsRoute, GtfsStop, CitizenReport, DiscussionSummary e PolicyRecommendation (além do seed).
5. `CitizenReport` não atravessa mais a federação: leiam os relatos de cada município no broker dele (Natal no 1026, os outros no 1027 com o tenant certo).
6. As portas 1026 e 1027 agora passam por um PEP em modo observação. Nada muda para quem usa: mesmas URLs, sem token, nada é bloqueado.
