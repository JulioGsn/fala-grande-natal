# Conectar no core do G1 pelo Codespace

> O ambiente de integração agora é a VM (`http://2.31.132.32:1026` e `:1027`); ver [Ambiente de integração](../../README.md#ambiente-de-integração-vm). Este guia vale para o Codespace do G1, que fica de reserva caso a VM caia. O que muda no seu módulo é o mesmo nos dois casos: só a URL dos brokers.

Em sessões de integração combinadas, o G1 sobe o core num GitHub Codespace e manda no grupo quatro URLs públicas. Cada grupo roda o próprio módulo onde quiser (na sua máquina ou no seu Codespace) e aponta para essas URLs.

| Serviço | URL na sessão | Tenants |
|---|---|---|
| Orion Natal | `https://<codespace>-1026.app.github.dev` | `natal` |
| Orion Metro | `https://<codespace>-1027.app.github.dev` | `parnamirim`, `saogoncalo`, `macaiba`, `extremoz` |
| Contrato (só leitura) | `https://<codespace>-8008.app.github.dev/context.jsonld` | — |
| QuantumLeap (histórico) | `https://<codespace>-8668.app.github.dev` | header `Fiware-Service: <tenant>` |

O `<codespace>` vem na mensagem do G1, quando o Codespace for ligado.

## O que muda no seu módulo

Principalmente o endereço do broker. Tenants, headers e payloads continuam iguais.

- `http://orion-natal:1026` (ou `localhost:1026`) → URL do Orion Natal
- `http://orion-metro:1026` (ou `localhost:1027`) → URL do Orion Metro

Mais três pontos:

- **Rede `fala-g1`:** se o `docker-compose.yml` do seu módulo usa a rede externa `fala-g1` e o core do G1 não está rodando na sua máquina, crie a rede uma vez: `docker network create fala-g1`.
- **Subscriptions e notificações:** o Orion roda no Codespace do G1, então o endpoint de notificação de uma subscription precisa ser uma URL pública, acessível pela internet (ex.: uma porta pública do seu próprio Codespace). `localhost` ou nome de container não funcionam. Use ids próprios nessas subscriptions.

- **HTTPS e CA própria:** as URLs do Codespace usam certificado público. Se o seu módulo troca as CAs confiáveis por uma CA local (ex.: `REQUESTS_CA_BUNDLE` apontando só para o `ca.crt` de um ambiente de teste), a chamada ao Orion falha com `SSLError`. Aponte para um bundle com as CAs do sistema mais a sua.

**O `Link` e o `@context` não mudam:** continuem com `http://g1-context/context.jsonld`. Quem baixa esse arquivo é o Orion, que roda dentro do Codespace do G1 e enxerga `g1-context`. A URL pública da porta 8008 serve só para vocês lerem o contrato.

Exemplo para o G2 (`config/brokers.yaml`), trocando só o `broker_url`:

```yaml
# demais campos (name, slug) e o intermunicipal_tenant_key do topo continuam iguais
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
- Os dados são **compartilhados** entre os grupos: usem ids próprios (`urn:ngsi-ld:<Tipo>:<Município>:<grupo>-...`).
- Fora da sessão o Codespace fica desligado e as URLs não respondem.

## Codespace do seu grupo (opcional)

Para rodar o seu módulo num Codespace sem subir o core do G1, crie `.devcontainer/<sua-pasta>/devcontainer.json` (ex.: `.devcontainer/g2-transito/`). Ao criar o Codespace, o GitHub mostra a lista de configurações e você escolhe a do seu grupo. A do G1 é `.devcontainer/g1-core/`.
