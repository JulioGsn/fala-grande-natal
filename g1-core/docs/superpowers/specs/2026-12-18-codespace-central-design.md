# Codespace central do G1 · design

Data: 18/12/2026 · Responsável: G1

## Objetivo

Cada grupo roda o próprio módulo separadamente. O G1 mantém um **Codespace central** com o core FIWARE, ligado em **sessões combinadas de integração**. Os outros grupos conectam nele pela internet, pelas URLs públicas do Codespace.

Fora do escopo:

- Codespaces dos outros grupos. Cada grupo cria a própria pasta em `.devcontainer/<grupo>/` usando o guia.
- Disponibilidade contínua. O Codespace desliga por inatividade e gasta a cota do dono.
- Autenticação nas portas públicas. Os dados são sintéticos e o Keycloak/PEP continua fora desta entrega.

## Restrições conhecidas

- **Visibilidade das portas.** O repositório é pessoal, então as portas são privadas (só o dono acessa) ou públicas (qualquer pessoa com a URL). Para outros grupos acessarem, as portas de integração precisam ser públicas.
- **Tornar a porta pública.** O `devcontainer.json` não define visibilidade. Isso é feito com `gh codespace ports visibility` ou, se falhar, manualmente pela aba Ports.
- **URLs.** O formato é `https://${CODESPACE_NAME}-<porta>.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}`. A URL é a mesma enquanto o Codespace existir, inclusive depois de parado e religado.
- **Subscriptions pausadas.** Se o QuantumLeap não consegue gravar no CrateDB, o Orion-LD pausa a subscription (`status: paused`, `isActive: false`) e não retoma sozinho. Isso foi visto em 18/12, quando o CrateDB ficou fora. Num Codespace religado a ordem de subida dos containers não é garantida, então o caso é provável.
- **`/health` do QuantumLeap trava** quando o CrateDB está fora, e por isso não serve como espera.

## Componentes

### 1. `.devcontainer/g1-core/devcontainer.json`

- Imagem `mcr.microsoft.com/devcontainers/python:1-3.12-bookworm` com as features `docker-in-docker` e `github-cli`. O Python é usado pelos scripts e o `gh` é usado para a visibilidade das portas.
- `hostRequirements`: 4 CPUs e 16 GB.
- `postStartCommand`: `cd g1-core && docker compose up -d --build`. Roda ao criar e a cada retomada; o `seed` volta a rodar porque o Compose reinicia containers parados.
- `forwardPorts` com rótulo: 1026 (Orion Natal), 1027 (Orion Metro), 8008 (contrato), 8668 (QuantumLeap), 4200 (CrateDB), 8080 (Keycloak). `onAutoForward: silent`.

### 2. Seed espera o CrateDB

Em `seed/app.py`, antes de criar as subscriptions, o seed espera `http://crate-db:4200/` responder 200 (`CRATE_URL`, com esse default). O seed já apaga e recria as subscriptions a cada execução, então elas nascem ativas.

### 3. `g1-core/scripts/reativar-subscriptions.sh`

Para os 5 tenants, faz `PATCH {"isActive": true}` em toda subscription com `status` diferente de `active` e imprime o estado final. Funciona local e no Codespace, chamando `localhost:1026/1027`.

### 4. `verify.sh` checa as subscriptions

Para os 5 tenants, falha se alguma subscription do QuantumLeap não estiver `active`. A mensagem de falha aponta para `reativar-subscriptions.sh`.

### 5. `g1-core/scripts/codespace-sessao.sh`

Roda no terminal do Codespace no início de cada sessão:

1. Sai com erro se `CODESPACE_NAME` não estiver definido (ou seja, se não for um Codespace).
2. Espera o `seed` terminar com `SEED_OK`.
3. Roda `reativar-subscriptions.sh` e depois `verify.sh`.
4. Torna públicas as portas 1026, 1027 e 8008. Se o `gh` falhar, mostra o passo manual pela aba Ports.
5. Imprime as URLs públicas e um texto pronto para colar no grupo.

As portas 8668, 4200 e 8080 continuam privadas.

### 6. Guia `g1-core/docs/conectar-via-codespace.md`

- O que muda para o grupo: o `broker_url` passa a ser a URL pública (Natal na 1026, Metro na 1027). Tenants e headers continuam iguais.
- **O `Link` não muda** (`http://g1-context/context.jsonld`), porque quem resolve o `@context` é o Orion, dentro do Codespace do G1. A URL pública da 8008 serve só para leitura humana ou ferramentas do grupo.
- Exemplo de `brokers.yaml` para o G2 e um `curl` de teste.
- Avisos:
  - as portas são públicas sem autenticação e só existem durante a sessão;
  - os dados são compartilhados, então cada grupo usa ids próprios;
  - não gravar dados pessoais.
- Como um grupo cria o próprio `.devcontainer/<grupo>/` sem subir o core do G1.

### 7. READMEs

O `g1-core/README.md` ganha uma seção "Codespace central" que aponta para o guia e para o script de sessão. A raiz do repositório ganha uma linha apontando para o guia.

## Fluxo de uma sessão

1. O G1 abre o Codespace `g1-core`, e o `postStartCommand` sobe a stack.
2. O G1 roda `./scripts/codespace-sessao.sh` e cola as URLs no grupo.
3. Os grupos trocam o `broker_url` e rodam os próprios módulos (local ou no Codespace deles).
4. No fim, o G1 para o Codespace, e as URLs deixam de responder.

## Testes

**Local, antes do commit:**

- O JSON do `devcontainer.json` é válido. Se o CLI `@devcontainers/cli` estiver disponível, `devcontainer read-configuration`.
- `bash -n` e `shellcheck` (se houver) nos scripts novos.
- `docker compose down -v` e `up`, depois `SEED_OK` e `VERIFY_OK`.
- **Pausa reproduzida:** parar o CrateDB, gerar tráfego (G2) até as subscriptions pausarem e religar o CrateDB. O `verify.sh` deve falhar apontando o script; depois de `reativar-subscriptions.sh`, `VERIFY_OK` e o histórico do QuantumLeap voltando a crescer.
- `codespace-sessao.sh` fora de Codespace deve sair com a mensagem de erro.

**No Codespace, depois do commit (o dono cria):**

- A stack sobe sozinha e o `codespace-sessao.sh` mostra as URLs.
- De fora, numa máquina local fazendo papel de outro grupo:
  - `curl` na URL pública da 1026 com `NGSILD-Tenant` e `Link` encontra `Municipality`;
  - um upsert de teste retorna 201 ou 204;
  - a federação funciona pela URL pública;
  - o G2 local, com `brokers.yaml` apontando para as URLs públicas, publica sem erro.
- Se o CrateDB não subir (`vm.max_map_count`), registrar e tratar no plano.
