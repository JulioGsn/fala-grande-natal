# Codespace central do G1 · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O G1 sobe o core FIWARE num GitHub Codespace e expõe Orion Natal, Orion Metro e o contrato por URLs públicas, para os outros grupos conectarem em sessões de integração.

**Architecture:** `.devcontainer/g1-core/devcontainer.json` cria um Codespace com Docker dentro e sobe `g1-core` a cada início. O seed espera o CrateDB antes de criar as subscriptions. O `reativar-subscriptions.sh` corrige as subscriptions que o Orion pausou, e o `verify.sh` passa a detectá-las. O `codespace-sessao.sh` prepara a sessão: confere a stack, torna as portas 1026, 1027 e 8008 públicas e imprime as URLs. Um guia explica aos grupos como conectar.

**Tech Stack:** Dev Containers / GitHub Codespaces, Docker Compose, Orion-LD 1.14, QuantumLeap + CrateDB 4.1.4, Python 3 (seed `requests`; `python3` nos scripts), bash, `gh`.

**Spec:** [`../specs/2026-12-18-codespace-central-design.md`](../specs/2026-12-18-codespace-central-design.md)

## Global Constraints

- Não alterar pastas de outros grupos (`g2-transito/`, `g3-fediverso/`, `g4-ia/`, `g5-cockpit/`).
- Sem commit/push: quem commita é o usuário. O passo "Commit" de cada task é **entregar os comandos** ao usuário.
- Ambiente local em uso para demonstração: ao final de cada teste destrutivo (parar CrateDB, pausar subscription), deixar as 5 subscriptions `active` e o histórico do QuantumLeap crescendo.
- Portas públicas só 1026, 1027, 8008; 8668, 4200 e 8080 continuam privadas.
- `Link`/`@context` dos grupos continuam `http://g1-context/context.jsonld`.
- Tenants: `natal` no broker Natal (1026); `parnamirim`, `saogoncalo`, `macaiba`, `extremoz` no broker Metro (1027).
- Textos de docs em português, no mesmo tom dos READMEs atuais.

## File map

| Path | Responsabilidade |
|---|---|
| `g1-core/seed/app.py` | Espera `CRATE_URL` antes das subscriptions |
| `g1-core/docker-compose.yml` | `seed`: env `CRATE_URL` + `depends_on crate-db healthy` |
| `g1-core/scripts/reativar-subscriptions.sh` (novo) | PATCH `isActive: true` em subscriptions não ativas |
| `g1-core/scripts/verify.sh` | Falha se subscription não estiver `active` |
| `.devcontainer/g1-core/devcontainer.json` (novo) | Codespace do G1 |
| `g1-core/scripts/codespace-sessao.sh` (novo) | Início de sessão: checa, publica portas, imprime URLs |
| `g1-core/docs/conectar-via-codespace.md` (novo) | Guia para os grupos |
| `g1-core/README.md`, `README.md` | Seção/link do Codespace central |

---

### Task 1: Seed espera o CrateDB

**Files:**
- Modify: `g1-core/seed/app.py` (constantes no topo; `main()`)
- Modify: `g1-core/docker-compose.yml` (serviço `seed`)

**Interfaces:**
- Produces: env `CRATE_URL` (default `http://crate-db:4200`); log `ready http://crate-db:4200/ -> 200` antes de `subscription ...`.

- [ ] **Step 1: Reproduzir o comportamento atual (teste falhando)**

Com a stack no ar, em `g1-core/`:

```bash
docker compose stop crate-db
timeout 60 docker compose run --rm --no-deps seed 2>&1 | tail -3
```

Esperado (bug): termina com `SEED_OK` em segundos, criando subscriptions com o CrateDB fora (não há linha `waiting http://crate-db:4200/`).

- [ ] **Step 2: Implementar a espera**

Em `seed/app.py`, depois de `QUANTUMLEAP = ...`:

```python
CRATE = os.environ.get("CRATE_URL", "http://crate-db:4200").rstrip("/")
```

