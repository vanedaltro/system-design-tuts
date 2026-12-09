# Laboratório · A reserva foi feita; falta emitir

| Pasta | O que rodar | O que observar |
| --- | --- | --- |
| [outbox](outbox/README.md) | Python 3 + SQLite da biblioteca padrão | Commit grava reserva e outbox juntos; duas entregas persistidas e um ingresso |
| [stream](stream/README.md) | Go: `go run main.go` e `go test -v main.go main_test.go` na pasta | Replay só da auditoria, sem alterar offset das notificações |
| [queue](queue/README.md) | Rust: `rustc --edition=2021 main.rs -o /tmp/fila-ep4` e `/tmp/fila-ep4` na pasta | ACK perdido, falha transitória, falha persistente e DLQ |

O exercício Python usa bancos SQLite reais para mostrar falhas locais controladas. O log em Go e a fila em Rust são modelos em memória: não são clientes de Kafka, Kinesis ou RabbitMQ, nem testes de performance ou durabilidade desses serviços. Nenhum laboratório envia ingressos ou e-mails reais.

Para trocar o modelo por um serviço real, comece pelo contrato de eventos, acompanhe confirmação/redelivery nas ferramentas oficiais e rode casos de falha num ambiente de testes isolado. O episódio compara comportamentos; não escolhe uma infraestrutura por você.
