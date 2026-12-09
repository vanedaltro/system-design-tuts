# 07 · Do commit ao deploy: Docker, Kubernetes e CI/CD

A mesma API de ingressos em [Python/FastAPI, Go/Huma e Rust/Axum](../02-backends/), agora com um exercício para verificar readiness, rollout e rollback a partir do Service.

![Do commit ao deploy](diagramas/pipeline.svg)

[Artigo](artigo.md) · [Laboratório](lab/) · [Exemplo de pipeline de CI](ci-exemplo.yml)

![Um Pod Running que falha a readiness não recebe tráfego do Service](diagramas/rollout.svg)

O estoque do exemplo é didático. Kubernetes não fornece, por si só, transações de reserva nem tolerância a falhas da máquina em um cluster executado nela.