Em `main()`, logo após `wait_http(f"{QUANTUMLEAP}/version")`:

```python
    # QuantumLeap responde /version mesmo sem CrateDB; sem ele as notificações falham e o Orion pausa a subscription.
    wait_http(f"{CRATE}/")
```

Em `docker-compose.yml`, serviço `seed`, adicionar em `depends_on`:

```yaml
      crate-db:
        condition: service_healthy
```

e em `environment`:

```yaml
      CRATE_URL: http://crate-db:4200
```

- [ ] **Step 3: Rodar o teste de novo (deve esperar)**

```bash
docker compose build seed
docker compose stop crate-db
(timeout 240 docker compose run --rm --no-deps seed > /tmp/seed-wait.log 2>&1 &)
sleep 20; grep -c 'waiting http://crate-db:4200/' /tmp/seed-wait.log   # esperado: >= 1
grep -c SEED_OK /tmp/seed-wait.log                                      # esperado: 0
docker compose start crate-db
sleep 60; grep -E 'ready http://crate-db:4200/|SEED_OK' /tmp/seed-wait.log
```

Esperado: `ready http://crate-db:4200/ -> 200` e depois `SEED_OK`.

- [ ] **Step 4: Restaurar o ambiente**

```bash
docker compose up -d
./scripts/verify.sh | tail -1   # VERIFY_OK
```

Se alguma subscription estiver pausada (o Step 1 pode ter causado), a Task 2 cobre; até lá, reativar com o PATCH manual da Task 2, Step 3.

- [ ] **Step 5: Commit (comandos para o usuário)**

```bash
git add g1-core/seed/app.py g1-core/docker-compose.yml
git commit -m "G1: seed espera o CrateDB antes de criar as subscriptions do QuantumLeap"
```

---

### Task 2: `reativar-subscriptions.sh` + checagem no `verify.sh`

**Files:**
- Create: `g1-core/scripts/reativar-subscriptions.sh`
- Modify: `g1-core/scripts/verify.sh` (depois do bloco `ok "subscription QL cobre CitizenReport"`)

**Interfaces:**
- Consumes: `NATAL` (default `http://localhost:1026`), `METRO` (default `http://localhost:1027`).
- Produces: `./scripts/reativar-subscriptions.sh` (exit 0; uma linha por subscription: `ok: <tenant> <id> active` ou `reativada: <tenant> <id> -> <status>`). `verify.sh` com `VERIFY_FAIL: subscription não ativa em <tenant> (...). Rode ./scripts/reativar-subscriptions.sh`.

- [ ] **Step 1: Adicionar a checagem ao `verify.sh` (teste)**

Inserir após `ok "subscription QL cobre CitizenReport"`:

```bash
# O Orion pausa a subscription quando o QuantumLeap falha (ex.: CrateDB fora) e não retoma sozinho.
for entry in "natal $NATAL" "parnamirim $METRO" "saogoncalo $METRO" "macaiba $METRO" "extremoz $METRO"; do
  read -r tenant base <<<"$entry"
  subs=$(curl -sf -H "NGSILD-Tenant: $tenant" "$base/ngsi-ld/v1/subscriptions") || fail "listar subscriptions $tenant"
  echo "$subs" | grep -q 'Subscription:QL:' || fail "subscription QL ausente em $tenant"
  parada=$(echo "$subs" | python3 -c 'import json,sys;print(" ".join(s["id"] for s in json.load(sys.stdin) if s.get("status")!="active"))')
  [ -z "$parada" ] || fail "subscription não ativa em $tenant ($parada). Rode ./scripts/reativar-subscriptions.sh"
done
ok "subscriptions QL ativas nos 5 tenants"
```

- [ ] **Step 2: Ver o teste falhar**

```bash
curl -s -X PATCH -H 'NGSILD-Tenant: parnamirim' -H 'Content-Type: application/json' \
  http://localhost:1027/ngsi-ld/v1/subscriptions/urn:ngsi-ld:Subscription:QL:Parnamirim -d '{"isActive": false}'
./scripts/verify.sh; echo "exit=$?"
```

