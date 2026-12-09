# Episódio 3 · Bancos de dados em 5 minutos

[Artigo](artigo.md) · [Laboratório](lab/README.md)

Use os mesmos assentos do episódio 2 para estudar concorrência, índices e consistência. O laboratório SQL usa dados sintéticos. A réplica em Go é uma simulação, não uma instalação real de replicação.

![Duas solicitações disputam o mesmo assento e só uma altera a linha.](figuras/01-duas-reservas.svg)

![O primary confirma antes que a réplica assíncrona aplique a alteração.](figuras/02-primary-replica.svg)
