# Bancos de dados em 5 minutos: índices, reservas e escala sem chute

Você entra no app, vê que o último assento está livre e aperta “Reservar”. Outra pessoa faz a mesma coisa no mesmo instante. No episódio anterior, três backends consultavam o assento 12. Agora a pergunta é outra: **onde fica a regra que impede duas confirmações?**

## 1. Comece pelo que não pode dar errado

Eu usaria PostgreSQL para assentos, reservas e pedidos. A unidade importante não é só “um número de assento”: é o par sessão + assento. Esse par pode ser chave primária da tabela de assentos e precisa identificar uma única reserva ativa na fonte da verdade. Restrições como PRIMARY KEY, UNIQUE e FOREIGN KEY evitam que outros caminhos de escrita quebrem a regra.

Fazer primeiro SELECT, decidir no código e depois mandar um UPDATE incondicional abre um intervalo para duas solicitações lerem “livre”. A operação crítica precisa verificar e escrever juntas. Exemplo para um sistema com várias sessões. O laboratório usa uma única sessão e, por isso, filtra só por seat_id:

```sql
UPDATE seats
SET status = 'reserved'
WHERE session_id = 7
  AND seat_id = 12
  AND status = 'available'
RETURNING seat_id;
```

No PostgreSQL, em READ COMMITTED, uma atualização concorrente da mesma linha pode esperar a primeira transação. Depois que ela confirma, o banco reavalia a condição na nova versão da linha. Uma sessão recebe o assento no RETURNING; a outra recebe zero linhas. A API só confirma depois do COMMIT. A aplicação pode traduzir zero linhas para HTTP 409 quando já sabe que aquele assento existe e o conflito é de disponibilidade. Se registrar uma reserva, um pedido ou o resultado da chave de idempotência, escreva tudo o que for necessário à mesma unidade de trabalho na mesma transação. Idempotência resolve retry da mesma operação; não substitui a regra de disputa entre clientes diferentes.

## 2. Antes de colocar mais servidores, olhe a query

Um índice B-tree ajuda o banco a achar uma pequena parte da tabela sem percorrer todas as linhas. Não é grátis: ocupa espaço e precisa ser mantido nas escritas. Um índice que serve à lista de reservas de uma sessão pode não servir à busca pela data em todas as sessões. Comece pelo filtro e pela ordenação que realmente aparecem na aplicação.

Além do índice, confira o pool de conexões. Quatro réplicas da aplicação com 30 conexões cada podem abrir 120 conexões para o mesmo banco; subir réplicas sem orçamento de conexões pode piorar a fila. Com EXPLAIN (ANALYZE, BUFFERS), compare antes e depois: qual plano foi escolhido, quantas linhas foram examinadas, quantos blocos foram lidos ou encontrados em cache. O planejador pode preferir Seq Scan quando a consulta precisa de grande parte das linhas. ANALYZE no EXPLAIN executa a consulta de verdade; não use em escrita de produção como se fosse só uma prévia.

## 3. Réplica para ler; primary para o que acabou de mudar

Uma read replica assíncrona pode atrasar. Logo depois do COMMIT, ela ainda pode mostrar “disponível”. Isso talvez sirva para a página de navegação, mas não para a tela “minha reserva foi confirmada”. Para esse caminho, leia do primary ou só volte a servir pela réplica quando puder verificar que ela aplicou a escrita. Nunca deixe uma leitura de cache ou réplica substituir a verificação na escrita.

Replicação pode aumentar capacidade de leitura e ajudar na disponibilidade, dependendo da arquitetura. Não é um backup: se uma alteração indevida for replicada, você ainda precisa de uma forma de restaurar o estado anterior e testar a recuperação. Também não aumenta magicamente a capacidade de escrita de um primary.

## 4. SQL ou NoSQL? Escolha pelo padrão de acesso

