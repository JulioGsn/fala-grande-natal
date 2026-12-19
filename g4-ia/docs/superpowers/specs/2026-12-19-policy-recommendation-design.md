# G4 · Correlação e publicação de PolicyRecommendation

Data: 2026-12-19 · Branch: `feat/g4-ia-policy-recommendation`

## Intenção e porquê

O contrato da turma (`contrato/publica-consome.md`) diz que o G4 publica
`DiscussionSummary` **e** `PolicyRecommendation`. Hoje só a primeira existe: o
`webhook.py` se inscreve em `CitizenReport`, guarda os relatos em SQLite e gera
uma síntese com o Groq.

Falta a metade que dá sentido ao módulo. A `PolicyRecommendation` é a entidade
que o G5 mostra na fila de aprovação do gestor, e sem ela a cadeia da demo final
(slide 13: G2 alerta → G3 relata → **G4 correlaciona** → G5 decide → G3 devolve)
não fecha. A nota de integração coletiva (35%) depende desse elo.

O que o G4 precisa fazer é perceber que um alerta de trânsito do G2 e um punhado
de relatos do G3 são a mesma história, e escrever uma proposta com as evidências
que sustentam essa leitura.

## Objetivos

- Ler `Alert` e `TrafficFlowObserved` (G2) e `CitizenReport` (G3) nos tenants da
  região metropolitana.
- Correlacionar essas entidades por trecho de via e janela de tempo.
- Publicar `PolicyRecommendation` com `status: emAnalise` e evidências rastreáveis
  até entidades reais do broker.
- Preencher também os campos opcionais que o agregador do G5 já lê
  (`corridor`, `affectedMunicipalities`, `sourceReports`), para o cockpit mostrar
  a recomendação completa em vez de um card vazio.
- Continuar funcionando com o Groq indisponível.

## Não-objetivos

- Decidir política pública. Quem aprova é o gestor, pelo G5. O G4 propõe.
- Substituir ou reescrever o fluxo de `DiscussionSummary` que já funciona.
- Escrever em entidades de outros grupos.
- Interface gráfica. O G4 é API, quem tem tela é o G5.

## Anti-objetivos

Coisas que tornam a entrega um fracasso mesmo que o código rode:

- **Evidência inventada.** Uma `evidence` com frases que o modelo escreveu e que
  não correspondem a nenhuma entidade do broker é pior do que não publicar nada:
  o gestor decidiria em cima de ficção, e o slide 14 ("IA responsável") seria
  violado na cara do professor.
- **Enxurrada de recomendações.** Gerar uma entidade nova a cada consulta
  entope a fila do G5 com duplicatas da mesma ocorrência.
- **Demo refém da internet.** Se a apresentação depende de uma chamada ao Groq
  dar certo ao vivo, uma cota estourada derruba a nota.

## Restrições

Vindas do contrato, do ambiente e do que foi verificado na prática em 19/12:

- **Só via Orion-LD.** Nenhuma chamada direta entre grupos (regra de ouro, slide 5).
- **Broker compartilhado.** IDs com prefixo do grupo: `urn:ngsi-ld:<Tipo>:g4-...`.
- **`@context` fixo** em `http://g1-context/context.jsonld`, inclusive no header
  `Link`. Quem resolve esse endereço é o Orion, não nós.
- **Schema.** `contrato/schemas/PolicyRecommendation.schema.json` exige `id`,
  `type`, `municipality`, `scope`, `summary`, `status`, `evidence`. `scope` é
  `intra` ou `inter`; `status` começa em `emAnalise`.
- **Federação funciona, e `local=true` a desliga.** Verificado: consultar o Orion
  de Natal com `NGSILD-Tenant: parnamirim` devolve entidades que moram
  fisicamente no Orion Metro; com `local=true` volta vazio. O `sync_citizen_reports`
  atual usa `local=true` ([webhook.py:193](../../../webhook.py)), o que impede o G4
  de enxergar os outros municípios. Esse parâmetro sai.
- **`scope` não sobrevive ao Orion-LD.** Ver "O diagnóstico" abaixo.
- **Trânsito é estado, não evento.** O G2 reescreve as mesmas entidades
  (`urn:ngsi-ld:TrafficFlowObserved:Natal:BR101`) a cada 5 segundos. Subscrição
  nesses tipos gera notificação a cada ciclo, por entidade.
