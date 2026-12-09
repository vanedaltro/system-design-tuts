# Episódio 11 · SSE, replay e snapshot

Backend Python com log de eventos na memória, gateway SSE em Go e
cliente de teste em Rust. São **dois shows fictícios e independentes**.
Todos os serviços usam apenas `127.0.0.1`. Não há credenciais reais,
ingressos reais nem tráfego para hosts externos.

```bash
python3 run.py --test
```

Requer Python 3, Go 1.20+ e Rust/Cargo. O runner compila numa pasta
temporária, inicia os serviços em portas efêmeras, roda três testes Python,
dois testes Rust, `go vet` e o roteiro HTTP. A primeira compilação Rust
pode baixar as dependências travadas em `Cargo.lock`. `GO` e `CARGO`
podem indicar os executáveis. Validado em Linux com Go 1.24.13 e Rust 1.88.

Para inspecionar manualmente, use três terminais nesta pasta:

```bash
python3 python/server.py
go run go/main.go -port 8220 -upstream-port 8221
cargo run --locked --manifest-path rust/Cargo.toml -- 8220 8221
```

Reinicie o backend antes de repetir o cliente manualmente: o roteiro
começa do estado de fixture, não regride o log.

## Contrato

- `GET /v1/shows/{a|b}/snapshot` lê disponibilidade e cursor sob o
  mesmo lock e devolve o par. Exemplo: `{"cursor":105,"available":7}`.
- `GET /v1/shows/{a|b}/events?limit=2` abre `text/event-stream`,
  com `Last-Event-ID` indicando o **último ID aplicado** pelo cliente.
  A sequência é por show. O servidor envia apenas IDs maiores; sem
  header, começa depois do cursor atual. A janela guarda quatro eventos.
- Um cursor anterior à janela recebe `410 cursor_expired`; o cliente
  explícito Rust solicita snapshot e reconecta após o cursor recebido.
  Um cursor maior que o atual recebe `409 cursor_ahead`. São convenções
  desta API, não comportamento automático do navegador. Um
  `EventSource` não busca esse snapshot sozinho.
- `POST /lab/shows/{a|b}/advance?to=105` mexe apenas na fixture Python
  em loopback; o gateway aceita somente leitura e não encaminha esse
  endpoint. Não o exponha à rede.

## Saída verificada

| Fase | Observação |
| --- | --- |
| Show A: 100/10 inicial | Conexão SSE aberta antes da publicação; 101 e 102 chegaram ao vivo, total 8. |
| Show A: reconexão por 102 | 103 e 104 reapareceram do log; nova conexão com checkpoint 103 reentregou 104, que não foi aplicado de novo, e retomou 105. |
| Show A: continuação | 106 chegou ao vivo; o cliente aplicou exatamente 101 a 106, nessa ordem, e terminou em 106/8. |
| Show B: janela expirou | 100 recebeu 410; snapshot 105/7; 106 publicado entre snapshot e reconexão foi recuperado no replay. Estado final 106/8, igual à fonte. |

Os deltas são `−1, −1, +1, −1, −1, +1` nos IDs 101 a 106.
O cliente ignora IDs já aplicados e rejeita um salto antes de mudar
seu estado; um teste também verifica que um frame interrompido não
gera atualização. Atualizar saldo e checkpoint juntos de forma
durável seria outra exigência se o cliente usasse armazenamento.

O servidor encerra os fluxos depois do número pedido ou após três
segundos sem evento. O exemplo não mede latência, throughput ou
estabilidade em produção. Não inclui log durável, TLS, conexão
indefinida, backpressure, múltiplas instâncias ou entrega exatamente
uma vez. Um log real precisa de política de retenção e de uma forma
consistente de obter estado e posição do snapshot.

Referências: [SSE e Last-Event-ID no HTML Standard](https://html.spec.whatwg.org/multipage/server-sent-events.html#the-last-event-id-header) e [flush de SSE no proxy Go](https://go.dev/src/net/http/httputil/reverseproxy.go).
