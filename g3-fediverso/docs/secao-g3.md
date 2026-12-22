# G3

O G3 é o único grupo que lida com usuários reais e também fecha o ciclo da demo: recebe os relatos no passo 2 e publica a devolutiva no passo 5.

## Arquitetura do G3

1. **Instâncias Mastodon (v4.7.9), uma por município.** Natal e Parnamirim já estão no ar e federando. São Gonçalo, Macaíba e Extremoz podem entrar depois como contas @cidade numa dessas instâncias, para poupar memória (cada instância usa cerca de 1 GB).
2. **Ponte (fediverso → NGSI-LD).** Lê posts e menções, normaliza e faz upsert de CitizenReport no Orion-LD do município.
3. **Devolutiva (NGSI-LD → fediverso).** Consulta no Orion, a cada 15 s, as PolicyRecommendation aprovadas nos 5 tenants. Publica o `citizenResponse` nas contas @cidade dos municípios afetados, responde nas threads dos relatos citados (`sourceReports`) e muda cada relato para `closed`. Sem `citizenResponse`, nada sai. Se o Orion falhar ao fechar o relato, a resposta não é repetida: só o fechamento é tentado de novo. Uma recomendação malformada no Orion compartilhado é ignorada, sem parar as outras. Toda a comunicação é com o Orion, nunca com o G5, o que respeita a regra de ouro.

**Por que consulta periódica, e não subscrição:** nas sessões de integração o Orion roda no Codespace do G1 e não alcança um webhook na nossa máquina. A consulta funciona igual no ambiente local e na nuvem, sem URL pública, ao custo de até 15 s de atraso.

## Federação e HTTPS

A federação exige TLS. Está resolvido no próprio docker compose: um Caddy com autoridade certificadora local e aliases de rede do Docker. Um domínio real com Let's Encrypt (DNS challenge) fica como opção para a apresentação. O host de cada instância não pode mudar, porque a identidade ActivityPub das contas fica presa a ele.

## Ingestão: cuidados

- **Ler cada instância localmente** (hashtags com local=true, um token por instância), para não receber o mesmo post duas vezes por causa da federação.
- **Polling** a cada 5 s com min_id. O cursor só avança depois de gravar no Orion, então uma queda não perde posts.
- **Idempotência:** ID urn:ngsi-ld:CitizenReport:\<HMAC da URI do post com salt privado\>. Um hash simples permitiria ligar o relato ao post, que é público.
- **Geolocalização:** o município sai da instância ou da hashtag; o local, de um gazetteer de bairros e vias, casando nomes como "BR-101" com o RoadSegment do G1 (refRoadSegment).
- **Categorização inicial** por hashtag e palavras-chave (#transito/#trânsito, #onibus, #saude, #seguranca), com e sem acento, gerando o `theme` do contrato (#onibus vira `transporte`). Classificação com LLM é tarefa do G4.
- **LGPD:** autor só como hash com salt; coordenadas com 3 casas decimais (cerca de 100 m); sem handle nem menções a pessoas no texto; o vínculo entre relato e post original fica num SQLite privado, fora do Orion.
- **Limitação de privacidade conhecida:** O texto do relato segue quase literal para o Orion. Como o post é público, buscar esse texto no Mastodon pode levar ao autor: o hash protege o identificador, não o conteúdo. Nomes escritos por extenso também não são removidos. Numa implantação real, seria preciso consentimento e reescrita ou resumo do texto.

## Contrato do CitizenReport

O G1 publicou o schema em `contrato/schemas/CitizenReport.schema.json`. Os campos obrigatórios são `theme`, `municipality`, `location`, `channel` e `description`. O schema se descreve como "base Open311", mas não usa nomes do Open311; como aceita campos extras, o G3 acrescenta alguns do Open311 como opcionais (aceitos pelo G1 em 17/12).

```json
{
  "id": "urn:ngsi-ld:CitizenReport:<hmac>",
  "type": "CitizenReport",
  "theme": {"type": "Property", "value": "transito"},
  "description": {"type": "Property", "value": "Ônibus parado há 40 min na BR-101 sentido Natal"},
  "channel": {"type": "Property", "value": "fediverse"},
  "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
  "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.263, -5.916]}},
  "service_request_id": {"type": "Property", "value": "<hmac>"},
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

Acordos com os outros grupos para a devolutiva:

- **Com o G4 (resolvido em 21/12):** a recomendação traz os relatos usados em `sourceReports` e os municípios em `affectedMunicipalities`.
- **Com o G5 (resolvido em 18/12):** o cockpit grava `status` e `citizenResponse` (até 400 caracteres) na mesma requisição.

## Cronograma

| Semana | G3 |
| :- | :- |
| 1 | Duas instâncias Mastodon federadas com @natal e @parnamirim (feito) e proposta do CitizenReport entregue ao G1 no Docs (feito; extras incluídos no contrato em 17/12) |
| 2 | Bot de ingestão publicando no Orion e simulador de cidadãos com o roteiro da BR-101 (feito em 18/12) |
| 3 | Devolutiva nas contas oficiais e nas threads (feita em 18/12 e validada em 19/12 com o cockpit do G5 no ambiente local) |
| 4 | Demo completa no ambiente local com a recomendação do G4 (feita em 21/12); falta o ensaio na nuvem com os cinco grupos |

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
- [x] Consulta das PolicyRecommendation aprovadas nos 5 tenants (no lugar da subscrição)
- [x] Posts nas contas oficiais e respostas nas threads, só com texto aprovado pelo gestor
- [x] Posts em todos os municípios de `affectedMunicipalities` (19/12)
- [x] Aprovação real pelo cockpit do G5, com `citizenResponse` (18/12)
- [x] Publicar uma devolutiva aprovada pelo cockpit do G5, no ambiente local e com login (19/12)
- [x] Devolutiva sem resposta repetida quando o relato não fecha, e tolerante a recomendação malformada (21/12)

### Semana 4: demo
- [x] Testar a primeira execução num clone limpo, com os cinco módulos (19/12)
- [x] README do grupo cobrindo o bot e o simulador
- [x] Demo completa no ambiente local, com recomendação gerada pelo G4 (21/12)
- [ ] Ensaio na nuvem com os cinco grupos e aprovação pela tela
- [ ] Instalação em outra máquina
- [ ] São Gonçalo, Macaíba e Extremoz como contas @cidade (se der tempo)
