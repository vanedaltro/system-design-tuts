# Reserva, outbox e emissão de ingresso

    python3 demo.py
    python3 -m unittest -v

Somente Python padrão (SQLite 3.24+). A reserva e seu evento são gravados na mesma
transação do produtor. O publicador copia o evento para um segundo banco,
o broker simulado, e só marca a outbox depois do commit deste. Uma interrupção
entre esses passos causa republicação com o mesmo ID lógico e outro ID de entrega.

O consumidor grava o ID lógico e o ingresso numa única transação do terceiro banco.
Se cair antes do commit, nenhum dos dois fica registrado. Se cair depois do commit
e antes do ACK, a nova entrega encontra o mesmo ID e confirma sem emitir outro
ingresso. O exemplo simula a interrupção com exceções e reabre as conexões nos
mesmos arquivos; não injeta queda do sistema, perda de disco ou partição de rede.

Execução esperada: 1 reserva, 2 entregas persistidas, 1 evento processado,
1 ingresso e 0 entregas pendentes. O laboratório usa um publicador e um consumidor,
sem serviço de filas real, escalonamento de retries, DLQ ou expurgo de IDs.
A entrega pode se repetir. O efeito local é deduplicado porque o ingresso
e o registro de processamento compartilham a mesma transação. Isso não
garante exatamente um e-mail, SMS ou outra ação externa. Para um provedor
externo, use uma chave de idempotência suportada por ele e defina como
reconciliar respostas incertas.

O ID lógico do evento não substitui uma chave de idempotência da API: chamar
reserve novamente com o mesmo ID causa conflito neste laboratório. Em produção,
retries da API podem devolver o resultado original quando a chave e o conteúdo
da solicitação coincidirem.
