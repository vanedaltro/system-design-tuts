# Episódio 5 · APIs e gateways em 5 minutos

[Artigo](artigo.md) · [Laboratório](lab/README.md)

A mesma chave de idempotência permite repetir a solicitação após timeout sem criar outra reserva. O exercício usa um gateway Go, um serviço Python/SQLite e um teste de IDs em JavaScript.

![Gateway, backend e fronteira do commit](figuras/01-gateway.svg)

![O backend confirmou, mas a resposta sumiu](figuras/02-retry.svg)
