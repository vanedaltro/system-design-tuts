# API local de reservas

Sem dependências externas. No diretório atual:

    python3 server.py --db ./reservations.sqlite --port 8101
    python3 -m unittest -v

A API escuta apenas em 127.0.0.1, não autentica e usa uma conta fixa de
demonstração. Não exponha este servidor à rede nem envie dados reais. Nenhum
cabeçalho da requisição pode mudar a conta. No produto, obtenha a conta de uma
sessão autenticada e mantenha a chave de idempotência no escopo dessa conta e
operação. Não use o módulo http.server como servidor de produção.

POST /v1/reservations recebe Content-Type: application/json, Idempotency-Key
(1–128 caracteres ASCII alfanuméricos, hífen ou sublinhado) e um objeto como
{"seat":"A-12"}. O primeiro id é devolvido como string decimal
"9007199254740993" para preservar precisão em clientes JavaScript.

- Sucesso: 201 com id, seat e Location. GET em Location devolve o mesmo
  objeto com 200 ou 404 quando o recurso não existe.
- Mesma chave e mesmo assento: repete status, corpo em bytes e Location
  armazenados, inclusive após reiniciar. Espaços no JSON não mudam a
  intenção, representada aqui pelo único campo seat.
- Mesma chave e outro assento: 409 idempotency_conflict.
- Outra chave e mesmo assento: 409 seat_taken; o erro também fica associado à
  nova chave. Erros de validação não consomem a chave.

BEGIN IMMEDIATE serializa as decisões concorrentes. A gravação da reserva
e a persistência da resposta pertencem à mesma transação SQLite, e a
resposta HTTP só é enviada depois do commit. A restrição UNIQUE reforça a
integridade. A demo não implementa expiração, autenticação, distribuição por
várias instâncias, política de retry nem integração com a outbox do episódio 4.
