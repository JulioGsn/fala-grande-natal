# Quem publica e quem consome

Extensões da turma (`CitizenReport`, `DiscussionSummary`, `PolicyRecommendation`): schemas em `schemas/` e termos em `context.jsonld`.

O `@context` está em `context.jsonld` neste repositório e é servido pelo G1
(`g1-context`). No Orion use `http://g1-context/context.jsonld` no `@context` e no
header `Link`. No host/navegador, para só ler o arquivo: `http://localhost:8008/context.jsonld`.
O core ETSI também está em `ngsi-ld-core-context.jsonld` (mesmo servidor), para não
depender da internet. A URL raw do GitHub continua como espelho dos arquivos.

Os grupos não se chamam entre si. Leitura e escrita vão no Orion-LD.

| Entidade | Publica | Consome | Uso |
|---|---|---|---|
| WeatherObserved · RoadSegment · Municipality | G1 | todos | Municípios, vias e clima |
| GtfsRoute · GtfsStop · Vehicle | G2 | G4 · G5 | Linhas, paradas e ônibus |
| TrafficFlowObserved · Alert | G2 | G4 · G5 | Fluxo e alertas |
| CitizenReport | G3 | G4 · G5 | Relato do cidadão |
| DiscussionSummary · PolicyRecommendation | G4 | G5 · G3 | Síntese e proposta |
| PolicyRecommendation.status | G5 | G3 · G4 | Em análise, aprovada ou rejeitada |
