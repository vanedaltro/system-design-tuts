# Sharding e Replication em 5 minutos: quando quatro bancos não bastam

## Quatro bancos. Um deles já está no limite.

Imagine que abriu a venda de ingressos de um show e chegaram 8.000 tentativas de reserva em um segundo. Se quatro shards recebem em média 2.000 tentativas cada, parece tranquilo. Só que 80% são para o mesmo show. Com a chave errada, um shard recebe sozinho 6.400.

Este é o episódio 6 da série System Design em 5 minutos. Vamos usar o sistema de ingressos dos capítulos anteriores para decidir quando dividir dados, quando copiar dados e quando manter tudo no mesmo banco.

## 1. Partitioning, Sharding, Clustering e Replication

- **Partitioning** divide logicamente os dados. Uma tabela de pedidos particionada por mês ainda pode morar em um único PostgreSQL. Uma consulta filtrada pelo mês pode evitar partições irrelevantes. Isso ajuda na manutenção e não cria, por si só, capacidade de escrita em outra máquina.

- **Sharding** distribui subconjuntos dos dados entre unidades independentes. Um router consulta a chave e manda a operação ao shard dono do registro. Você ganha capacidade horizontal se a carga se distribuir, mas passa a pagar em coordenação.

- **Replication** mantém cópias do mesmo subconjunto. Um primary por shard pode servir escritas e réplicas podem atender leituras que toleram atraso. Adicionar réplicas de leitura não divide a carga de escrita do primary.

- **Clustering** depende do contexto. Um database cluster pode ser um conjunto de nós que trabalham juntos. Clustering de dados ou clustered index diz respeito ao layout dos registros, não à distribuição por servidores. No PostgreSQL, o comando CLUSTER reordena fisicamente uma tabela usando um índice; a ordem não é mantida automaticamente em cada escrita.

Na prática, os quatro termos podem aparecer na mesma arquitetura. Cada shard pode ter um primary e suas próprias réplicas.

![Sharding e Replication](diagramas/replicacao.svg)

## 2. Escolha a chave olhando para as consultas

`event_id` deixa todo o mapa do show em um shard. Listar os assentos é fácil. Mas o show mais disputado vira o hot shard. Fazer hash de `event_id` espalha eventos diferentes; todas as reservas do mesmo show ainda vão juntas.

Para espalhar esse show, use `(event_id, seat_bucket)`. No laboratório, o cálculo simplificado é `(event_id + seat_id) % 4`. Em produção, mantenha buckets lógicos separados do número de nós físicos e use um mapa de roteamento. Mudar o divisor em um sistema vivo pode mudar o destino de chaves existentes sem mover seus dados.

Uma reserva aponta para o dono de um assento, onde uma condição atômica ou uma restrição única como `(event_id, seat_id)` protege a vaga. O mesmo assento sempre precisa chegar ao mesmo dono. Já a lista completa consulta até quatro shards e combina respostas: isso é scatter-gather. Para paginar, use ordem total, por exemplo (setor, fila, assento), e cursor; se precisar de uma visão estável durante mudanças, defina uma versão ou snapshot. Se um shard falhar, decida se a lista retorna erro ou um resultado explicitamente parcial. Comprar assentos em buckets diferentes exige coordenação adicional.

## 3. Laboratório: a média escondeu o pico

Simulamos um segundo com 8.000 operações roteadas, das quais 6.400 são do evento 0. Adotamos 6.000 operações/s por shard como capacidade hipotética. A mesma entrada passa pelas três implementações, em Python, Go e Rust.

```text
Shard                 0      1      2      3
Por evento        6.400    534    533    533
Por evento/assento 1.999  2.000  2.001  2.000
```

O pico cai de 6.400 para 2.001 operações no segundo simulado, cerca de 69% a menos. A média de 2.000 não mudou. A listagem do show passou de um para quatro destinos. Uma segunda tentativa para o mesmo assento encontra o mesmo dono e não vira uma segunda reserva no exemplo. O mapa em memória é sequencial: não prova unicidade sob concorrência nem mede latência de banco real.

Esses números não são limites de usuários. Para definir um limite real, rode cenários com distribuição desigual, meça p95/p99, filas, locks, bytes gravados, lag e recuperação sob falha. Se os usuários disputarem um único assento, dividi-lo entre shards seria incorreto: o dono ainda precisa serializar as tentativas. Aí entram fila, limitação de taxa e feedback claro de lotação.

![Carga por shard](diagramas/carga.svg)

## 4. A reserva acabou de acontecer. Posso ler da réplica?

Se a cópia é assíncrona, sim para leituras que aceitam atraso, como alguns painéis; não presuma que ela já viu a compra. Para a confirmação, leia do primary ou espere a réplica alcançar a posição da escrita. Em falha, uma promoção pode perder escritas já confirmadas caso não tenham chegado à cópia promovida. Meça quanto você pode perder (RPO) e quanto pode ficar fora do ar (RTO). Uma confirmação síncrona pode reduzir o risco ao custo de esperar pela rede; confirme o que foi gravado, aplicado ou só recebido em cada configuração.

Protocolos com maioria, quando usados para confirmar escritas, normalmente impedem o lado minoritário de continuar aceitando novas escritas durante uma partition de rede. Num grupo de três votantes, a maioria é dois. Não confunda réplicas assíncronas com um protocolo de consenso. E mantenha backups com restauração testada: uma exclusão acidental pode chegar às réplicas também.

## 5. Como mudar o mapa sem vender a mesma vaga duas vezes

Copie os dados, acompanhe as mudanças novas, verifique contagens e invariantes e só então faça o cutover. Garanta que roteadores antigos não continuem escrevendo no dono antigo: use uma versão de rota e rejeite escritas obsoletas. Defina quando é seguro voltar atrás; depois do cutover, já pode haver escritas válidas apenas no destino novo. O fluxo de resharding documentado pelo Vitess usa cópia, catch-up e comparação antes da troca.

## 6. Três casos para praticar a escolha

- **Ingressos:** distribuir por assento preserva reservas pontuais, mas encarece a listagem e a compra conjunta.
- **Feed à la Instagram ou X:** uma divisão por leitor facilita abrir o feed; distribuir uma publicação de uma conta popular pode concentrar a produção de trabalho. Meça fan-out e atraso antes de escolher onde materializar o feed.
- **Streaming à la Netflix ou YouTube:** separar catálogo e tráfego de mídia. Consultar metadados de um vídeo e servir o arquivo a milhares de espectadores são problemas diferentes. O segundo é candidato a cache e CDN, não apenas mais shards no banco.

Esses dois últimos exemplos são exercícios de design, não descrições da arquitetura atual dessas empresas.

## Conclusão: primeiro meça a carga do dono mais ocupado

Eu começaria com um banco bem indexado, mediria as consultas e usaria partitioning para resolver um problema local, como retenção por data. Adotaria Replication para disponibilidade ou leituras que toleram atraso, e Sharding quando a escrita ou armazenamento não coubessem com folga em um nó e a chave pudesse espalhar o pico. Se a distribuição ganhar desempenho numa consulta e piorar outra, escolha lado a lado com as métricas e os requisitos da aplicação.

[Código, diagramas e instruções no GitHub](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/06-sharding) · [PostgreSQL: Partitioning](https://www.postgresql.org/docs/current/ddl-partitioning.html) · [PostgreSQL: CLUSTER](https://www.postgresql.org/docs/current/sql-cluster.html) · [Vitess: Sharding e Resharding](https://vitess.io/docs/concepts/shard/)

