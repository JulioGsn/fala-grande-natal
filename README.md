# Fala, Grande Natal!

Plataforma FIWARE em que o cidadão relata um problema da cidade numa rede social aberta e recebe ali mesmo a resposta da gestão. Cobre Natal, Parnamirim, São Gonçalo do Amarante, Macaíba e Extremoz.

Projeto final da disciplina Engenharia de Software 3 (PPGTI / UFRN), feito por cinco grupos. Cada pasta é um grupo.

**Regra de ouro:** nenhum grupo chama outro diretamente. Todos leem e escrevem no **Orion-LD**, em NGSI-LD.

![Como os grupos se comunicam: o Orion-LD fica no centro. O G2 publica ônibus, fluxo e alertas. O G3 publica relatos e recebe as recomendações aprovadas. O G4 lê os dados e publica síntese e recomendação. O G5 mostra tudo ao gestor e publica a decisão e o texto da resposta.](docs/imagens/fluxo-orion.svg)

**Nesta página:** [a demo](#a-demo-crise-na-br-101) · [os grupos](#o-que-cada-grupo-faz) · [subir tudo local](#subir-a-stack-inteira-local) · [usar o Orion na nuvem](#subir-só-o-seu-grupo-com-o-orion-na-nuvem) · [conectar no Orion](#como-conectar-no-orion) · [contribuir](#como-contribuir-fork--pr)

## A demo: crise na BR-101

1. O **G2** publica o alerta de um acidente entre Parnamirim e Natal.
2. Cidadãos postam no Mastodon com `#transito`, e o **G3** transforma cada post em `CitizenReport`.
3. O **G4** resume os relatos, cruza com o trânsito e propõe uma ação (`PolicyRecommendation`).
4. No cockpit do **G5**, o gestor aprova e escreve a resposta ao cidadão.
5. O **G3** publica a resposta nas contas oficiais e nos posts de quem relatou.

Nada chega ao cidadão sem a aprovação do gestor, e os relatos vão para o Orion sem identificar o autor.

## O que cada grupo faz

| Grupo | Pasta | O que faz | Publica no Orion | Tecnologia |
|---|---|---|---|---|
| **G1** · Core | [`g1-core/`](g1-core/) | Mantém os brokers, o histórico, o login e o contrato de dados | `Municipality`, `RoadSegment`, `WeatherObserved` | Orion-LD, QuantumLeap, CrateDB, Keycloak |
| **G2** · Trânsito | [`g2-transito/`](g2-transito/) | Simula ônibus, fluxo e acidentes | `GtfsRoute`, `GtfsStop`, `Vehicle`, `TrafficFlowObserved`, `Alert` | Python, FastAPI |
| **G3** · Fediverso | [`g3-fediverso/`](g3-fediverso/) | Traz os relatos do Mastodon e leva a resposta de volta | `CitizenReport` | Mastodon, Python |
| **G4** · IA | [`g4-ia/`](g4-ia/) | Resume os relatos e propõe ações | `DiscussionSummary`, `PolicyRecommendation` | Python, LLM pela Groq |
| **G5** · Cockpit | [`g5-cockpit/`](g5-cockpit/) | Mostra mapa, indicadores e a fila de aprovação | `status` e `citizenResponse` da `PolicyRecommendation` | React, Leaflet, FastAPI |

**Situação em 19/12/2026:** o G4 já publica a `DiscussionSummary`, mas ainda não a `PolicyRecommendation`. Até lá, o G5 tem recomendações de exemplo para testar a fila.

O contrato fica em [`contrato/`](contrato/): quem publica e quem consome cada tipo ([`publica-consome.md`](contrato/publica-consome.md)), os [`schemas/`](contrato/schemas/) e o [`context.jsonld`](contrato/context.jsonld).

## Subir a stack inteira local

**Você precisa de:** Docker com Compose, Git, `openssl`, pelo menos 8 GB de memória para o Docker e uma chave da [Groq](https://console.groq.com/keys) para o G4.

Suba **o G1 primeiro**: ele cria a rede Docker `fala-g1`, que os outros usam. Cada bloco abaixo parte da raiz do repositório.

### 1. G1 · Core

```bash
cd g1-core
docker compose up -d --build
docker compose logs -f seed     # espere SEED_OK e saia com Ctrl+C
./scripts/verify.sh             # termina em VERIFY_OK
```

### 2. G2 · Trânsito

```bash
cd g2-transito
docker compose up -d --build
```

### 3. G3 · Fediverso

Só na primeira vez, crie certificados, contas e tokens:

```bash
cd g3-fediverso
./scripts/01-certs.sh
./scripts/03-bootstrap.sh
echo '127.0.0.1 natal.fala.test parnamirim.fala.test' | sudo tee -a /etc/hosts
```

Sempre:

```bash
cd g3-fediverso
docker compose --profile ponte up -d --build
```

### 4. G4 · IA

Só na primeira vez, rode `cp .env.example .env` em `g4-ia/` e preencha `GROQ_API_KEY`. Os outros valores já servem para o ambiente local. Cada instância atende um tenant, e o padrão é `natal`.

```bash
cd g4-ia
docker compose up -d
```

### 5. G5 · Cockpit

O segundo arquivo aponta o cockpit para o G1 local. **Sem ele, o G5 usa o Orion da nuvem.**

```bash
cd g5-cockpit
docker compose -f docker-compose.yml -f docker-compose.local-g1.yml up -d --build
```

### Onde abrir

| O quê | Endereço | Acesso |
|---|---|---|
| Cockpit (G5) | http://localhost:3005 | `demo` / `demo` |
| Painel do trânsito (G2) | http://localhost:8002 | livre |
| Mastodon de Natal e de Parnamirim (G3) | https://natal.fala.test e https://parnamirim.fala.test | `g3-fediverso/credenciais/senhas.txt` |
| E-mails do Mastodon (G3) | http://localhost:8025 | livre |
| Keycloak (G1) | http://localhost:8080 | `admin` / `admin` |
| `@context` (G1) | http://localhost:8008/context.jsonld | livre |

O navegador vai avisar sobre o certificado do Mastodon, que é local. Aceite o aviso ou importe `g3-fediverso/certs/ca.crt`.

O Orion (`:1026` e `:1027`), o QuantumLeap (`:8668`) e o G4 (`:8004`) só têm API.

### Rodar a demo

```bash
# Crise no G2 e posts dos cidadãos
cd g3-fediverso
docker compose --profile demo run --rm simulador

# Síntese do G4
curl -fsS -X POST http://localhost:8004/sync
curl -fsS -X POST http://localhost:8004/discussion-summary

# Recomendações de exemplo, enquanto o G4 não publica as dele
cd ../g5-cockpit
docker compose -f docker-compose.yml -f docker-compose.local-g1.yml run --rm g5-demo-seed
```

Aprove uma recomendação no cockpit, escrevendo a resposta. Depois, em `g3-fediverso/`:

```bash
docker compose --profile devolutiva run --rm devolutiva                        # mostra o que seria postado
docker compose --profile devolutiva run --rm devolutiva --id <urn> --publicar  # publica aquela recomendação
```

Para voltar o trânsito ao normal: `curl -X POST http://localhost:8002/scenario/normal`.

### Desligar

Desligue o G1 por último. Os dados ficam guardados, desde que você não use `-v`.

```bash
(cd g5-cockpit && docker compose -f docker-compose.yml -f docker-compose.local-g1.yml down)
(cd g4-ia && docker compose down)
(cd g3-fediverso && docker compose --profile ponte down)
(cd g2-transito && docker compose down)
(cd g1-core && docker compose down)
```

## Subir só o seu grupo, com o Orion na nuvem

A stack inteira roda numa VM de integração, e você sobe apenas o seu módulo apontando para os Orion dela. As URLs e os cuidados estão em [Ambiente de integração](#ambiente-de-integração-vm).

Confira se a VM responde e prepare o terminal. Os blocos de cada grupo usam estas variáveis:

```bash
export NATAL=http://2.31.132.32:1026
export METRO=http://2.31.132.32:1027
curl -s -m 8 $NATAL/pep/saude; echo                       # {"ok":true,...}: no ar
docker network create fala-g1                             # ignore o erro se ela já existir
```

Se o `curl` não responder, a sua rede pode estar bloqueando portas altas (a da UFRN bloqueia). Veja o [túnel SSH](#ambiente-de-integração-vm).

**O broker é compartilhado:** o que você gravar aparece para todos os grupos.

Se depois o G1 local reclamar da rede `fala-g1`, desligue os módulos, rode `docker network rm fala-g1` e suba o G1 de novo.

### G2

Os endereços ficam em `config/brokers.yaml`. O `sed` troca e guarda o original:

```bash
cd g2-transito
sed -i.local -e "s#http://orion-natal:1026#$NATAL#" -e "s#http://orion-metro:1026#$METRO#" config/brokers.yaml
docker compose up -d --build --force-recreate
```

Para voltar ao local, rode `mv config/brokers.yaml.local config/brokers.yaml` e o mesmo `docker compose up`. Não faça commit do arquivo alterado.

### G3

Se for a primeira vez, siga antes a [preparação do G3](#3-g3--fediverso). Rode só uma ponte por vez, porque todas usam o mesmo banco.

```bash
cd g3-fediverso
docker compose up -d
docker compose --profile ponte run -d --build --name g3-ponte-publica \
  -e ORION_NATAL=$NATAL -e ORION_METRO=$METRO ponte
docker compose --profile demo run --rm simulador --sem-g2
```

A devolutiva recebe os mesmos dois `-e`. Para parar a ponte: `docker rm -f g3-ponte-publica`.

### G4

No `g4-ia/.env`, além da `GROQ_API_KEY`:

```ini
BROKER_URI=http://2.31.132.32:1026
BROKER_TENANT=natal
AI_WEBHOOK_URI=
BROKER_TENANTS=natal,parnamirim@http://2.31.132.32:1027,saogoncalo@http://2.31.132.32:1027,macaiba@http://2.31.132.32:1027,extremoz@http://2.31.132.32:1027
```

```bash
cd g4-ia
docker compose up -d
curl -fsS -X POST http://localhost:8004/sync                 # busca os relatos
curl -fsS -X POST http://localhost:8004/discussion-summary   # publica a síntese
```

Com `AI_WEBHOOK_URI` vazio, os relatos só chegam pelo `/sync`. Para recebê-los na hora, informe ali a URL pública do seu webhook, terminada em `/notify`. O `BROKER_TENANTS` faz o G4 ler cada município no broker dono dele: os relatos não atravessam a federação.

### G5

```bash
cd g5-cockpit
ORION_NATAL_URL=$NATAL ORION_METRO_URL=$METRO G5_AUTO_REGISTER_SUBSCRIPTIONS=false docker compose up -d --build
```

Abra http://localhost:3005. A variável evita regravar as subscriptions do G5 que já estão no broker; a tela se atualiza a cada 10 segundos. Nesse modo não há login, e as aprovações valem para todos. O QuantumLeap da VM não fica exposto: para ver o histórico no cockpit local, abra o [túnel SSH](#ambiente-de-integração-vm) e aponte o `QUANTUMLEAP_URL` para a porta 8668 dele.

## Como conectar no Orion

| Município | URL local | Header `NGSILD-Tenant` |
|---|---|---|
| Natal | `http://localhost:1026` | `natal` |
| Parnamirim | `http://localhost:1027` | `parnamirim` |
| São Gonçalo | `http://localhost:1027` | `saogoncalo` |
| Macaíba | `http://localhost:1027` | `macaiba` |
| Extremoz | `http://localhost:1027` | `extremoz` |

Dentro da rede Docker `fala-g1`, use `http://orion-natal:1026` e `http://orion-metro:1026`.

- **Para ler**, mande `NGSILD-Tenant` e `Link`. Sem eles a consulta não dá erro, mas volta vazia.
- **Para gravar**, use `Content-Type: application/ld+json` e ponha `"@context": "http://g1-context/context.jsonld"` no corpo.
- **O endereço do `@context` é sempre esse**, também na nuvem, porque quem o abre é o Orion. `http://localhost:8008/context.jsonld` serve só para ver o arquivo no navegador.

```bash
curl -s 'http://localhost:1026/ngsi-ld/v1/entities?type=Municipality&local=true' \
  -H 'Accept: application/ld+json' \
  -H 'NGSILD-Tenant: natal' \
  -H 'Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"'
```

- **Relatos de cidadão (`CitizenReport`) não atravessam a federação.** Leia os relatos de cada município no broker dele.
- **As portas 1026 e 1027 passam por um PEP em modo observação.** Ele compara cada leitura com as [políticas ODRL](contrato/politicas/) (ex.: Parnamirim deixa Natal ler os ônibus, mas não os relatos) e só registra o que bloquearia. Não exige token e não bloqueia nada.
- **O contrato só cresce.** Termos novos entram no `context.jsonld`; remover ou mudar a URI de um termo vira `context-v2.jsonld`.

Portas, containers, Keycloak, QuantumLeap e PEP: [`g1-core/README.md`](g1-core/README.md). Por que mudou: [questões do prof. Valério](g1-core/docs/questoes-valerio.md).

## Ambiente de integração (VM)

Ninguém precisa subir o G1 na própria máquina para integrar. A stack inteira (G1 a G5) roda numa VM temporária, mantida pelo Welkson (G3) até o fim da disciplina. O repositório fica em `/opt/fala-grande-natal` e é atualizado com `git pull` depois de cada merge. Da internet, só os dois Orion ficam acessíveis, sempre pelo PEP:

| Serviço | URL | Tenants |
|---|---|---|
| Orion Natal | `http://2.31.132.32:1026` | `natal` |
| Orion Metro | `http://2.31.132.32:1027` | `parnamirim`, `saogoncalo`, `macaiba`, `extremoz` |

Contrato (8008), QuantumLeap (8668) e Keycloak (8080) ficam só na rede interna da VM. Os módulos que rodam nela usam esses serviços pelo nome do container. O contrato para leitura está em [`contrato/`](contrato/).

- **O que muda:** principalmente o endereço do broker. `http://orion-natal:1026` vira a URL do Orion Natal, e `http://orion-metro:1026` vira a do Orion Metro. Tenants, headers e payloads continuam iguais.
- **O `@context` e o `Link` não mudam:** continuam `http://g1-context/context.jsonld`, porque quem resolve esse endereço é o Orion dentro da VM.
- **Subscriptions:** o endpoint de notificação precisa ser uma URL pública. O Orion da VM não enxerga o seu `localhost`.
- **Relatos:** leia o `CitizenReport` de cada município no broker dele. Pelo Orion de Natal, os relatos de Parnamirim voltam vazios.
- **Rede que bloqueia portas altas** (ex.: a da UFRN): o `curl` dá timeout. Quem tem conta na VM (peça ao Welkson) abre um túnel e usa `http://localhost:1026` e `:1027` como se o core fosse local. O mesmo túnel dá acesso ao QuantumLeap:

  ```bash
  ssh -N -L 1026:localhost:1026 -L 1027:localhost:1027 -L 8668:localhost:8668 <usuario>@2.31.132.32
  ```
- **Ids próprios:** o broker é compartilhado, então use o prefixo do grupo (`urn:ngsi-ld:<Tipo>:<Município>:<grupo>-...`) e não apague entidades de outros grupos.
- **Rede `fala-g1`:** se o compose do seu módulo usa essa rede e reclamar que ela não existe, rode uma vez `docker network create fala-g1`.
- **Portas públicas e sem autenticação:** não gravem dados pessoais.

Teste rápido (deve voltar o `Municipality` de Natal):

```bash
curl -s -H 'NGSILD-Tenant: natal' \
  -H 'Link: <http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"' \
  'http://2.31.132.32:1026/ngsi-ld/v1/entities?type=Municipality'
```

Comandos de cada módulo: [Subir só o seu grupo, com o Orion na nuvem](#subir-só-o-seu-grupo-com-o-orion-na-nuvem).  
Exemplo de `brokers.yaml` e como criar o Codespace do seu grupo: [`g1-core/docs/conectar-via-codespace.md`](g1-core/docs/conectar-via-codespace.md).

O Codespace do G1 fica de reserva, desligado. Se a VM cair, o G1 liga o Codespace e avisa as URLs no grupo.

## Como contribuir (fork + PR)

Vale para **G2, G3, G4 e G5**. Repo central (G1): [raduanoliveira/fala-grande-natal](https://github.com/raduanoliveira/fala-grande-natal).

1. Faça um **fork** do repositório.
2. Trabalhe só na pasta do seu grupo (`g2-transito/`, `g3-fediverso/`, …). Pode criar, apagar e reorganizar arquivos **dessa pasta** (incluindo o `README.md` vazio). Não mexa na pasta de outro grupo.
3. `contrato/` e `g1-core/`: só o G1 altera (ou via PR combinado). Pedido de schema/`@context`/tenant vai no Docs.
4. README da raiz: não reescreva no PR do seu grupo; se precisar de trecho novo (link, aviso), peçam ao G1 ou abram PR só com esse ajuste, sem misturar com o código do módulo.
5. Abra um **Pull Request** do seu fork para `main` deste repo.

Assim cada grupo integra sem commit direto no `main` e sem sobrescrever o código dos outros.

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
