# G3

O G3 é o único grupo que lida com usuários reais e também fecha o ciclo da demo: recebe os relatos no passo 2 e publica a devolutiva no passo 5.

## Arquitetura do G3

1. **Instâncias Mastodon (v4.7.9), uma por município.** Natal e Parnamirim já estão no ar e federando. São Gonçalo, Macaíba e Extremoz podem entrar depois como contas @cidade numa dessas instâncias, para poupar memória (cada instância usa cerca de 1 GB).
2. **Bot de ingestão (fediverso → NGSI-LD).** Escuta posts e menções, normaliza e faz upsert de CitizenReport no Orion-LD do município.
3. **Bot de devolutiva (NGSI-LD → fediverso).** Recebe a notificação de uma subscrição NGSI-LD sobre PolicyRecommendation. Quando o status vira aprovado, responde nas threads originais e publica nas contas @cidade envolvidas. Quem chama o bot é o Orion, não o G5, o que respeita a regra de ouro.

## Federação e HTTPS

A federação exige TLS. Está resolvido no próprio docker compose: um Caddy com autoridade certificadora local e aliases de rede do Docker. Um domínio real com Let's Encrypt (DNS challenge) fica como opção para a apresentação. O host de cada instância não pode mudar, porque a identidade ActivityPub das contas fica presa a ele.

## Ingestão: cuidados

