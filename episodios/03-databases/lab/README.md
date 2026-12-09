# Laboratório · Uma reserva, um vencedor

Há três exemplos. As duas simulações de réplica implementam o mesmo cenário. O exemplo PostgreSQL usa um banco de testes local e schema temporário por rodada. Não aponte para produção. As simulações em Go e Rust não dependem de um banco.

1. [PostgreSQL: corrida de reserva e EXPLAIN](postgres/README.md). A primeira conexão consegue alterar o assento; a segunda espera e, após o commit da primeira, atualiza zero linhas. O segundo exercício inspeciona o plano do mesmo filtro antes e depois de criar um índice composto em dados sintéticos.
2. [Go: atraso de réplica simulado](replica/main.go). Da pasta `replica`, rode `go run main.go` e `go test -v main.go main_test.go`. Observe v1 aparecer no primary antes da réplica. Avançamos ticks em memória, não tempo de rede.

3. [Rust: o mesmo atraso de réplica](replica-rust/README.md). Rode os mesmos passos lógicos no exemplo em Rust e compare a saída com Go. A escrita fica visível no primary antes de aparecer na réplica, que converge no segundo tick.

No teste local com PostgreSQL 17.12, observamos uma reserva confirmada e uma atualização sem linhas, e Seq Scan → Index Scan na fixture de 200 mil linhas. Os três testes Go e os quatro testes Rust passaram. Conferimos também que a saída dos dois executáveis é idêntica. São experimentos controlados, não um benchmark de capacidade.