Esperado: `VERIFY_FAIL: subscription não ativa em parnamirim (urn:ngsi-ld:Subscription:QL:Parnamirim). Rode ./scripts/reativar-subscriptions.sh` e `exit=1`.

- [ ] **Step 3: Criar `scripts/reativar-subscriptions.sh`**

```bash
#!/usr/bin/env bash
# Reativa subscriptions que o Orion pausou (ex.: CrateDB fora fez o QuantumLeap falhar).
set -euo pipefail

NATAL="${NATAL:-http://localhost:1026}"
METRO="${METRO:-http://localhost:1027}"

for entry in "natal $NATAL" "parnamirim $METRO" "saogoncalo $METRO" "macaiba $METRO" "extremoz $METRO"; do
  read -r tenant base <<<"$entry"
  subs=$(curl -sf -H "NGSILD-Tenant: $tenant" "$base/ngsi-ld/v1/subscriptions")
  while read -r id status; do
    [ -n "$id" ] || continue
    if [ "$status" = active ]; then
      echo "ok: $tenant $id active"
      continue
    fi
    curl -sf -X PATCH -H "NGSILD-Tenant: $tenant" -H 'Content-Type: application/json' \
      "$base/ngsi-ld/v1/subscriptions/$id" -d '{"isActive": true}' >/dev/null
    novo=$(curl -sf -H "NGSILD-Tenant: $tenant" "$base/ngsi-ld/v1/subscriptions/$id" \
      | python3 -c 'import json,sys;print(json.load(sys.stdin).get("status"))')
    echo "reativada: $tenant $id -> $novo"
  done < <(echo "$subs" | python3 -c 'import json,sys;[print(s["id"], s.get("status")) for s in json.load(sys.stdin)]')
done
```

```bash
chmod +x scripts/reativar-subscriptions.sh
```

- [ ] **Step 4: Ver o teste passar**

```bash
./scripts/reativar-subscriptions.sh
./scripts/verify.sh | tail -2
```

Esperado: `reativada: parnamirim urn:ngsi-ld:Subscription:QL:Parnamirim -> active`, as outras `ok: ... active`; depois `ok: subscriptions QL ativas nos 5 tenants` e `VERIFY_OK`. Rodar `reativar-subscriptions.sh` de novo: só linhas `ok:` (idempotente).

- [ ] **Step 5: Checagens estáticas**

```bash
bash -n scripts/reativar-subscriptions.sh scripts/verify.sh
docker run --rm -v "$PWD/scripts:/s:ro" koalaman/shellcheck:stable /s/reativar-subscriptions.sh /s/verify.sh
```

Esperado: sem erros (avisos de estilo pré-existentes no `verify.sh`, como `ql_ok` sem uso, podem ser ignorados).

- [ ] **Step 6: Commit (comandos para o usuário)**

```bash
git add g1-core/scripts/reativar-subscriptions.sh g1-core/scripts/verify.sh
git commit -m "G1: reativar-subscriptions.sh e verify.sh checa subscriptions pausadas"
```

---

### Task 3: Devcontainer + `codespace-sessao.sh`

**Files:**
- Create: `.devcontainer/g1-core/devcontainer.json`
- Create: `g1-core/scripts/codespace-sessao.sh`

**Interfaces:**
- Consumes: `./scripts/reativar-subscriptions.sh`, `./scripts/verify.sh` (Task 2); env do Codespace `CODESPACE_NAME`, `GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN`.
- Produces: URLs `https://${CODESPACE_NAME}-{1026,1027,8008}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}`.

- [ ] **Step 1: Criar `.devcontainer/g1-core/devcontainer.json`**

