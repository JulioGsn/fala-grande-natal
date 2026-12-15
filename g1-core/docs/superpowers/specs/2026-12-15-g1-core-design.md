# G1 · Core FIWARE e data spaces

## Objetivo

Entregar a infraestrutura do projeto **Fala, Grande Natal!**: dois Orion-LD federados com tenant por município, QuantumLeap, Keycloak, seed de entidades base e o contrato NGSI-LD da turma (`@context` + JSON Schemas das extensões).

## Fora de escopo

- Reutilizar containers, Compose ou código do `lab-fiware`
- Mastodon / ActivityPub, agentes de IA, cockpit, simulador de trânsito
- Implementação dos grupos G2–G5 (só pastas com `README.md` vazio)
- Commit e push, salvo pedido explícito

## Estrutura do monorepo

```text
fala-grande-natal/
  README.md                 # porta de entrada da plataforma
  contrato/                 # @context, schemas, tabela publica/consome
  g1-core/                  # Compose, seed, README operacional do G1
  g2-transito/README.md     # vazio
  g3-fediverso/README.md    # vazio
  g4-ia/README.md           # vazio
  g5-cockpit/README.md      # vazio
```

O código do G1 vive em `g1-core/`. O contrato compartilhado vive em `contrato/`, na raiz do monorepo (não em `docs/`). Specs e planos do G1 ficam em `g1-core/docs/superpowers/`.

## Topologia

Dois brokers físicos, tenant por município (aprovado pelo professor Valério):

| Broker | Container Orion | Porta host | Tenants (`Fiware-Service`) |
|---|---|---|---|
| A · Natal | `orion-natal` | `1026` | `natal` |
| B · Metro | `orion-metro` | `1027` | `parnamirim`, `saogoncalo`, `macaiba`, `extremoz` |

Cada Orion tem Mongo próprio. Federação nos dois sentidos via Context Source Registration: consultas sem `local=true` podem alcançar entidades nos dois brokers.

Os outros grupos apontam para:

- Natal → `http://localhost:1026`
- Demais municípios → `http://localhost:1027` com header `Fiware-Service: <tenant>`

## Stack

| Peça | Tecnologia | Papel |
|---|---|---|
| Context Broker | Orion-LD 1.4.x / 1.14 (imagem FIWARE estável NGSI-LD) | Estado atual NGSI-LD |
| Persistência do agora | MongoDB | Um Mongo por broker |
| Histórico | QuantumLeap + CrateDB (ou Timescale, conforme imagem estável do Compose) | Persistência temporal das notificações |
| Identidade | Keycloak | Realm e client básicos da plataforma |
| Orquestração | Docker Compose | Um Compose em `g1-core/` sobe o core |

Orion-LD sobe com flags necessárias à federação distribuída (equivalente a `-distributed` / experimentais documentadas na versão escolhida).

## Entidades que o G1 publica

Em **cada** tenant/município, o seed cria ao menos:

| Tipo | Quantidade mínima | Notas |
|---|---|---|
| `Municipality` | 1 | Identidade do município |
| `RoadSegment` | ≥ 1 | Trecho representativo (ex.: corredor BR-101 onde fizer sentido) |
| `WeatherObserved` | ≥ 1 | Contexto climático mínimo |

Modelos Smart Data Models quando existirem. IDs estáveis, por exemplo `urn:ngsi-ld:Municipality:Natal`.

## Contrato (`contrato/`)

O G1 versiona e publica:

1. **`@context` da turma** — JSON-LD com termos das extensões e ponte para Smart Data Models / NGSI-LD core.
2. **JSON Schemas** — `CitizenReport`, `DiscussionSummary`, `PolicyRecommendation` (extensões da turma).
3. **Tabela quem publica / quem consome** — espelho do enunciado:

| Entidade | Publica | Consome |
|---|---|---|
| WeatherObserved · RoadSegment · Municipality | G1 | todos |
| GtfsRoute · GtfsStop · Vehicle | G2 | G4 · G5 |
| TrafficFlowObserved · Alert | G2 | G4 · G5 |
| CitizenReport | G3 | G4 · G5 |
| DiscussionSummary · PolicyRecommendation | G4 | G5 · G3 |
| PolicyRecommendation.status | G5 | G3 · G4 |

Campos iniciais das extensões são proposta do G1; outros grupos podem completar depois sem quebrar o `@context` versionado.

## Compose e serviços (`g1-core/`)

Serviços mínimos:

- `mongo-natal`, `orion-natal`
- `mongo-metro`, `orion-metro`
- `crate` (ou Timescale), `quantumleap`
- `keycloak` (+ DB do Keycloak se a imagem exigir)
- `seed` — job one-shot: espera brokers, registra federação, cria entidades por tenant
- opcional: `schema-check` — valida JSON Schemas com ferramenta CLI

Portas publicadas (host):

| Porta | Serviço |
|---|---|
| 1026 | Orion Natal |
| 1027 | Orion Metro |
| 8668 | QuantumLeap (API) |
| 8080 | Keycloak HTTP |

Nomes e portas internas ficam documentados no README do G1.

## Federação

Após os brokers saudáveis, o seed:

1. Registra no Orion Natal a fonte Metro para tipos relevantes (no mínimo Municipality, RoadSegment, WeatherObserved; aberto a tipos futuros dos outros grupos).
2. Registra no Orion Metro a fonte Natal para os mesmos tipos.
3. Verifica com consulta cruzada (sem `local=true`) que uma entidade de um lado aparece via o outro.

## QuantumLeap

- Subscriptions (ou notificação equivalente) dos Orions para o QuantumLeap, cobrindo os tipos seedados.
- Após atualizar um atributo de `WeatherObserved`, o histórico deve ser consultável na API do QuantumLeap.
- O histórico não substitui a federação do “agora”: cada QL/Crate serve o que recebeu da(s) subscription(s) configuradas.

## Keycloak

- Realm `fala-grande-natal` (ou nome curto equivalente).
- Client confidencial ou público de demo documentado no README.
- Usuário admin/demo apenas para a plataforma subir e autenticar o client básico.
- Integração fina Orion↔Keycloak (PEP completo) não é obrigatória nesta entrega; o Keycloak precisa estar de pé e utilizável.

## README

- **Raiz `fala-grande-natal/README.md`**: o que é o monorepo, pastas, como subir o G1, como os outros grupos se conectam.
- **`g1-core/README.md`**: Compose, portas, tenants, seed, verificação, troubleshooting.
- **`g2`–`g5`**: `README.md` vazio.

## Verificação de aceite

1. `docker compose up -d --build` em `g1-core/` sobe a stack.
2. `GET` local por tenant retorna Municipality / RoadSegment / WeatherObserved.
3. Consulta federada entre os dois brokers funciona.
4. QuantumLeap retorna histórico após update de uma entidade seedada.
5. Keycloak responde na porta publicada; realm/client existem.
6. `contrato/` contém `@context`, schemas e a tabela publica/consome.

## Critérios de qualidade

- Sem dependência de runtime do `lab-fiware`.
- Um comando sobe o core.
- IDs e tenants estáveis e documentados.
- Texto dos README em português.