- **Relacional**, como PostgreSQL: pedidos, assentos, pagamentos, com restrições e relações entre dados.
- **Key-value**, como Redis: lookup rápido por chave, por exemplo um cache do mapa de assentos. TTL limita a vida da entrada, não garante que esteja atualizada.
- **Documento**, como MongoDB: quando a maior parte das leituras trabalha com um documento agregado, exemplo metadados de um catálogo. Modele também índices, atualizações e duplicação.
- **Wide-column**, como Cassandra: quando os caminhos de consulta são previsíveis e a escolha da partition key faz parte do desenho, por exemplo eventos por dispositivo e janela de tempo.
- **Grafo:** quando a consulta costuma seguir relações por vários saltos, como ligações entre contas. A estrutura de ligações é parte central do acesso.
- **Analítico colunar**: relatórios que varrem muitas linhas e poucas colunas têm perfil diferente da atualização de uma reserva. Não confunda esse desenho com wide-column.

Isso não define se um banco é automaticamente “forte” ou “eventual”: a garantia depende da operação, configuração e topologia. Dependendo da carga, PostgreSQL também pode servir um catálogo com JSONB; não se ganha pontos por instalar cinco bancos sem precisar.

## 5. Quando particionar, replicar ou fazer sharding

**Partitioning** divide uma tabela, por exemplo por mês, sem necessariamente sair do mesmo Postgres. Pode facilitar retenção e ajudar o banco a ignorar partições que a query não precisa ler. **Replication** guarda cópias dos dados. **Sharding** divide linhas entre servidores ou grupos de servidores. Desenhe a chave a partir de onde está a carga; se todo mundo quer o mesmo evento, sharding por evento não quebra sozinho esse pico.

Exemplo de dimensionamento, não resultado do laboratório: 10 mil usuários ativos atualizando a cada 20 segundos são 500 leituras/s em média. Se cada leitura que erra o cache faz uma consulta, 90% de acertos deixam 50 consultas/s, além das escritas. Com cache frio, voltam até 500/s. Em uma venda que abre para todos às 10h, a média pode esconder o pico. Eu mediria p95/p99, espera por locks, conexões, hit rate e atraso da réplica; depois testaria a falha que mais preocupa.

Em multi-region, começar com uma região de escrita por conta ou entidade simplifica conflitos. Uma região distante pode servir leituras quando a defasagem cabe no produto. Aceitar a mesma escrita em várias regiões exige regras explícitas para concorrência, falha de rede e reconciliação.

Em vídeo estilo Netflix ou YouTube, esses bancos podem guardar metadados, permissões ou histórico. Não confunda isso com o caminho que entrega os bytes do vídeo. Num feed estilo X ou Instagram, descubra se está faltando capacidade para ler os posts ou para distribuir milhões de atualizações de uma conta popular. As duas cargas pedem soluções diferentes.

## 6. Laboratório e pergunta de entrevista

O repositório traz a corrida de reserva em PostgreSQL, a inspeção de um plano de consulta e uma simulação controlada de atraso de réplica em Go. A simulação não usa um cluster e não mede atraso de rede; permite mudar a ordem dos eventos e observar qual leitura enxerga o commit.

**Pergunta:** por que a confirmação fica no primary mesmo se movermos o catálogo para réplicas? Porque o problema de confirmação é ler a alteração já aplicada e preservar uma regra de concorrência; o catálogo aceita uma defasagem que essa operação não aceita.

**Resultado observado:** no PostgreSQL local, confirmei o bloqueio da segunda conexão. A primeira reservou, a segunda atualizou zero linhas e o assento terminou com um único dono. Com 200 mil linhas sintéticas, o plano passou de Seq Scan, que descartou 199.999 linhas, para Index Scan usando o índice composto; ambos retornaram uma linha. Na simulação em Go, a réplica ainda mostrava “livre” no tick 1 e convergiu no tick 2. Os ticks não representam milissegundos reais.

**Conclusão:** uma reserva precisa de uma regra no banco, não de uma tela mais rápida. Antes de dividir dados entre servidores, meça as queries e diga quais operações aceitam ler dados antigos.

[Laboratório e diagramas](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/03-databases)

Referências: [Isolamento de transações no PostgreSQL](https://www.postgresql.org/docs/current/transaction-iso.html) · [Como usar EXPLAIN](https://www.postgresql.org/docs/current/using-explain.html) · [Warm standby e replicação](https://www.postgresql.org/docs/current/warm-standby.html) · [Shards no Vitess](https://vitess.io/docs/concepts/shard/).
