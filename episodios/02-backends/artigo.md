# Backends em 5 minutos: a mesma API em Python, Go e Rust

O app pede ao servidor: “O assento 12 está livre?”. Se eu trocar Python por Go ou Rust, a tela deveria continuar funcionando sem perceber. Para isso, meu primeiro passo não é instalar um framework. É combinar o que entra e o que sai da API.

No episódio 1, vimos que dobrar a quantidade de servidores não resolve um banco lento. Neste, vamos construir algo que dá para testar antes de escalar: três versões do mesmo backend, com um único teste para todas.

## 1. O contrato vem antes do framework

O laboratório simula a consulta de assentos para um evento. Os dados ficam no código para que o experimento rode sem banco. Nenhum endpoint faz reserva.

| Requisição | HTTP | Resposta JSON |
| --- | --- | --- |
| GET /healthz | 200 | {"status":"ok"} |
| GET /v1/seats/12 | 200 | {"seat_id":"12","available":true} |
| GET /v1/seats/99 | 404 | {"error":"seat_not_found"} |

O status HTTP e o corpo contam histórias diferentes: o 404 diz que o recurso não existe; o código de erro permite que o cliente escolha o que mostrar sem depender de uma frase. O ID é texto porque identifica um recurso; não precisamos fazer contas com ele. O teste compara os campos do JSON, não a ordem das chaves.

**OpenSpec e OpenAPI não são a mesma coisa.** Uma especificação de mudança pode registrar a intenção: “o assento inexistente responde 404 e a consulta não reserva”. OpenAPI descreve as rotas, parâmetros e schemas do contrato HTTP em um formato que ferramentas conseguem ler. O teste comprova o comportamento observado. Um documento sozinho não faz o servidor cumprir a promessa.

## 2. Python com FastAPI: do tipo ao contrato

O decorator registra a rota, o Pydantic descreve a resposta e o FastAPI gera o OpenAPI. Para conhecer o contrato, abra /openapi.json. Para experimentá-lo pela interface interativa, abra /docs.

```python
@app.get("/v1/seats/{seat_id}", response_model=Seat,
         responses={404: {"model": SeatError}})
def seat(seat_id: str):
    if seat_id == "12":
        return Seat(seat_id="12", available=True)
    body = SeatError(error="seat_not_found")
    return JSONResponse(body.model_dump(), status_code=404)
```

Usei JSONResponse no erro para não depender do formato padrão do framework. Se a equipe já trabalha em Python ou serve modelos de ML, eu começaria por aqui. Uma rota assíncrona ajuda a esperar I/O sem prender o loop; ela não transforma cálculo pesado em trabalho paralelo.

## 3. Go com Huma: structs tipadas sobre net/http

Huma recebe structs para entrada e saída. A tag de path liga o parâmetro da URL a um campo do Go. O registro da operação declara a rota e ajuda a gerar o OpenAPI. Essa documentação não obriga você a acoplar a regra de negócio ao handler.

Neste trecho do laboratório, a tag `path` lê o ID e a tag `json` define os campos que o cliente recebe:

```go
type seatInput struct {
    ID string `path:"id"`
}

type seatBody struct {
    SeatID    string `json:"seat_id"`
    Available bool   `json:"available"`
}
```

No laboratório, o Huma usa um adapter para net/http. Ajustei a resposta 404 para preservar o formato combinado, em vez de exigir que o frontend saiba que a stack mudou. Também desativei o acréscimo automático de metadados no corpo do JSON para manter o payload igual nas três linguagens.

Go faz sentido se a equipe quer distribuir um binário e já usa o ecossistema de serviços de rede da linguagem. Goroutines facilitam concorrência, mas um serviço continua precisando de timeouts, limites e controle sobre o número de conexões que abre.

## 4. Rust com Axum: extração, tipos e respostas explícitas

O router associa o caminho ao handler. Path extrai o ID; o handler escolhe o status; Json, com Serde, serializa a resposta. Tokio executa o servidor assíncrono. No laboratório, o utoipa gera o OpenAPI a partir das anotações e dos tipos. As anotações descrevem o contrato, mas não acrescentam por si só validação de negócio em runtime.

No Axum, o encadeamento registra as três rotas:

```rust
let app = Router::new()
    .route("/healthz", get(health))
    .route("/v1/seats/{id}", get(seat))
    .route("/openapi.json", get(openapi));
```

Eu consideraria Rust quando o controle de recursos e as garantias do compilador compensam uma curva de aprendizado maior. Não dá para concluir que Rust, Go ou Python venceu em velocidade só olhando esse GET. Ele quase não faz trabalho.

## 5. Teste local, empacote e só então escale

O projeto tem Dockerfiles, Docker Compose e manifests de Kubernetes. Cada container escuta na porta 8080. O Compose mapeia as versões para 8001, 8002 e 8003 no host. Assim, o mesmo teste percorre as três como se fossem backends remotos.

```sh
cd episodios/02-backends/lab
docker compose up --build -d
python3 smoke.py
docker compose down
```

No Kubernetes, o Deployment mantém os Pods e o Service fornece um endereço estável. **Readiness** pergunta se o Pod pode receber tráfego; **liveness** pergunta se precisa reiniciar. O laboratório aponta as duas para /healthz porque não existe dependência externa. Num sistema real, reiniciar todos os Pods porque o banco caiu pode agravar a falha. Uma checagem de prontidão responde a uma pergunta diferente da checagem de vida.

Se precisar comparar stacks, fixe a carga e o ambiente: payload, concorrência, duração, hardware e dependências iguais. Meça throughput, erros, p95/p99 e memória. Não existe uma quantidade universal de usuários que obrigue a trocar de framework ou ir para Kubernetes. Rigidez no contrato e teste de carga com um SLO dão respostas melhores que esse tipo de tabela.

## 6. Exercício de entrevista: dois clientes viram o mesmo assento livre

As duas leituras podem devolver “livre”. O que não pode acontecer é os dois confirmarem a reserva. Em produção, eu criaria uma operação de escrita separada, com uma atualização condicional ou restrição de unicidade no banco. Uma segunda tentativa concorrente receberia um conflito de negócio, e retries da mesma solicitação usariam uma chave de idempotência. O laboratório ensina leitura e contrato; ainda não implementa essa escrita.

**Conclusão:** rodei os três servidores localmente. Os nove casos HTTP e as três verificações do documento OpenAPI passaram. Validei estaticamente imagens, seletores, portas e probes, mas não executei Docker nem Kubernetes neste ambiente. O teste não mede velocidade e não simula uma reserva real. Se eu só pudesse levar uma regra deste capítulo: antes de escolher a linguagem, escreva o contrato e rode o mesmo teste em quem diz que o implementa.

[Código e instruções do episódio](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/02-backends)

**Referências:** [FastAPI](https://fastapi.tiangolo.com/tutorial/) · [Huma](https://huma.rocks/) · [Axum](https://docs.rs/axum/latest/axum/) · [utoipa](https://docs.rs/utoipa/latest/utoipa/) · [Probes do Kubernetes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/)
