# Políticas de uso dos dados (ODRL)

Regras de compartilhamento entre municípios, escritas em [ODRL 2.2](https://www.w3.org/TR/odrl-model/). O PEP do G1 (`g1-core/pep/`) lê estes arquivos.

| Arquivo | Regra |
|---|---|
| [`compartilhamento-metropolitano.odrl.jsonld`](compartilhamento-metropolitano.odrl.jsonld) | Parnamirim permite que Natal leia a posição dos ônibus (`Vehicle`) e proíbe que leia os relatos dos cidadãos (`CitizenReport`) |

## Convenções

- **Alvo (`target`):** `urn:fala-grande-natal:dados:<tenant>:<Tipo>`, ou seja, as entidades de um tipo num tenant do Orion. Ex.: `urn:fala-grande-natal:dados:parnamirim:CitizenReport`.
- **Quem concede e quem recebe (`assigner`, `assignee`):** o id da `Municipality` no Orion (`urn:ngsi-ld:Municipality:Natal`).
- **Ação:** só `read` por enquanto (consultas `GET`). Escrita continua sendo de quem publica o tipo, como em [`publica-consome.md`](../publica-consome.md).
- **Sem regra:** o acesso segue aberto, como hoje. O dono dos dados (o próprio município do tenant) sempre pode ler.

## Situação

O PEP está em **modo observação**: deixa tudo passar e só registra o que estas regras bloqueariam. Ver [`g1-core/README.md`](../../g1-core/README.md#pep-em-modo-observação).