- **Ler cada instância localmente** (hashtags com local=true, um token por instância), para não receber o mesmo post duas vezes por causa da federação.
- **Polling** a cada 5 s com min_id. O cursor só avança depois de gravar no Orion, então uma queda não perde posts.
- **Idempotência:** ID urn:ngsi-ld:CitizenReport:\<HMAC da URI do post com salt privado\>. Um hash simples permitiria ligar o relato ao post, que é público.
- **Geolocalização:** o município sai da instância ou da hashtag; o local, de um gazetteer de bairros e vias, casando nomes como "BR-101" com o RoadSegment do G1 (refRoadSegment).
- **Categorização inicial** por hashtag e palavras-chave (#transito/#trânsito, #onibus, #saude, #seguranca), com e sem acento, gerando o `theme` do contrato (#onibus vira `transporte`). Classificação com LLM é tarefa do G4.
- **LGPD:** autor só como hash com salt; coordenadas com 3 casas decimais (cerca de 100 m); sem handle nem menções a pessoas no texto; o vínculo entre relato e post original fica num SQLite privado do bot, fora do Orion.

## Contrato do CitizenReport

O G1 publicou o schema em `contrato/schemas/CitizenReport.schema.json`. Os campos obrigatórios são `theme`, `municipality`, `location`, `channel` e `description`. O schema se descreve como "base Open311", mas não usa nomes do Open311; como aceita campos extras, o G3 acrescenta alguns do Open311 como opcionais (aceitos pelo G1 em 17/12).

```json
{
  "id": "urn:ngsi-ld:CitizenReport:<sha256>",
  "type": "CitizenReport",
  "theme": {"type": "Property", "value": "transito"},
  "description": {"type": "Property", "value": "Ônibus parado há 40 min na BR-101 sentido Natal"},
  "channel": {"type": "Property", "value": "fediverse"},
  "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
  "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.263, -5.916]}},
  "service_request_id": {"type": "Property", "value": "<sha256>"},
  "requested_datetime": {"type": "Property", "value": {"@type": "DateTime", "@value": "2026-12-20T07:42:00Z"}},
  "status": {"type": "Property", "value": "open"},
  "address_string": {"type": "Property", "value": "BR-101 sentido Natal, Parnamirim"},
  "reporterPseudonym": {"type": "Property", "value": "<hash>"},
  "refRoadSegment": {"type": "Relationship", "object": "urn:ngsi-ld:RoadSegment:Parnamirim:BR101"}
}
```

- **Obrigatórios do contrato:** `theme` (`transito`, `transporte`, `saude`, `seguranca` ou `outro`), `description`, `channel`, `municipality` e `location`.
- **Extras do G3:** `service_request_id`, `requested_datetime`, `status`, `address_string` (campos do Open311), `reporterPseudonym` e `refRoadSegment`. Na devolutiva, o relato passa a `closed`.
- **IDs do G1** usam maiúscula: `Municipality:Natal`, `Parnamirim`, `SaoGoncalo`, `Macaiba`, `Extremoz`. O `RoadSegment` existente é um BR101 por município.
- **Onde gravar:** Natal em `localhost:1026` com tenant `natal`; os demais municípios em `localhost:1027`, cada um com o seu tenant (header `NGSILD-Tenant`).
- **Relato sem local reconhecido:** como `location` é obrigatória, usamos o centroide do município, sem address_string nem refRoadSegment.
- **LGPD:** não usamos `email`, `first_name`, `last_name`, `phone`, `account_id`, `device_id` nem `media_url`.

Acordos que decidem se a devolutiva funciona (pedidos ao G1 neste Docs):

- **Com o G4:** `PolicyRecommendation` hoje tem um único `municipality` e `evidence` como lista de textos. Precisamos da lista de municípios afetados e de uma referência explícita aos `CitizenReport` de origem.
- **Com o G5:** o status já está definido (`emAnalise`, `aprovada`, `rejeitada`), mas falta um campo com o texto de resposta ao cidadão, aprovado pelo gestor.

## Cronograma

| Semana | G3 |
| :- | :- |
| 1 | Duas instâncias Mastodon federadas com @natal e @parnamirim (feito) e proposta do CitizenReport entregue ao G1 no Docs (feito; extras incluídos no contrato em 17/12) |
| 2 | Bot de ingestão publicando no Orion e simulador de cidadãos com o roteiro da BR-101 (feito em 18/12) |
| 3 | Subscrição NGSI-LD, webhook de devolutiva e respostas nas threads |
| 4 | Ensaio da demo ponta a ponta e as outras três cidades, se der tempo |

O simulador tira a dependência de gente digitando ao vivo na apresentação e serve aos outros grupos para testar desde a semana 2.

## Pendências

### Semana 1: instâncias e contrato
- [x] Duas instâncias Mastodon (Natal e Parnamirim) federando, com contas oficiais e de cidadãos e tokens (14/12)
- [x] Rede do G3 migrada para 172.16.0.0/24, a pedido do G1, e federação testada de novo (16/12)
- [x] Registrar no Docs os extras do CitizenReport (campos Open311, reporterPseudonym, refRoadSegment) e a regra de location para relatos sem local
- [x] Pedir ao G1/G4 a lista de municípios afetados e a referência aos CitizenReport em PolicyRecommendation
- [x] Pedir ao G1/G5 o campo com o texto de resposta aprovado em PolicyRecommendation
- [x] Contexto do seed e federação por tenant corrigidos pelo G1 (16/12)
- [x] Subir o g1-core e testar: consulta com o `@context` da turma, consulta federada por tenant e gravação de um CitizenReport de teste (16/12)

### Semana 2: ingestão
- [x] Conectar a ponte ao Orion-LD do G1 (tenant por município, `@context` `http://g1-context/context.jsonld`)
- [x] Bot ActivityPub → NGSI-LD publicando CitizenReport
- [x] Geolocalização (gazetteer de bairros e vias, refRoadSegment)
- [x] Categorização inicial por hashtag e palavras-chave
- [x] LGPD: pseudônimo com salt, coordenadas reduzidas, texto sem menções, SQLite privado
- [x] Simulador de cidadãos com o roteiro da BR-101

### Semana 3: devolutiva
- [ ] Subscrição NGSI-LD em PolicyRecommendation aprovada, uma por tenant
- [ ] Webhook que responde nas threads e publica em @natal e @parnamirim, só com texto aprovado pelo gestor

### Semana 4: demo
- [ ] docker compose up subindo tudo, inclusive na primeira execução
- [x] README do grupo cobrindo o bot e o simulador
- [ ] Ensaio da demo ponta a ponta
- [ ] São Gonçalo, Macaíba e Extremoz como contas @cidade (se der tempo)
