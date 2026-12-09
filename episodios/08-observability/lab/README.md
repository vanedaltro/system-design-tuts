# Episódio 8 · O 504 depois do commit

Experimento de confiabilidade para uma reserva fictícia. Reutiliza a
transação SQLite e o proxy Go do episódio 5, mais um cliente Rust para três
tentativas locais. Não é teste de carga, failover ou garantia de execução
exatamente uma vez.

## Rode e confira

Requer Python 3.10+, Go 1.20+ e Rust/Cargo (testado com Rust 1.88). Não
usa Docker nem Kubernetes.

```bash
python3 run.py
python3 run.py --test
```

O runner compila numa pasta temporária e inicia sua própria API e seu
próprio gateway em portas efêmeras do IP 127.0.0.1. O banco SQLite também
é temporário. O backend não tem endpoint de injeção de falha: só o runner
controla a barreira em memória. Não use dados ou serviços reais. Se
necessário aponte `GO` e `CARGO` para os executáveis locais.

## O que aconteceu

1. O Rust solicita `A-12`. A transação insere a reserva e a resposta 201
   idempotente (bytes, status e `Location`), faz commit e fecha a conexão.
2. Uma barreira retém a primeira resposta antes de qualquer byte de HTTP.
   Uma conexão SQLite independente vê a linha já gravada. O prazo do
   gateway expira e o cliente recebe `504 upstream_timeout`.
3. Com a primeira resposta ainda retida, a segunda tentativa conserva
   chave e intenção. O runner compara byte a byte a resposta `201`
   com o registro SQLite e confere o mesmo `Location`.
4. Outra chave para o mesmo assento recebe `409 seat_taken` e o banco
   continua com uma reserva. As três chamadas têm `X-Request-ID` distintos
   e confirmados nos registros do backend. Não são chaves idempotentes.

O runner abre a barreira na limpeza. Não existe um `sleep` para
presumir que ocorreu commit; o bloqueio fica entre o retorno da transação
e o envio HTTP. O prazo de um segundo é deliberado para o exercício, não
recomendação de produção. `504` informa o estado da espera no gateway,
não o estado da gravação no banco.
