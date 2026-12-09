# Fila de trabalho: ACK manual, reentrega e DLQ

Simulação determinística com biblioteca padrão Rust. Não inicia RabbitMQ, não usa rede e não mede desempenho.

```sh
rustc --edition=2021 main.rs -o fila
./fila
rustc --edition=2021 --test main.rs -o fila-testes
./fila-testes
```

| Evento | Entregas | Resultado |
| --- | ---: | --- |
| `evt-ack` | 2 | Efeito na primeira; ACK não chega ao broker; duplicata não repete efeito; ACK na segunda |
| `evt-transitoria` | 2 | Primeira falha antes do efeito; segunda aplica e confirma |
| `evt-persistente` | 3 | Falha antes do efeito nas três; vai à dead-letter queue (DLQ) |

A fila mantém o mesmo `event_id` na reentrega. No primeiro cenário, simula-se um evento **já processado** cujo ACK não chegou, seguido pela recuperação da entrega pendente. Isso é diferente de uma confirmação do produtor de que o broker recebeu a publicação.

O limite é de três **entregas totais**, contando a inicial. Reenfileirar no fim, reentregar imediatamente e mover para uma DLQ após esse limite são escolhas do modelo. Não há persistência, relógio, rede, consumidores paralelos, prefetch, canal AMQP, política de broker nem garantia real de entrega ou ordem.

Neste modelo, a inserção de uma chave em um conjunto **é** o efeito de negócio. Para um efeito real em banco, grave a identidade do evento e faça a alteração numa única transação com unicidade e envie ACK só depois da confirmação. Para um efeito fora do banco, como um serviço externo, use idempotência no destino quando disponível; um conjunto local separado não elimina a janela de falha.

Referência: [ACK de consumidor e confirmação do produtor no RabbitMQ](https://www.rabbitmq.com/docs/confirms).
