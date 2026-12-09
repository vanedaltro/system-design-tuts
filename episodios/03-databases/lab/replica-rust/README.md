# Réplica atrasada em Rust

A mesma simulação determinística do laboratório em Go, sem dependências externas, conexões ou relógio real.

A partir desta pasta, com Rust 1.70 ou superior:

```sh
rustc --edition=2021 main.rs -o replica-rust
./replica-rust
rustc --edition=2021 --test main.rs -o replica-testes
./replica-testes
```

O assento 12 começa disponível na versão 0. No tick 0, uma gravação no primário o marca como indisponível e aumenta a versão para 1. A réplica ainda devolve a versão 0 nos ticks 0 e 1. No tick 2, ela aplica a mudança e passa a devolver a versão 1.

Cada escrita entra em uma fila FIFO com seu próprio tick de aplicação. Se várias escritas enfileiradas vencerem no mesmo tick, elas são aplicadas na ordem da gravação. Os testes cobrem o estado inicial, a defasagem, a convergência, a ordem das escritas e a saída completa.

Dois ticks são uma escolha didática, não uma promessa de atraso, medição ou configuração de um banco real. A réplica defasada não decide se a reserva foi efetivada: essa decisão cabe à operação de escrita no primário.
