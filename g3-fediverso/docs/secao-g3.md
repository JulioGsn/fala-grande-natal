# G3

O G3 é o único grupo que lida com usuários reais e também fecha o ciclo da demo: recebe os relatos no passo 2 e publica a devolutiva no passo 5.

## Arquitetura do G3

1. **Instâncias Mastodon (v4.7.9), uma por município.** Natal e Parnamirim já estão no ar e federando. São Gonçalo, Macaíba e Extremoz podem entrar depois como contas @cidade numa dessas instâncias, para poupar memória (cada instância usa cerca de 1 GB).
2. **Bot de ingestão (fediverso → NGSI-LD).** Escuta posts e menções, normaliza e faz upsert de CitizenReport no Orion-LD do município.
3. **Bot de devolutiva (NGSI-LD → fediverso).** Recebe a notificação de uma subscrição NGSI-LD sobre PolicyRecommendation. Quando o status vira aprovado, responde nas threads originais e publica nas contas @cidade envolvidas. Quem chama o bot é o Orion, não o G5, o que respeita a regra de ouro.

## Federação e HTTPS

A federação exige TLS. Está resolvido no próprio docker compose: um Caddy com autoridade certificadora local e aliases de rede do Docker. Um domínio real com Let's Encrypt (DNS challenge) fica como opção para a apresentação. O host de cada instância não pode mudar, porque a identidade ActivityPub das contas fica presa a ele.

## Ingestão: cuidados

- **Escutar cada instância localmente** (stream de hashtag com local=True, um token por instância), para não receber o mesmo post duas vezes por causa da federação.
- **Fallback por polling** com since_id em /api/v1/timelines/tag/:tag, para quando o websocket cair.
- **Idempotência:** ID urn:ngsi-ld:CitizenReport:<sha256(uri do status)> e upsert em lote.
- **Geolocalização:** o município sai da instância ou da hashtag; o local, de um gazetteer de bairros e vias, casando nomes como "BR-101" com RoadSegment do G1 (refRoadSegment).
- **Categorização inicial** por hashtag e palavras-chave (#transito/#trânsito, #onibus, #saude, #seguranca), com e sem acento. Classificação com LLM é tarefa do G4.
- **LGPD:** autor só como hash com salt; coordenadas com 3 casas decimais (cerca de 100 m); sem handle nem menções a pessoas no texto; o vínculo entre relato e post original fica num SQLite privado do bot, fora do Orion.

## Contrato para fechar na semana 1

CitizenReport baseado no modelo Open311 (service_requests, do Smart Data Models). Esboço para levar ao G1, dono do @context:

```json
{
  "id": "urn:ngsi-ld:CitizenReport:<sha256>",
  "type": "CitizenReport",
  "service_request_id": {"type": "Property", "value": "<sha256>"},
  "service_code": {"type": "Property", "value": "traffic"},
  "service_name": {"type": "Property", "value": "Trânsito"},
  "description": {"type": "Property", "value": "Ônibus parado há 40 min na BR-101 sentido Natal"},
  "requested_datetime": {"type": "Property", "value": {"@type": "DateTime", "@value": "2026-12-20T07:42:00Z"}},
  "status": {"type": "Property", "value": "open"},
  "jurisdiction_id": {"type": "Property", "value": "parnamirim"},
  "address_string": {"type": "Property", "value": "BR-101 sentido Natal, Parnamirim"},
  "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.215, -5.861]}},
  "channel": {"type": "Property", "value": "fediverse"},
  "reporterPseudonym": {"type": "Property", "value": "<hash>"},
  "refMunicipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:parnamirim"},
  "refRoadSegment": {"type": "Relationship", "object": "urn:ngsi-ld:RoadSegment:br101-km95"}
}
```

- channel, reporterPseudonym, refMunicipality e refRoadSegment são extensões da turma. O tipo se chama CitizenReport (o modelo original usa service_requests), então o JSON Schema precisa ser o da turma.
- Na devolutiva, o relato passa a status closed, com status_notes e updated_datetime.
- Por LGPD, não usamos email, first_name, last_name, phone, account_id, device_id nem media_url.

Dois acordos decidem se a devolutiva funciona:

- **Com o G4:** PolicyRecommendation precisa de refCitizenReports (lista) e da lista de municípios afetados.
- **Com o G5:** o enum de status (ex.: pending, approved, rejected) e um campo com o texto de resposta ao cidadão, já aprovado pelo gestor.

## Cronograma

| Semana | G3 |
| :- | :- |
| 1 | Duas instâncias Mastodon federadas com @natal e @parnamirim (feito) e schema do CitizenReport entregue ao G1 (pendente) |
| 2 | Bot de ingestão publicando no Orion e simulador de cidadãos com o roteiro da BR-101 |
| 3 | Subscrição NGSI-LD, webhook de devolutiva e respostas nas threads |
| 4 | Ensaio da demo ponta a ponta e as outras três cidades, se der tempo |

O simulador tira a dependência de gente digitando ao vivo na apresentação e serve aos outros grupos para testar desde a semana 2.

## Pendências

### Semana 1: contrato
- [ ] Levar o esboço do CitizenReport ao G1 (JSON Schema e @context)
- [ ] Avisar o G4 e o G5 dos campos Open311 (service_code, requested_datetime)
- [ ] Acertar com o G4 refCitizenReports e a lista de municípios afetados em PolicyRecommendation
- [ ] Acertar com o G5 o enum de status e o campo com o texto de resposta aprovado

### Semana 2: ingestão
- [ ] Orion-LD e MongoDB locais para teste, até o do G1 existir
- [ ] Bot ActivityPub → NGSI-LD publicando CitizenReport
- [ ] Geolocalização (gazetteer de bairros e vias, refRoadSegment)
- [ ] Categorização inicial por hashtag e palavras-chave
- [ ] LGPD: pseudônimo com salt, coordenadas reduzidas, texto sem menções, SQLite privado
- [ ] Simulador de cidadãos com o roteiro da BR-101

### Semana 3: devolutiva
- [ ] Subscrição NGSI-LD em PolicyRecommendation aprovada
- [ ] Webhook que responde nas threads e publica em @natal e @parnamirim, só com texto aprovado pelo gestor

### Semana 4: demo
- [ ] docker compose up subindo tudo, inclusive na primeira execução
- [ ] README do grupo cobrindo o bot e o simulador
- [ ] Ensaio da demo ponta a ponta
- [ ] São Gonçalo, Macaíba e Extremoz como contas @cidade (se der tempo)