```json
{
  "name": "G1 · Core FIWARE (Codespace central)",
  "image": "mcr.microsoft.com/devcontainers/python:1-3.12-bookworm",
  "features": {
    "ghcr.io/devcontainers/features/docker-in-docker:2": {},
    "ghcr.io/devcontainers/features/github-cli:1": {}
  },
  "hostRequirements": {
    "cpus": 4,
    "memory": "16gb"
  },
  "postStartCommand": "cd g1-core && docker compose up -d --build",
  "forwardPorts": [1026, 1027, 8008, 8668, 4200, 8080],
  "portsAttributes": {
    "1026": { "label": "Orion Natal", "onAutoForward": "silent" },
    "1027": { "label": "Orion Metro", "onAutoForward": "silent" },
    "8008": { "label": "Contrato (@context)", "onAutoForward": "silent" },
    "8668": { "label": "QuantumLeap", "onAutoForward": "silent" },
    "4200": { "label": "CrateDB", "onAutoForward": "silent" },
    "8080": { "label": "Keycloak", "onAutoForward": "silent" }
  }
}
```

- [ ] **Step 2: Validar a configuração**

```bash
cd <raiz do repo>
python3 -m json.tool .devcontainer/g1-core/devcontainer.json >/dev/null && echo JSON_OK
npx -y @devcontainers/cli read-configuration --workspace-folder . --config .devcontainer/g1-core/devcontainer.json | python3 -c 'import json,sys;c=json.load(sys.stdin)["configuration"];print(c["name"], c["postStartCommand"])'
```

Esperado: `JSON_OK` e `G1 · Core FIWARE (Codespace central) cd g1-core && docker compose up -d --build`.

- [ ] **Step 3: Criar `g1-core/scripts/codespace-sessao.sh`**

```bash
#!/usr/bin/env bash
# Início de uma sessão de integração no Codespace central do G1.
# Confere a stack, deixa as portas 1026, 1027 e 8008 públicas e imprime as URLs para os grupos.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${CODESPACE_NAME:-}" ]; then
  echo "ERRO: rode este script dentro do Codespace do G1 (CODESPACE_NAME não definido)." >&2
  exit 1
fi
DOMINIO="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
url() { echo "https://${CODESPACE_NAME}-$1.${DOMINIO}"; }

echo "== Esperando o seed terminar"
for _ in $(seq 1 90); do
  [ "$(docker inspect g1-seed --format '{{.State.Status}} {{.State.ExitCode}}' 2>/dev/null)" = "exited 0" ] && break
  sleep 5
done
[ "$(docker inspect g1-seed --format '{{.State.Status}} {{.State.ExitCode}}' 2>/dev/null)" = "exited 0" ] \
  || { echo "ERRO: seed não terminou. Veja: cd g1-core && docker compose logs seed" >&2; exit 1; }

echo "== Subscriptions do QuantumLeap"
./scripts/reativar-subscriptions.sh

echo "== verify.sh"
./scripts/verify.sh

echo "== Portas públicas (1026, 1027, 8008)"
if ! gh codespace ports visibility 1026:public 1027:public 8008:public -c "$CODESPACE_NAME"; then
  cat >&2 <<'EOF'
AVISO: não consegui deixar as portas públicas pelo gh.
Faça na mão: aba PORTS > clique direito em 1026, 1027 e 8008 > Port Visibility > Public.
EOF
fi

cat <<EOF

== Texto para o grupo
Core do G1 no ar para a sessão de integração:
- Orion Natal (tenant natal): $(url 1026)
- Orion Metro (parnamirim, saogoncalo, macaiba, extremoz): $(url 1027)
- Contrato, só para ler: $(url 8008)/context.jsonld
No @context e no Link continuem usando http://g1-context/context.jsonld.
Guia: g1-core/docs/conectar-via-codespace.md
EOF
```

```bash
chmod +x g1-core/scripts/codespace-sessao.sh
```

- [ ] **Step 4: Testar fora do Codespace**

```bash
cd g1-core
bash -n scripts/codespace-sessao.sh
docker run --rm -v "$PWD/scripts:/s:ro" koalaman/shellcheck:stable /s/codespace-sessao.sh
env -u CODESPACE_NAME ./scripts/codespace-sessao.sh; echo "exit=$?"
```

Esperado: shellcheck sem erros; `ERRO: rode este script dentro do Codespace do G1 (CODESPACE_NAME não definido).` e `exit=1`.