- **Codespace.** Endpoint de notificação precisa de URL pública. Consulta (GET)
  não precisa. Isso favorece consultar em vez de assinar para os tipos do G2.

## Decidido · o atributo de escopo é `scopeLevel`

**19/12:** o professor aprovou manter `scopeLevel`, para o dado não se perder.
O G4 publica assim desde a primeira versão, então não há mudança de código.
Permanece em aberto, do lado dos outros grupos: o `contrato/` ainda declara
`scope` (nos dois schemas e no `context.jsonld`), e o G5 ainda lê `scope`.
Enquanto isso não acompanhar, as entidades do G4 não validam contra o schema
e o cockpit segue deduzindo o escopo por `affectedMunicipalities`.

O diagnóstico que levou a essa decisão fica registrado abaixo.

## O diagnóstico · por que não dá para usar `scope`

Verificado contra Orion-LD 1.14.0 em 19/12, no ambiente local:

`scope` é palavra reservada do NGSI-LD (escopos de entidade). O Orion **aceita o
POST com HTTP 201 e descarta o atributo em silêncio**, mesmo com o termo definido
no `context.jsonld` da turma. Testado nas duas formas: como `Property`
(`{"type":"Property","value":"inter"}`) e como escopo nativo (`"scope":"/inter"`).
Nos dois casos o atributo some do GET. Um nome qualquer que não colida
(`policyScope`) sobrevive normalmente. O parâmetro `scopeQ` também não existe
nesta build: devolve `400 Unknown URI parameter`.

Consequências:

- `contrato/schemas/PolicyRecommendation.schema.json` e
  `DiscussionSummary.schema.json` exigem `scope`. Nenhuma entidade publicada
  satisfaz o schema — e conformidade NGSI-LD é 30% da nota.
- O fluxo de `DiscussionSummary` **já publicado pelo G4 perde `scope` hoje**.
  Passou despercebido porque ninguém releu a entidade depois de criar.
- O G5 filtra por `scope` e entrega "painel separado por escopo local e regional"
  (slide 11). Com dado do G4, esse filtro nunca vai funcionar.

O G4 publica com **`scopeLevel`**, por variável de ambiente (`SCOPE_ATTRIBUTE`),
decisão aprovada pelo professor em 19/12. Escolhido assim: serve às duas
entidades (`policyScope` ficaria errado no `DiscussionSummary`), segue o
camelCase em inglês do resto do contrato e não colide com palavra reservada.
Verificado que sobrevive ao Orion e que `q=scopeLevel=="inter"` filtra —
inclusive sem estar no `context.jsonld`, o que desbloqueou o G4 sem depender
da atualização do contrato.

Também verificado no MongoDB: a entidade criada com escopo nativo
(`"scope": "/inter"`) não guarda campo `scope` nenhum no documento. O Orion
descarta na entrada, antes de persistir — não é caso de gravar e não devolver.

## Abordagens consideradas

### A. A regra correlaciona, o LLM redige · **escolhida**

Código determinístico decide o que se relaciona e monta a lista de evidências a
partir dos valores das entidades. O Groq recebe essas evidências e escreve só o
parágrafo do `summary`.

Troca: menos "inteligente" na superfície; a descoberta de padrões se limita ao
que a regra prevê.

Ganha: evidência auditável (cada item aponta a uma entidade real), resultado
igual a cada execução na hora da demo, e degradação graciosa — sem Groq, o
`summary` cai para um texto montado a partir das próprias evidências.

### B. O LLM correlaciona e redige

Manda-se alertas, fluxos e relatos ao modelo e pede-se que ele encontre as
relações e proponha a intervenção.

Rejeitada **por ora**, não em definitivo: é para onde o grupo quer ir. Os dois
problemas hoje são que a `evidence` deixaria de ser verificável e que o resultado
varia entre execuções, o que é ruim numa demo avaliada.

### C. Assinar tudo por subscription

Inscrever o webhook em `Alert` e `TrafficFlowObserved` como já se faz com
`CitizenReport`.

Descartada pelas restrições acima: as entidades do G2 são reescritas a cada 5 s
(notificação contínua) e, no Codespace, exigiria expor uma URL pública do G4.

### Decisão

**A**, com o ponto de troca para **B** isolado desde o início (ver abaixo).

