# 06 · Sharding, Partitioning, Clustering e Replication

O mesmo sistema de ingressos, duas chaves de roteamento. O pico cai de **6.400 para 2.001** operações no segundo simulado. Listar o evento passa de um para quatro shards.

![Distribuição das operações nas duas chaves](diagramas/carga.svg)

[Reproduzir o laboratório em Python, Go e Rust](lab/) · [Ler o artigo](artigo.md)

![Roteamento de escritas e replicação dentro de cada shard](diagramas/replicacao.svg)

O limite de 6.000 operações/s por shard é uma hipótese, não uma medição. O laboratório não cria bancos, não mede concorrência e não implementa failover.