- [ ] **Step 5: Simular o caminho feliz localmente (sem o `gh`)**

```bash
CODESPACE_NAME=teste-local GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN=app.github.dev ./scripts/codespace-sessao.sh
```

Esperado: subscriptions `ok`, `VERIFY_OK`, aviso de porta (o `gh` local falha porque o Codespace não existe) e o texto com `https://teste-local-1026.app.github.dev` etc. Exit 0.

- [ ] **Step 6: Commit (comandos para o usuário)**

```bash
git add .devcontainer/g1-core/devcontainer.json g1-core/scripts/codespace-sessao.sh
git commit -m "G1: Codespace central (devcontainer) e script de início de sessão"
```

---

### Task 4: Guia de conexão + READMEs

**Files:**
- Create: `g1-core/docs/conectar-via-codespace.md`
- Modify: `g1-core/README.md` (nova seção antes de `## Aviso aos grupos`)
- Modify: `README.md` (raiz, após a linha de "Portas, containers, tenants...")

- [ ] **Step 1: Criar `g1-core/docs/conectar-via-codespace.md`**

````markdown
# Conectar no core do G1 pelo Codespace

Em sessões de integração combinadas, o G1 sobe o core num GitHub Codespace e manda no grupo três URLs públicas. Cada grupo roda o próprio módulo onde quiser (na sua máquina ou no seu Codespace) e aponta para essas URLs.

| Serviço | URL na sessão | Tenants |
|---|---|---|
| Orion Natal | `https://<codespace>-1026.app.github.dev` | `natal` |
| Orion Metro | `https://<codespace>-1027.app.github.dev` | `parnamirim`, `saogoncalo`, `macaiba`, `extremoz` |
| Contrato (só leitura) | `https://<codespace>-8008.app.github.dev/context.jsonld` | — |

O `<codespace>` vem na mensagem do G1.

## O que muda no seu módulo

Só o endereço do broker. Tenants, headers e payloads continuam iguais.

- `http://orion-natal:1026` (ou `localhost:1026`) → URL do Orion Natal
- `http://orion-metro:1026` (ou `localhost:1027`) → URL do Orion Metro

**O `Link` e o `@context` não mudam:** continuem com `http://g1-context/context.jsonld`. Quem baixa esse arquivo é o Orion, que roda dentro do Codespace do G1 e enxerga `g1-context`. A URL pública da porta 8008 serve só para vocês lerem o contrato.

Exemplo para o G2 (`config/brokers.yaml`), trocando só o `broker_url`:

```yaml
# demais campos (name, slug, intermunicipal_tenant_key) continuam iguais
municipalities:
  natal:
    broker_url: "https://<codespace>-1026.app.github.dev"
    tenant: "natal"
  parnamirim:
    broker_url: "https://<codespace>-1027.app.github.dev"
    tenant: "parnamirim"
  # saogoncalo, macaiba e extremoz: mesma URL do Orion Metro
```

## Teste rápido

```bash
ORION=https://<codespace>-1026.app.github.dev
LINK='<http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"'
curl -s "$ORION/ngsi-ld/v1/entities?type=Municipality" -H 'NGSILD-Tenant: natal' -H "Link: $LINK"
```

Deve voltar o `Municipality` de Natal. Se voltar HTML do GitHub pedindo login, a porta ainda não está pública: avise o G1.

## Cuidados

- As portas são **públicas e sem autenticação** enquanto a sessão durar. Não gravem dados pessoais.
- Os dados são **compartilhados** entre os grupos: usem ids próprios (`urn:ngsi-ld:<Tipo>:<Município>:g2-...`).
- Fora da sessão o Codespace fica desligado e as URLs não respondem.

## Codespace do seu grupo (opcional)

Para rodar o seu módulo num Codespace sem subir o core do G1, crie `.devcontainer/<sua-pasta>/devcontainer.json` (ex.: `.devcontainer/g2-transito/`). Ao criar o Codespace, o GitHub mostra a lista de configurações e você escolhe a do seu grupo. A do G1 é `.devcontainer/g1-core/`.
````