## O desenho

### Pipeline

Quatro etapas, cada uma uma função separada:

```
coletar(tenants)  →  correlacionar(entidades)  →  redigir(candidato)  →  publicar(entidade)
```

`correlacionar` é o **ponto de troca A↔B**. Assinatura fixa:

```
correlacionar(entidades: list[dict]) -> list[Candidato]
```

onde `Candidato` carrega: corredor, municípios envolvidos, entidades-fonte
(alertas, fluxos, relatos) e a lista de evidências. Trocar para B é escrever uma
segunda implementação dessa função e selecionar qual roda. As outras três etapas
não mudam. Isso também permite rodar as duas no mesmo cenário e comparar — a
versão determinística vira gabarito da versão LLM.

### Coleta

Uma URL de broker (`BROKER_URI`) e uma lista de tenants (`BROKER_TENANTS`,
ex.: `natal,parnamirim`). Para cada tenant, GET de `Alert`,
`TrafficFlowObserved` e `CitizenReport`, **sem `local=true`**, com o header
`Link` do contrato.

Relatos continuam também chegando pela subscrição já existente e indo para o
SQLite — esse fluxo fica como está.

### Regra de correlação

Agrupa por `corridor` (ex.: `"BR-101"`), que tanto `Alert` quanto
`TrafficFlowObserved` trazem. Um candidato nasce quando, na mesma janela de
tempo, coexistem:

1. ao menos um `Alert` de categoria `traffic` no corredor;
2. ao menos um `TrafficFlowObserved` do corredor com `congested: true` ou
   `averageVehicleSpeed` abaixo do limiar;
3. ao menos N `CitizenReport` ligados ao corredor — por `refRoadSegment` igual
   ao do alerta, ou por `theme` em (`transito`, `transporte`) no mesmo município.

Os três critérios juntos é que fazem a regra discriminar. No cenário de teste
montado em 19/12, a Av. Prudente de Morais tem alerta ausente e fluxo a 42,5 km/h,
então o relato do semáforo não entra na recomendação da BR-101; os relatos de
saúde e segurança também ficam de fora.

- escopo (`scopeLevel`): `inter` se as entidades casadas envolvem mais de um `Municipality`,
  senão `intra`.
- `municipality`: o município do alerta mais severo (origem da ocorrência).
- `affectedMunicipalities`: todos os municípios envolvidos.
- `sourceReports`: os IDs dos `CitizenReport` que entraram.

### Evidências

Cada item é uma frase montada a partir de um valor lido de uma entidade, e
rastreável a ela. Por exemplo, do cenário real de 19/12:

```
"Alerta de acidente na BR-101, severidade high (urn:ngsi-ld:Alert:Parnamirim:BR101-acidente)"
"Velocidade média de 13,1 km/h no trecho Parnamirim da BR-101, via congestionada"
"Velocidade média de 10,6 km/h no trecho Natal da BR-101, via congestionada"
"5 relatos de cidadãos sobre trânsito e transporte na BR-101 em Parnamirim e Natal"
```

Nenhuma frase do `evidence` é escrita pelo modelo.

### Texto e idempotência

O Groq recebe as evidências e escreve o `summary` — a proposta de intervenção em
linguagem de gestor. Indisponível ou sem chave, cai para um texto montado das
evidências; a recomendação é publicada de qualquer jeito.

O prompt enviado e o modelo usado ficam registrados junto da recomendação, para
atender "registrar custos e prompts" (slide 14).

ID determinístico a partir do corredor e da janela:
`urn:ngsi-ld:PolicyRecommendation:g4-<corredor-slug>-<AAAAMMDDHHMM>`. A mesma
ocorrência na mesma janela atualiza a entidade em vez de criar outra, o que
resolve o anti-objetivo da enxurrada.

### Gatilho

`POST /policy-recommendation`, no mesmo padrão do `/discussion-summary` que já
existe. Manual, previsível, fácil de disparar na demo.

## O que fica a critério de quem implementa

- Limiar de velocidade e duração da janela de tempo.
- Quantos relatos são "suficientes" (o N da regra).
- Redação do prompt do Groq.
- Como registrar prompt e modelo na entidade (atributo próprio ou log).
- Organização dos arquivos: se o `webhook.py` cresce demais, separar em módulos.
