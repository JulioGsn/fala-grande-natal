# G4 · IA

Crie o `.env` a partir de `.env.example` e configure as variáveis abaixo.

## Variáveis de ambiente

**O `.env` não sobe para o GitHub**: ele guarda a `GROQ_API_KEY` e está no
`g4-ia/.gitignore` (o `.gitignore` da raiz cobre só `.env.local`). Versionado é
o `.env.example`, sempre com os valores em branco ou de exemplo. Se precisar
passar a chave para alguém do grupo, mande fora do repositório.

| Variável | Para que serve |
| --- | --- |
| `GROQ_API_KEY=` | Chave do Groq que redige o `summary`. Sem ela, o texto sai derivado das evidências. **Segredo: só no `.env`.** |
| `BROKER_URI=` | Broker padrão, usado pelos tenants de `BROKER_TENANTS` sem `@` e pelas rotas `/sync` e `/discussion-summary`. |
| `BROKER_TENANT=` | Tenant das rotas `/sync` e `/discussion-summary` (padrão `natal`). |
| `BROKER_TENANTS=` | Tenants lidos e publicados, como `tenant` ou `tenant@uri`. Ver [Tenants e brokers](#tenants-e-brokers). |
| `AI_WEBHOOK_URI=` | Endereço deste serviço que o Orion-LD chama ao notificar, como `http://g4-ia:8004/notify`. |
| `SCOPE_ATTRIBUTE=` | Nome do atributo de escopo (padrão `scopeLevel`). **Nunca `scope`.** |
| `CORRELATION_WINDOW_MINUTES=` | Janela da correlação em minutos (padrão `30`). |
| `CORRELATION_MIN_REPORTS=` | Mínimo de relatos no corredor para gerar recomendação (padrão `2`). |
| `CORRELATION_SPEED_THRESHOLD=` | Velocidade média em km/h abaixo da qual o trecho conta como congestionado (padrão `20`). |
| `G4_DB_PATH=` | Caminho do SQLite (padrão `/data/entities.sqlite` no container). |

## Como subir

```sh
cd g4-ia
docker compose up -d
curl -fsS -X POST http://localhost:8004/sync
curl -fsS -X POST http://localhost:8004/discussion-summary
curl -fsS -X POST http://localhost:8004/policy-recommendation
```

Ao subir, o G4 garante a inscrição de `CitizenReport` e importa os relatos
ausentes. `POST /notify` grava as notificações em `/data/entities.sqlite`
(volume `g4-data`). `created_at` vem do Orion-LD e fica `NULL` quando ausente.
No teste ao vivo, `createdAt` veio tanto no sync quanto na notificação.

`POST /discussion-summary` resume até 10 relatos recentes com
`openai/gpt-oss-120b` e publica o resultado no Orion-LD.

## Recomendações de política

`POST /policy-recommendation` lê `Alert` e `TrafficFlowObserved` (G2) e
`CitizenReport` (G3) nos tenants de `BROKER_TENANTS`, correlaciona por corredor
viário e publica `PolicyRecommendation` com `status: emAnalise` para o G5.
Responde `{"candidatos": N, "publicadas": [ids], "preservadas": [ids]}`, ou
`404` quando nada se correlaciona na janela. Recomendação que o gestor já
aprovou ou rejeitou entra em `preservadas` e não é reescrita: a evidência que
embasou a decisão não pode mudar depois dela.

A regra exige, no mesmo corredor e na mesma janela: um alerta de trânsito, fluxo
congestionado (ou abaixo de `CORRELATION_SPEED_THRESHOLD`) e pelo menos
`CORRELATION_MIN_REPORTS` relatos ligados ao trecho. As evidências publicadas
são montadas dos valores das próprias entidades — o Groq só redige o `summary`,
e sem ele a recomendação sai com um texto derivado das evidências.

O id é determinístico por corredor e janela, então chamar duas vezes na mesma
janela atualiza a entidade em vez de duplicar.

### Verificação ponta a ponta (19/12)

Contra o `g1-core` e o `g2-transito` rodando local, com o cenário
`br101_crisis` ativo e relatos nos dois municípios:

- `POST /policy-recommendation` → `200`, uma recomendação `inter` publicada.
- A entidade relida do Orion traz `scopeLevel: inter`, `evidence` como lista de
  cinco itens e `status: emAnalise`.
- `sourceReports` trouxe só os cinco relatos da BR-101; os de saúde, segurança
  e o da Av. Prudente de Morais ficaram de fora.
- Chamar duas vezes na mesma janela manteve **uma** entidade, só avançando o
  `modifiedAt`.
- Com o G2 em `scenario/normal` (sem alerta), a rota responde `404` — a regra
  depende do dado, não do relógio.
- Sem `GROQ_API_KEY`, a recomendação sai com `summary` montado das evidências e
  `llmModel: fallback`.
- Depois de o gestor decidir pelo G5, republicar na mesma janela **não** toca
  na recomendação: ela volta em `preservadas`, e o texto e as evidências que
  embasaram a decisão ficam congelados.
- Com `GROQ_API_KEY` válida, o `summary` sai escrito pelo modelo e `llmModel`
  vira `openai/gpt-oss-120b`.

### `scope` virou `scopeLevel`

`scope` é palavra reservada do NGSI-LD: o Orion-LD responde `201` e **descarta o
atributo em silêncio**. Por isso o escopo (`intra`/`inter`) é publicado sob o
nome de `SCOPE_ATTRIBUTE`, com `scopeLevel` como padrão — nas **duas**
entidades que o G4 publica, `DiscussionSummary` e `PolicyRecommendation`.
Decisão aprovada pelo professor em 19/12. O diagnóstico completo
está em
[docs/superpowers/specs/2026-12-19-policy-recommendation-design.md](docs/superpowers/specs/2026-12-19-policy-recommendation-design.md).

### Tenants e brokers

`BROKER_TENANTS` aceita `tenant` ou `tenant@uri`. O padrão cobre os **cinco**
municípios da Grande Natal (Natal no `orion-natal`; Parnamirim, São Gonçalo,
Macaíba e Extremoz no `orion-metro`) — a recomendação pode nascer em qualquer
um deles, não só em Natal. **Leitura e escrita vão ao broker dono do tenant**,
daí a forma com `@`.

O G1 tirou o `CitizenReport` da federação por privacidade. Com isso, ler os
cinco municípios por um broker só devolveria os relatos apenas de Natal — e sem
erro nenhum, só uma lista vazia. Na BR-101 a recomendação sairia com a evidência
incompleta, ou nem seria criada por faltar `CORRELATION_MIN_REPORTS` relatos na
janela; e o G3 ficaria sem os ids de `sourceReports` para responder ao cidadão
de Parnamirim. `Alert` e `TrafficFlowObserved` seguem na federação, então
chegariam de qualquer jeito. Por isso `collect()` consulta cada tenant no broker
dele.

Na nuvem, o padrão não serve: `http://orion-metro:1026` só existe dentro da rede
do Docker. No Codespace do G1, aponte os tenants do metropolitano para a URL
pública da porta 1027:

```sh
METRO="https://<codespace>-1027.app.github.dev"
BROKER_URI="https://<codespace>-1026.app.github.dev"
BROKER_TENANTS="natal,parnamirim@$METRO,saogoncalo@$METRO,macaiba@$METRO,extremoz@$METRO"
```

### Que relato conta para o corredor

`_matches` em [correlation.py](correlation.py) exige **`refRoadSegment` apontando
para um trecho do corredor, e tema de trânsito ou transporte**. Relato sem o
campo fica de fora, e relato de outro tema também, ainda que cite a via.

Antes, sem `refRoadSegment` o relato entrava por tema mais município. Num ciclo
completo rodado pelo G3, um "semáforo apagado no cruzamento" em outro ponto de
Natal entrou na recomendação da BR-101 — e, como o G3 responde pelos ids de
`sourceReports`, esse cidadão recebeu a resposta de um acidente que não era o
problema dele.

Dois caminhos foram descartados:

- **Proximidade pelo trecho de via.** O seed do G1 põe o `RoadSegment:<slug>:BR101`
  nas coordenadas do `Municipality`, o centroide — que é exatamente onde o G3
  coloca o relato sem local reconhecido. Medir distância até o trecho aceitaria
  os relatos vagos e rejeitaria os da BR-101, que o G3 põe num ponto da rodovia,
  a uns 8 km dali em Natal.
- **Exigir local identificado** (`refRoadSegment` ou `address_string`), mantendo
  o fallback para quem caiu no centroide. Não resolveria o caso relatado: o post
  do semáforo não nomeia lugar reconhecível, então cairia no centroide e
  continuaria entrando.

No roteiro da demo do G3 a regra deixa **4 dos 7 posts**, acima do
`CORRELATION_MIN_REPORTS=2`, então a recomendação continua nascendo. Sai também
o relato do desvio por Nova Parnamirim, que é consequência real do acidente mas
não declara a via — preço aceito para não responder ao cidadão errado.

## Scripts e testes

```sh
./subscribe.sh CitizenReport
./list-subscriptions.sh
./list-entities.sh DiscussionSummary
./publish-entity.sh "$(cat entidade.json)"

python3 -m unittest discover -v   # de dentro de g4-ia/
```

Os scripts usam o `.env` para argumentos omitidos. `CitizenReport` é o tipo,
cada relato com ID próprio é uma entidade e a inscrição define quais entidades
o Orion-LD envia ao webhook. Os testes não usam rede e não precisam de
dependência nenhuma além da biblioteca padrão.