- [ ] **Step 2: Seção no `g1-core/README.md`** (inserir antes de `## Aviso aos grupos`)

````markdown
## Codespace central

Para sessões de integração com os outros grupos, o core roda num GitHub Codespace (configuração `G1 · Core FIWARE`, em `.devcontainer/g1-core/`). A stack sobe sozinha quando o Codespace liga. No começo da sessão, no terminal do Codespace:

```bash
cd g1-core && ./scripts/codespace-sessao.sh
```

O script confere a stack, reativa subscriptions pausadas, deixa públicas só as portas 1026, 1027 e 8008 e imprime o texto com as URLs para o grupo. Guia para os grupos: [`docs/conectar-via-codespace.md`](docs/conectar-via-codespace.md).

Se o histórico do QuantumLeap parar (ex.: CrateDB reiniciou), rode `./scripts/reativar-subscriptions.sh`.
````

- [ ] **Step 3: Linha no `README.md` da raiz** (após "Portas, containers, tenants, Keycloak e QuantumLeap: ...")

```markdown
Sessões de integração pelo Codespace do G1: [`g1-core/docs/conectar-via-codespace.md`](g1-core/docs/conectar-via-codespace.md).
```

- [ ] **Step 4: Conferir links e trechos**

```bash
test -f g1-core/docs/conectar-via-codespace.md && rg -n 'conectar-via-codespace' README.md g1-core/README.md
rg -n 'g1-context/context.jsonld' g1-core/docs/conectar-via-codespace.md
```

Esperado: dois links encontrados; o guia cita `http://g1-context/context.jsonld`.

- [ ] **Step 5: Commit (comandos para o usuário)**

```bash
git add g1-core/docs/conectar-via-codespace.md g1-core/README.md README.md
git commit -m "G1: guia de conexão pelo Codespace central"
```

---

### Task 5: Aceite local ponta a ponta

**Files:** nenhum (só testes).

- [ ] **Step 1: Stack do zero**

```bash
cd g1-core
docker compose down -v && docker compose up -d --build
until docker compose logs seed | grep -q SEED_OK; do sleep 5; done
docker compose logs seed | grep -E 'ready http://crate-db:4200/'
./scripts/verify.sh | tail -2
```

Esperado: linha `ready http://crate-db:4200/ -> 200`, `ok: subscriptions QL ativas nos 5 tenants`, `VERIFY_OK`. O G2 (`g2-transito`) segue rodando e publicando (`docker logs --since 1m g2-transito | grep -c 204` > 0).

- [ ] **Step 2: Pausa real (CrateDB fora com tráfego do G2)**

```bash
docker compose stop crate-db; sleep 40; docker compose start crate-db
until [ "$(docker inspect g1-crate --format '{{.State.Health.Status}}')" = healthy ]; do sleep 3; done
./scripts/verify.sh; echo "exit=$?"      # esperado: VERIFY_FAIL ... Rode ./scripts/reativar-subscriptions.sh ; exit=1
./scripts/reativar-subscriptions.sh       # esperado: linhas "reativada: ... -> active"
./scripts/verify.sh | tail -1             # esperado: VERIFY_OK
```

- [ ] **Step 3: Histórico voltou a crescer**

```bash
q() { curl -s localhost:4200/_sql -H 'Content-Type: application/json' -d '{"stmt":"refresh table mtparnamirim.etvehicle"}' >/dev/null
      curl -s localhost:4200/_sql -H 'Content-Type: application/json' -d '{"stmt":"select count(*) from mtparnamirim.etvehicle"}'; echo; }
q; sleep 15; q
```

Esperado: a contagem aumenta.

---

### Task 6: Aceite no Codespace (depois do commit no `main`)

**Files:** nenhum. Quem cria o Codespace é o usuário.

