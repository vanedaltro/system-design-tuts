# Um contrato HTTP, três backends

Python/FastAPI, Go/Huma e Rust/Axum devolvem o mesmo status e o mesmo JSON nos casos suportados. O assento `12` aparece disponível; o `99` não existe. Não há gravação, banco, autenticação ou reserva.

| Endpoint | Esperado |
| --- | --- |
| GET /healthz | 200, `{"status":"ok"}` |
| GET /v1/seats/12 | 200, `{"seat_id":"12","available":true}` |
| GET /v1/seats/99 | 404, `{"error":"seat_not_found"}` |
| GET /openapi.json | Documento OpenAPI 3 com os contratos acima |

O smoke test confere as operações e os códigos no OpenAPI, inclusive se o parâmetro do assento é obrigatório e do tipo string. Os documentos não precisam ser idênticos: metadados, nomes internos dos schemas e o media type do próprio documento podem diferir. O formato JSON dos três endpoints de negócio permanece o mesmo.

## Rode sem containers

Da pasta `lab`, em terminais separados (Python 3.12, Go 1.24.13+ e Rust 1.88+):

```sh
# Terminal 1
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r python/requirements.txt
python -m uvicorn main:app --app-dir python --host 127.0.0.1 --port 8001

# Terminal 2
cd go
PORT=8002 go run .

# Terminal 3
cargo run --locked --manifest-path rust/Cargo.toml

# Terminal 4
python3 smoke.py http://127.0.0.1:8001 http://127.0.0.1:8002 http://127.0.0.1:8080
```

Use os binários de Go/Rust apenas em uma rede de laboratório: por padrão, escutam em todas as interfaces. Pare os três processos antes de escolher Docker Compose.

## Docker Compose

```sh
docker compose up --build -d
python3 smoke.py
docker compose down
```

Os serviços recebem tráfego do host local nas portas 8001, 8002 e 8003. Dentro de cada container, a porta é 8080.

## Kubernetes com kind

Com Docker, kubectl e kind instalados:

```sh
kind create cluster --name sd-ep02
docker compose build
kind load docker-image --name sd-ep02 system-design-seats-python:local system-design-seats-go:local system-design-seats-rust:local
kubectl --context kind-sd-ep02 apply -f k8s/
kubectl --context kind-sd-ep02 rollout status deployment/seats-rust
kubectl --context kind-sd-ep02 port-forward service/seats-rust 8003:8080
```

Em outro terminal: `python3 smoke.py http://127.0.0.1:8003`. Pare o port-forward antes de limpar o lab com `kind delete cluster --name sd-ep02`. Os manifests de Python e Go seguem o mesmo padrão.

As duas probes consultam `/healthz` porque a API não tem dependências. Numa API real, a liveness não deve reiniciar a aplicação só porque uma base externa caiu.

## Validação

Testes HTTP executados contra três processos locais. Compose e Kubernetes foram conferidos estaticamente (imagens, portas, seletores e probes), sem um deploy real neste ambiente. Não são testes de latência nem de escala.
