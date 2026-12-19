# Questões do prof. Valério ao G1: o que descobrimos e o que mudou

O professor fez duas perguntas ao G1:

1. **Versionamento do `@context` do Orion:** se mudar o contrato, quebra algo?
2. **Regra de compartilhamento:** Parnamirim aceita compartilhar a posição dos ônibus com Natal, mas não os relatos dos cidadãos. Em que ponto da arquitetura essa regra existe hoje? Ver políticas de uso (ODRL) e o FIWARE Data Space Connector, e decidir o que cabe num projeto de quatro semanas.

Respondemos com experimentos no ambiente local (tenants de teste, apagados depois) e com leituras no Codespace, sobre os dados reais dos grupos. Este documento resume as respostas e as mudanças aplicadas no G1. Nenhum grupo precisa mudar código: as URLs, os tenants, os headers e o `@context` continuam os mesmos.

## 1. Versionamento do `@context`

### O que descobrimos

Mudar o contrato quebra, e de forma silenciosa: o Orion não dá erro, os dados somem das consultas ou voltam com outro nome.

O Orion-LD usa o `@context` para trocar os nomes curtos (`description`) pela URI completa, e **é a URI que fica gravada**. Nos testes:

| Mudança no contrato | Efeito |
|---|---|
| Editar o arquivo no mesmo endereço | O Orion continua com a versão antiga. O `@context` fica em cache no MongoDB (`orionld.contexts`) e sobrevive a reinício. Cada broker pode ficar com uma versão diferente. |
| Mudar a URI de um termo | Os dados antigos ficam órfãos: voltam com a URI longa, e o filtro `q=` só encontra os da mesma versão. |
| Remover um termo | O dado volta com a URI longa no lugar do nome curto; quem lê `entidade["nome"]` quebra. |
| Mudar a URI de um tipo | `type=X` passa a devolver lista vazia. |
| Acrescentar um termo | Seguro para dados novos. Só deixa órfão o que já tinha sido gravado com esse nome antes de o termo existir (caiu no `@vocab` do core ETSI). Quase aconteceu com os termos do G3 antes do commit `f71a90c`. |
| Mudar o JSON Schema | Nada no broker: o Orion não valida schema. O `DiscussionSummary` do G4 entrou sem o `scope` obrigatório. |

### O que mudou

- **Regra de versão.** `contrato/context.jsonld` é a versão 1 e só aceita acréscimo de termos. Remover um termo ou mudar a URI de um termo ou tipo exige publicar `context-v2.jsonld` ao lado, sem editar o atual.
- **`scripts/checar-contrato.sh`.** Compara o `context.jsonld` com o último commit (ou outra referência do git) e falha (`CONTRATO_QUEBRA`) se algum termo foi removido ou mudou de URI. O G1 roda antes de cada commit no contrato.
- **`scripts/recarregar-contexto.sh`.** Apaga o `@context` do contrato do cache dos dois Orion e força o download da versão atual. O `codespace-sessao.sh` passou a rodar esse script, porque um `git pull` pode trazer contrato novo.
- **Verificação no `verify.sh`.** Compara a data do `@context` em cache em cada Orion com a do arquivo servido pelo nginx e falha se o cache estiver mais velho, indicando o script de recarga.

## 2. Regra "Parnamirim compartilha ônibus, mas não relatos"

### O que descobrimos

A regra não existia em lugar nenhum, nem no Keycloak:

- Consultando o broker de Natal com o tenant `parnamirim`, a federação trazia os 2 `Vehicle` **e os 9 `CitizenReport`** de Parnamirim (pseudônimo, coordenadas, endereço).
- Qualquer um lia os relatos direto no broker Metro, sem token. Com um token falso (`Authorization: Bearer qualquercoisa`), 200.
- O Keycloak tem um papel (`user`), um client (`plataforma`) e um usuário (`demo`). Nada diz de qual município é a pessoa, e nada entre o usuário e o Orion confere token.
- Limitar a federação por tipo esconde o relato da consulta por tipo, mas a **consulta pelo id** do relato atravessa a federação mesmo assim (Orion-LD 1.14). Filtro de federação não é controle de acesso.

O FIWARE Data Space Connector resolveria a pergunta por completo (identidade verificável, PAP/PDP com ODRL, PEP), mas exige muitos componentes novos para quatro semanas. Escolhemos um caminho mais curto: a política escrita em ODRL e um PEP próprio que a lê.

### O que mudou

- **Federação sem `CitizenReport`.** O seed não registra mais `CitizenReport` na federação entre os brokers. Relato de cidadão se lê no broker do próprio município.
- **Política ODRL.** `contrato/politicas/compartilhamento-metropolitano.odrl.jsonld`: Parnamirim permite que Natal leia `Vehicle` e proíbe que leia `CitizenReport`. Convenções em [`contrato/politicas/README.md`](../../contrato/politicas/README.md).
- **PEP em modo observação.** Um proxy (`g1-core/pep/`) fica na frente de cada Orion, nas mesmas portas 1026 e 1027. Para cada leitura, ele descobre o tenant, o tipo (pelo `type=`, pelo id `urn:ngsi-ld:<Tipo>:...` ou pelo corpo da query em lote) e o município de quem pede (claim `municipio` do token, quando houver). Compara com a política e registra se **bloquearia** ou **permitiria**. Não bloqueia nada e não exige token. As decisões ficam em `/pep/decisoes`.

Teste local depois das mudanças:

| Pedido | Resposta | Decisão registrada |
|---|---|---|
| Natal, tenant `parnamirim`, `type=Vehicle` | 2 ônibus (federação) | permitiria |
| Natal, tenant `parnamirim`, `type=CitizenReport` | 0 (antes: todos os relatos) | bloquearia: pedido sem identidade |
| Natal, relato de Parnamirim pelo id | 200 (vazamento conhecido, ver abaixo) | bloquearia: pedido sem identidade |
| Metro, relatos de Parnamirim, token com `municipio: natal` | 200 | bloquearia: proibição ODRL |
| Metro, relatos de Parnamirim, token com `municipio: parnamirim` | 200 | permitiria: dono dos dados |

O `verify.sh` passa inteiro através do PEP, os cabeçalhos do Orion (`Location`, `NGSILD-Results-Count`) chegam intactos, e o G2 continuou publicando.

## O que falta (e por quê)

- **Bloquear de verdade.** Hoje o PEP só observa. Para bloquear, ele precisa exigir o token e validar a assinatura no Keycloak, e o Keycloak precisa da claim `municipio` em cada usuário. Isso obrigaria todos os grupos a obter token antes de cada chamada, então ficou para depois que as integrações estabilizarem. Os registros de `/pep/decisoes` mostram o que quebraria nesse dia.
- **Consulta por id na federação.** Enquanto o PEP não bloqueia, o relato de Parnamirim pedido pelo id no broker de Natal ainda atravessa. Com bloqueio ligado, o PEP barra esse pedido, porque o tipo sai do próprio id.
- **Acesso por dentro da rede Docker.** Quem está na rede `fala-g1` e usa `orion-natal:1026` fala direto com o Orion, sem passar pelo PEP. É o caso do seed, do QuantumLeap e dos módulos que rodam no mesmo host. Nas sessões do Codespace, os grupos entram pelas URLs públicas e passam pelo PEP.
- **Federação passa por dentro.** Na consulta federada, o Orion de Natal chama `orion-metro:1026` pela rede Docker, sem passar pelo PEP do Metro. Quem decide é o PEP de Natal, na entrada do pedido, e por isso ele avalia também os tenants do Metro.
- **Data Space Connector.** Fica como evolução: a política ODRL já está no formato que ele usa.