- [x] **Step 1 (usuário):** GitHub → Code → Codespaces → `...` → *New with options* → Dev container configuration `G1 · Core FIWARE (Codespace central)` → 4-core. Esperar o terminal mostrar o `docker compose up` terminando.
- [x] **Step 2 (usuário):** no terminal do Codespace: `cd g1-core && ./scripts/codespace-sessao.sh`. Colar a saída aqui.
  - Se o CrateDB não ficar `healthy` (`docker compose ps`), colar `docker compose logs crate-db | tail -30` (suspeita: `vm.max_map_count`; o `discovery.type=single-node` deve evitar o bootstrap check).
  - Se o `gh` falhar na visibilidade, seguir o aviso (aba PORTS → Public) e seguir.
- [x] **Step 3 (agente, da máquina local, como "outro grupo"):**

```bash
ORION=https://<codespace>-1026.app.github.dev; METRO=https://<codespace>-1027.app.github.dev
LINK='<http://g1-context/context.jsonld>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"'
curl -s "$ORION/ngsi-ld/v1/entities?type=Municipality" -H 'NGSILD-Tenant: natal' -H "Link: $LINK"            # Municipality Natal
curl -s "$ORION/ngsi-ld/v1/entities?type=Municipality" -H 'NGSILD-Tenant: parnamirim' -H "Link: $LINK"       # federação: Parnamirim
curl -s -o /dev/null -w '%{http_code}\n' -X POST "$METRO/ngsi-ld/v1/entityOperations/upsert" \
  -H 'NGSILD-Tenant: parnamirim' -H 'Content-Type: application/ld+json' \
  -d '[{"id":"urn:ngsi-ld:Alert:Parnamirim:teste-codespace","type":"Alert","category":{"type":"Property","value":"traffic"},"@context":"http://g1-context/context.jsonld"}]'   # 201/204
curl -s "https://<codespace>-8008.app.github.dev/context.jsonld" | head -c 200                               # contrato
curl -s -X DELETE "$METRO/ngsi-ld/v1/entities/urn:ngsi-ld:Alert:Parnamirim:teste-codespace" -H 'NGSILD-Tenant: parnamirim' -o /dev/null -w '%{http_code}\n'   # 204
```

- [x] **Step 4 (agente):** G2 local apontando para o Codespace, sem alterar o repositório: copiar `g2-transito/config/brokers.yaml` para `/tmp/brokers-codespace.yaml` trocando os `broker_url`, rodar o container do G2 com esse arquivo montado (`docker run` da imagem do G2 com `-v /tmp/brokers-codespace.yaml:/app/config/brokers.yaml:ro`, sem a rede `fala-g1`) e conferir `204` no log e entidades `Vehicle` na URL pública. Parar o container de teste ao fim.
- [x] **Step 5:** registrar resultados no fim deste plano; o usuário para o Codespace.

## Resultado do aceite no Codespace (18/12/2026)

- Primeira criação caiu em modo de recuperação: a feature `docker-in-docker` quebrou no `apt-get` porque o repositório do Yarn da imagem base está com a chave GPG vencida (`NO_PUBKEY 62D54FD4003F6525`). Corrigido com `.devcontainer/g1-core/Dockerfile`, que remove esse repositório (commit `df1647f`), e *Rebuild Container*.
- Primeiro `codespace-sessao.sh` falhou só em `Keycloak HTTP 000`: o Keycloak ainda não respondia no primeiro boot. O script passou a esperar o Keycloak antes do `verify.sh`. Na segunda execução: `VERIFY_OK`, portas 1026, 1027 e 8008 públicas pelo `gh`, sem aviso.
- De fora, pelas URLs públicas: `/version` 200 nos dois brokers; contrato servido na 8008; `Municipality` Natal no tenant `natal`; federação (`Municipality` Parnamirim pelo broker Natal); upsert de `Alert` 201, GET ok, DELETE 204, GET depois 404.
- G2 local (imagem `g2-transito-g2-transito`, `brokers.yaml` temporário em `/tmp`, sem a rede `fala-g1`): upserts `204` nos dois brokers a cada 5 s; `Vehicle` visível no tenant `natal` pela URL pública. Container de teste parado.

