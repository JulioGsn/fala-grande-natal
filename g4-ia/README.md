# G4 · IA

Crie o `.env` a partir de `.env.example` e configure `GROQ_API_KEY`,
`BROKER_URI`, `BROKER_TENANT` e `AI_WEBHOOK_URI`.

```sh
cd g4-ia
docker compose up -d
curl -fsS -X POST http://localhost:8004/sync
curl -fsS -X POST http://localhost:8004/discussion-summary
```

Ao subir, o G4 garante a inscrição de `CitizenReport` e importa os relatos
ausentes. `POST /notify` grava as notificações em `/data/entities.sqlite`
(volume `g4-data`). `created_at` vem do Orion-LD e fica `NULL` quando ausente.
No teste ao vivo, `createdAt` veio tanto no sync quanto na notificação.

`POST /discussion-summary` resume até 10 relatos recentes com
`openai/gpt-oss-120b` e publica o resultado no Orion-LD.

```sh
./subscribe.sh CitizenReport
./list-subscriptions.sh
./list-entities.sh DiscussionSummary
./publish-entity.sh "$(cat entidade.json)"
```

Os scripts usam o `.env` para argumentos omitidos. `CitizenReport` é o tipo,
cada relato com ID próprio é uma entidade e a inscrição define quais entidades
o Orion-LD envia ao webhook.
