# 08 · Observabilidade e confiabilidade

O gateway viu **504**. O SQLite já tinha confirmado a reserva? O experimento exercita a diferença entre falhar na resposta HTTP e falhar na gravação.

![Do pedido ao 504 e à resposta recuperada](diagramas/timeout.svg)

[Artigo](artigo.md) · [Laboratório em Python, Go e Rust](lab/)

![Métricas, logs e traces](diagramas/sinais.svg)

O cenário roda em loopback com dados sintéticos e SQLite temporário. Não mede capacidade de produção nem comprova garantias distribuídas de entrega.
