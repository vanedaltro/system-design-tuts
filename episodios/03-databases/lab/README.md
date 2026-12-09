# Laboratório · Uma reserva, um vencedor

Há duas partes independentes. O exemplo PostgreSQL usa um banco de testes local e schema temporário por rodada. Não aponte para produção. O exemplo Go não depende de um banco.

1. [PostgreSQL: corrida de reserva e EXPLAIN](postgres/README.md). A primeira conexão consegue alterar o assento; a segunda espera e, após o commit da primeira, atualiza zero linhas. O segundo exercício inspeciona o plano do mesmo filtro antes e depois de criar um índice composto em dados sintéticos.
2. [Go: atraso de réplica simulado](replica/main.go). Da pasta `replica`, rode `go run main.go` e `go test -v main.go main_test.go`. Observe v1 aparecer no primary antes da réplica. Avançamos ticks em memória, não tempo de rede.

No teste local com PostgreSQL 17.12, observamos uma reserva confirmada e uma atualização sem linhas, e Seq Scan → Index Scan na fixture de 200 mil linhas. Os três testes Go passaram. São experimentos controlados, não um benchmark de capacidade.
