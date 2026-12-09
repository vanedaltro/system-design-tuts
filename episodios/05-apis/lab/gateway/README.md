# Gateway local de reservas em Go

Laboratório de proxy reverso com a biblioteca padrão. Sem autenticação e sem
infraestrutura externa. Use apenas dados de teste; não exponha o gateway nem
o backend à rede.

Com o backend Python iniciado em `127.0.0.1:8101`, rode desta pasta (Go 1.20+):

```bash
go run main.go
go test -v main.go main_test.go
go vet main.go main_test.go
```

O gateway escuta somente em `127.0.0.1:8100`. O upstream padrão é
`http://127.0.0.1:8101`. Se precisar de outra porta local, use `-upstream` ao
iniciar; o destino aceita somente HTTP com endereço IP literal de loopback e
porta. Nenhum campo da requisição escolhe o destino.

Encaminha `POST /v1/reservations` e `GET /v1/reservations/{id}`, com um
segmento de letras ASCII, números, hífen ou sublinhado. Preserva
`Idempotency-Key` para o backend e devolve seu `Location`. Gera um
`X-Request-ID` por chamada, enviado ao backend e ao cliente. O contador vale
só neste processo e não é um identificador de autenticação.

Para ativar o limitador global do laboratório, com dois tokens iniciais e
dois tokens repostos por segundo:

```bash
go run main.go -rate 2 -burst 2 -timeout 2s
```

O limite fica desligado por padrão (`-rate 0`). Quando não há token,
responde `429` com `Retry-After` em segundos. O prazo do upstream começa
depois de receber a requisição e retorna `504` se a resposta não se completar
no tempo. A demo recusa corpo em GET, limita cada corpo POST a 16 KiB e armazena a resposta em
memória até 64 KiB para poder devolver o erro antes de enviar os headers ao
cliente. Não serve para streaming nem arquivos grandes. Uma resposta `504`
não prova que o backend deixou de gravar a reserva: uma tentativa
equivalente deve repetir a mesma chave de idempotência.
