# Episódio 7 · Atualização gradual em Kubernetes

O laboratório reutiliza a API de assentos do episódio 2 (FastAPI, Huma e
Axum). As três implementações preservam os corpos JSON e incluem no
`GET /healthz` o cabeçalho `X-Lab-Version`, que identifica a versão
definida na imagem. São três tags por execução: `v1`, `v2` e `v3-bad`.

## Rode no computador local

Requer Bash, Python 3, Docker local (socket Unix), kind e kubectl. O script
usa um cluster kind descartável, API no loopback, kubeconfig temporário e
namespace `sd-ep07-lab`. Não lê ou usa seu cluster padrão. Limpa apenas o
cluster que criou, seu kubeconfig e as tags exclusivas que construiu.
Sem push de imagens. Para escolher uma linguagem:

```bash
bash demo.sh python
# Em outra execução: bash demo.sh go
# Em outra execução: bash demo.sh rust
```

1. Duas réplicas `v1` respondem através do Service `seats`.
2. A atualização `v2` usa `RollingUpdate`, `maxSurge: 1` e
   `maxUnavailable: 0`. A sonda de readiness consulta `/healthz`.
3. Uma revisão substitui imagem e caminho de readiness em um patch.
   A URL inexistente `/readyz-ausente` mantém o novo Pod fora dos
   endpoints prontos. A liveness continua em `/healthz`. Os Pods
   prontos que já estavam na versão `v2` continuam atendendo.
   O script verifica `ProgressDeadlineExceeded`, Pod `Running` com
   `Ready=False` e nova leitura do Service em `v2`.
4. `kubectl rollout undo` restaura o template anterior, incluindo a
   imagem `v2` e o caminho da sonda `/healthz`. O script verifica ambos.

O cliente faz chamadas curtas pelo DNS `http://seats:8080` **dentro do
cluster**, em um Pod separado. Não há `port-forward` preso a um Pod da API.
As amostras periódicas verificam somente as chamadas feitas; não provam
ausência de toda indisponibilidade. `maxUnavailable: 0` é uma política
do atualizador, não proteção contra todos os modos de falha. O prazo
excedido torna a falha observável, mas não efetua rollback automático.

## Só as APIs, sem Kubernetes

Em um Docker local, o Compose sobe uma versão de cada stack. Isso valida
o contrato HTTP, não executa as etapas de rollout.

```bash
docker compose up -d --build
python3 smoke.py
docker compose down
```

Referências: [Deployment e rollback](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/),
[probes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/),
[Service](https://kubernetes.io/docs/concepts/services-networking/service/)
e [kind](https://kind.sigs.k8s.io/docs/user/quick-start/).
