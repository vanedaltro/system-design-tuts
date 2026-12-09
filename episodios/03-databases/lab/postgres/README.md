# PostgreSQL: duas reservas, um assento

Use **uma instância local de teste**, com Python 3.9+, cliente `psql` no PATH e um usuário com permissões de `CREATE` e `TEMP` no banco. Não há dependência Python de terceiros. As ferramentas usam as variáveis de conexão padrão do PostgreSQL.

Exemplo para macOS/Linux, a partir desta pasta, após disponibilizar o PostgreSQL local:

```sh
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres PGDATABASE=postgres
psql -X -c 'SELECT version();'
python3 corrida.py
psql -X -f indice.sql
```

Ajuste porta, usuário e banco conforme seu ambiente; use a autenticação da instância local. O teste de corrida cria e remove um schema temporário no sentido de ser descartável, mas normal para o PostgreSQL, pois precisa ser compartilhado por duas conexões. O nome começa por `sd_ep03_` e inclui um sufixo aleatório. Se você encerrar o processo à força, confira se esse schema ficou no banco de testes. O laboratório de índices usa uma tabela SQL `TEMP`, eliminada ao fechar a conexão.

## O que observar

**Corrida:** cada pedido abre sua própria sessão e transação `READ COMMITTED`. A obtém a linha, mas fica com a transação aberta. B tenta o mesmo `UPDATE`. Uma terceira conexão confirma o bloqueio consultando `pg_blocking_pids` antes de o script liberar A. Logo após o commit de A, o PostgreSQL reavalia a condição de B sobre a versão atualizada; B retorna zero linhas, sem erro SQL. O script interpreta isso como conflito, faz rollback de B e verifica o estado persistido. A vence por construção, para que seja reproduzível. Em tráfego real, não se pressupõe quem vencerá. A aplicação só deve reportar sucesso após o commit.

**Índice:** a consulta por par `(event_id, seat_id)` encontra a mesma e única linha nas duas versões. Na execução local, sem índice houve `Seq Scan`, com 199.999 linhas descartadas pelo filtro. Após criar o B-tree único composto houve `Index Scan`. O plano escolhido pode variar com estatísticas, versão e configuração. Custos do plano não são milissegundos. `EXPLAIN ANALYZE` executa a consulta; mesmo com `TIMING OFF` o tempo total é reportado. Não compare tempos como benchmark: há aquecimento de caches, ruído e diferenças de ambiente. Índices custam espaço e manutenção de escritas.

Fontes oficiais: [isolamento de transações](https://www.postgresql.org/docs/17/transaction-iso.html) e [leitura de EXPLAIN](https://www.postgresql.org/docs/17/using-explain.html).
