# Eventos em 5 minutos: Kafka, Kinesis e RabbitMQ na prática

Você comprou o último assento. O banco confirmou a reserva, mas o serviço de ingressos ficou fora do ar. A API mostra erro e manda você comprar de novo? Ou confirma a reserva e diz que o ingresso está sendo emitido?

No episódio 3, usamos o PostgreSQL para impedir duas reservas do mesmo assento. Agora vamos tirar o trabalho que pode esperar do caminho do usuário, sem perder o evento nem emitir ingresso duplicado.

## 1. Comando, evento e trabalho assíncrono

Um **comando** pede uma ação: emitir este ingresso. Um **evento** registra um fato que já aconteceu: reserva confirmada. O produtor publica; o broker armazena e encaminha; o consumidor processa. A API só confirma depois do commit da reserva. Emissão pode ficar pendente e o frontend pode consultar esse estado. Se quiser que o próprio pedido seja apenas aceito para processamento, 202 é outra semântica: não diga que a reserva acabou de ser confirmada se ela ainda não existe.

No exemplo, o evento teria `event_id`, `type`, `reservation_id`, `schema_version` e o instante do fato. Cada reentrega conserva o mesmo ID. Não precisamos copiar e-mail, cartão ou outros dados pessoais para toda partição, fila e DLQ.

## 2. Não grave no banco e publique como duas operações independentes

Se gravar a reserva e cair antes de publicar, o ingresso pode nunca sair. Se publicar antes de confirmar a reserva, pode sair um ingresso para uma transação revertida. A **transactional outbox** grava a reserva e a intenção de publicar na mesma transação:

```sql
BEGIN;
WITH reservada AS (
    UPDATE seats SET status = 'reserved'
    WHERE seat_id = 12 AND status = 'available'
    RETURNING seat_id
)
INSERT INTO outbox (event_id, event_type, reservation_id)
SELECT 'evento-123', 'reservation.confirmed', 'reserva-42'
FROM reservada;
COMMIT;
```

Este SQL ilustra o desenho no PostgreSQL; o laboratório usa SQLite e dois comandos na mesma transação. Se a atualização não reserva a linha, não existe evento para publicar. Um relay publica o evento, espera a confirmação do broker e marca a outbox. Se cair entre esses dois últimos passos, pode publicar novamente. Por isso o consumidor usa uma chave única de deduplicação e grava **o efeito local junto com essa marca**, na mesma transação. Para um efeito externo, como e-mail, procure uma chave de idempotência no provedor ou trate a confirmação incerta com reconciliação. Uma tabela local não dá “exactly-once” no mundo inteiro.

A outbox pode ser lida por polling ou por **CDC** (Change Data Capture). Com PostgreSQL, Debezium e Kafka, o conector pode acompanhar alterações confirmadas no log do banco e encaminhar os registros da outbox. Não transforme toda mudança de tabela em evento público: use um contrato de domínio, planeje snapshot, offset e monitoramento do lag, e mantenha a deduplicação.

## 3. Como escolher a ferramenta

- **RabbitMQ:** eu começaria por uma fila de trabalho se a necessidade for distribuir a emissão de ingressos entre workers, com roteamento, confirmação e retry. Exchanges roteiam para filas. Publisher confirm indica processamento da publicação pelo broker; consumer acknowledgement é uma confirmação separada de consumo. Uma confirmação do produtor, sozinha, não prova que a mensagem chegou a uma fila: se publicação sem rota for um risco, trate os retornos do modo mandatory ou configure uma rota alternativa. Mensagens confirmadas pelo consumidor saem da fila de trabalho; RabbitMQ Streams é outro modelo.
- **Kafka:** eu escolheria um log retido quando analytics, notificações e auditoria precisam ler o mesmo histórico independentemente, e refazer uma projeção faz parte do trabalho. Cada consumer group acompanha offsets por partição. A ordem é da partição, não do tópico inteiro. Escolha a chave conforme a ordem que importa: o ID da reserva, não um ID novo a cada evento. A retenção limita o que ainda pode ser reprocessado.
- **Amazon Kinesis Data Streams:** eu consideraria quando a infraestrutura já está na AWS e quero um stream gerenciado para conexões como Lambda, Flink ou aplicações próprias. A partition key influencia para qual shard o registro vai; o alvo de ordenação não é o stream inteiro. Consumidores acompanham checkpoints pela integração ou biblioteca que usam. Uma chave muito popular pode concentrar escrita num shard. Escolha modo de capacidade, retenção e fan-out com base na carga e nas quotas, não pela contagem de usuários.

Fila e log podem existir no mesmo sistema. O log mantém o histórico para consumidores independentes; a fila pode distribuir um trabalho específico. Eu não implantaria os dois antes de ter os dois requisitos.

## 4. Retries, DLQ e pressão de fila

Trate falha temporária com atraso, jitter e tentativas limitadas. Mensagem inválida não fica mais válida na centésima tentativa: limite a repetição e envie para uma **dead-letter queue (DLQ)** ou outro destino de falhas. Guarde a causa e o identificador, gere alerta e planeje como reprocessar depois da correção. DLQ não é lixeira. Não jogue toda a fila de falhas de volta de uma vez.

Suponha uma fila com 30 mil mensagens pendentes, chegada de 500/s e processamento sustentado de 700/s. A vazão líquida é 200/s: a fila leva **150 segundos** para esvaziar se essas taxas se mantiverem. Se o consumidor processa 500/s, o atraso não diminui; se processa menos, cresce. Não é um benchmark. Monitore idade do evento mais antigo, lag por partição ou shard, taxa de retry, DLQ e latência da confirmação de publicação. Registre tamanho dos eventos e identifique chaves quentes. Backpressure pode pedir limites de concorrência, não só mais workers.

## 5. Laboratório: provoque a falha de propósito

- Python + SQLite: confirme reserva e outbox, simule a falha entre confirmação de publicação e marcação, reinicie e confira deduplicação.
- Go: simule um log particionado com duas leituras independentes e refaça uma delas sem mover a outra.
- Rust: simule manual ACK, reentrega, limite de tentativas e DLQ numa fila de trabalho.

O SQLite é real no primeiro exercício. Go e Rust são modelos didáticos. O laboratório não executa Kafka, Kinesis nem RabbitMQ, não mede latência desses produtos e não envia e-mail real. O objetivo é enxergar as garantias e as falhas antes de escolher o serviço.

**Resultado:** o exercício Python recebeu duas publicações do mesmo ID e simulou reentrega sem ACK: permaneceu um ingresso. Em Go, voltar o offset da auditoria reprocessou os dois eventos da reserva, sem mover o consumidor de notificações. Em Rust, a falha persistente foi à DLQ na terceira entrega, e o ACK perdido não duplicou o efeito local.

**Pergunta de entrevista:** a reserva foi confirmada e o produtor não sabe se a mensagem chegou. Eu republicaria com o mesmo ID e protegeria o efeito no consumidor. A resposta não é desligar o retry para evitar duplicata, nem confiar que o broker vai tornar sua API de e-mail transacional.

[Laboratório e diagramas](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/04-events)

Referências: [Apache Kafka](https://kafka.apache.org/documentation/) · [Conceitos de Kinesis Data Streams](https://docs.aws.amazon.com/streams/latest/dev/key-concepts.html) · [Confirmações e acknowledgements do RabbitMQ](https://www.rabbitmq.com/docs/confirms) · [Transactional outbox na AWS](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html).
