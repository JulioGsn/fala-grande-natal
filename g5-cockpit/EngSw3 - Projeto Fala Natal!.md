

# Pendências do G5 com o G3

Responsável no G3: Anderson e Welkson · 16/12/2026

A regra do projeto é que nada chega ao cidadão sem aprovação do gestor. O bot do G3 só publica no fediverso o que o G5 aprovar.

## 1\. Texto de resposta ao cidadão

Precisamos de um campo separado do `summary`, que é texto interno. Proposta: `citizenResponse`, Property de texto, obrigatório quando `status = aprovada`. Se o campo vier vazio, o G3 não publica nada. Limite sugerido: 400 caracteres, que cabem num post do Mastodon (500) junto com a menção ao município.

```json
"status": {"type": "Property", "value": "aprovada"},
"citizenResponse": {
  "type": "Property",
  "value": "Houve um acidente na BR-101 entre Parnamirim e Natal. A prefeitura reforçou a sinalização e o ônibus da linha 12 será desviado até as 10h."
}
```

## 2\. Valores do `status`

Confirmem que os valores são exatamente `emAnalise`, `aprovada` e `rejeitada`, sem acento e com essa grafia. O G3 só age em `aprovada`.

## 3\. Como a aprovação é gravada

Esperamos um PATCH na mesma entidade `PolicyRecommendation` (mudando `status` e preenchendo `citizenResponse`), e não uma entidade nova. Também precisamos saber em qual tenant vocês fazem esse PATCH, porque a nossa subscrição é por tenant.

**São só sugestões, com base no que aprendemos integrando com o G1 e o G2. Usem o que fizer sentido.**

## Stack sugerida

| Camada | Sugestão | Motivo |
| :---- | :---- | :---- |
| Backend | FastAPI (Python) | Mesma linguagem do G2 e do G3; o `orion_client.py` do G2 serve de base |
| Frontend | React \+ Vite | Muitas opções prontas de mapa e gráfico |
| Mapa | Leaflet \+ OpenStreetMap | Não precisa de chave de API |
| Gráficos | Recharts ou ECharts | Bastam para os indicadores |
| Login | Keycloak do G1 | Já tem o realm `fala-grande-natal`, o client `plataforma` e o usuário `demo`/`demo` |

Alternativa mais rápida: Streamlit, tudo em Python, com visual mais limitado.

**Vale ter um backend:** o Orion não devolve cabeçalhos de CORS, então o navegador bloqueia chamadas diretas a ele.

## Ordem sugerida

1. **Fila de aprovação:** recomendações em `emAnalise`, com resumo, evidências e os botões aprovar e rejeitar. É o que dispara a resposta ao cidadão.  
2. **Mapa:** relatos, alertas e ônibus, com filtro por município e tema.  
3. **Indicadores:** relatos por tema e município, velocidade na BR-101 e alertas ativos.  
4. **Histórico:** séries do QuantumLeap, se der tempo.

## Como começar sem esperar o G4

- **Mapa e indicadores:** G2 e G3 já publicam ônibus, fluxo, alertas e relatos. O simulador do G3 gera a crise da BR-101 com um comando (veja o README do `g3-fediverso`).  
- **Fila:** gravem no Orion uma `PolicyRecommendation` de teste, seguindo o schema do contrato. Quando o G4 publicar as dele, a tela continua igual.

## Cuidados na consulta ao Orion

- Enviem sempre os headers `NGSILD-Tenant` e `Link`. Sem eles a consulta não dá erro, só volta sem os dados.  
- Para ver a região toda, consultem os 5 tenants e juntem o resultado. Natal fica em `localhost:1026` e os demais em `localhost:1027`.  
- Relato sem `address_string` e sem `refRoadSegment` está no centro do município. No mapa, marquem como "local aproximado".  
- O Orion não exige token, então quem pode aprovar deve ser verificado no backend de vocês.  
- O Keycloak só tem o papel `user`. Se quiserem um papel `gestor`, peçam ao G1.

## O que o G3 precisa para responder ao cidadão

1. **Um campo na tela para o gestor escrever ou editar a resposta.** Nossa proposta é gravá-la em `citizenResponse`, com até 400 caracteres. O nome ainda precisa ser combinado com vocês e incluído no contrato pelo G1.  
2. **Aprovação por PATCH na mesma entidade**, no tenant em que ela foi criada, sem criar outra.  
3. **Status e resposta no mesmo PATCH.** Se o status for antes, somos avisados sem o texto e não publicamos nada.

Exemplo:

```
PATCH /ngsi-ld/v1/entities/{id}/attrs
NGSILD-Tenant: parnamirim
Content-Type: application/ld+json
```

```json
{
  "status": {"type": "Property", "value": "aprovada"},
  "citizenResponse": {"type": "Property", "value": "Acidente na BR-101 em atendimento. Use o desvio por Nova Parnamirim."},
  "@context": "http://g1-context/context.jsonld"
}
```

Um extra que conta pontos: registrar quem aprovou e quando. Isso mostra o "humano no circuito" que os professores pedem.  
