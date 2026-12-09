# Laboratório · API de reservas atrás de um gateway

Rode tudo somente na própria máquina. Este laboratório não implementa autenticação, TLS, quotas distribuídas ou uma API pública.

1. [Backend Python/SQLite](backend/README.md). Da pasta `lab`, inicie `python3 backend/server.py --db ./reservations.sqlite --port 8101`. Use um banco novo nas rodadas.
2. [Gateway Go](gateway/README.md). Em outro terminal, rode `go run gateway/main.go`. Ele escuta em 127.0.0.1:8100 e encaminha as rotas de reserva para 8101.
3. Em um terceiro terminal, da pasta `lab`, execute `python3 smoke.py`. Cria, repete, consulta e testa duas causas de 409, tudo passando pelo gateway.
4. Com backend e gateway ainda rodando, experimente o [cliente Rust](rust-client/README.md) para um assento diferente. Ele testa o contrato HTTP servido pelos outros dois processos, sem depender de uma API pública.
5. Execute `node ids.js` para comparar dois IDs distintos como números JSON e como strings.

Os testes dos componentes ficam nas respectivas pastas. O script HTTP não é um teste de carga. Para repetir, use um banco limpo ou informe um assento livre: `python3 smoke.py http://127.0.0.1:8100 A-13`.

O [contrato OpenAPI](openapi.yaml) descreve os caminhos principais do exercício. A checagem do YAML foi estrutural; ele não é publicado pelo gateway.
