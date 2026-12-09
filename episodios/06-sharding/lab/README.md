# Episódio 6 · Um evento quente em quatro shards

Simulação determinística em Python, Go e Rust, sem dependências externas.
O lote representa um segundo hipotético: 6.400 escritas do evento 0, 534 do
evento 1, e 533 de cada um dos eventos 2 e 3. Os assentos de cada evento
começam em 0 e seguem em sequência. O número fictício de **6.000 escritas/s
por shard** serve apenas para comparar a demanda roteada com um limite
assumido. Os programas não medem throughput, tempo de resposta, fila ou
escritas completadas.

## Como rodar

Da pasta do laboratório, com Python 3, Go e Rust disponíveis:

```bash
python3 python/main.py
go run go/main.go
rustc --edition 2021 rust/main.rs -o /tmp/sd-ep06-sharding
/tmp/sd-ep06-sharding
```

Verifique os seis testes e compare a saída exata dos três programas:

```bash
python3 check.py
```

O verificador cria os binários Rust em uma pasta temporária, usa a biblioteca
padrão de cada linguagem e aceita `GO` e `RUSTC` como variáveis de ambiente
para indicar caminhos diferentes dos instalados no PATH. Verificado em Linux
x86-64 com Python 3.12.16, Go 1.24.13 e Rust 1.88.0.

## O que comparar

| Regra de roteamento | Shards 0, 1, 2 e 3 | Pico em um shard | Pico ÷ limite hipotético |
| --- | --- | --- | --- |
| `evento % 4` | 6.400 / 534 / 533 / 533 | 6.400/s, 80,00% do lote | 106,67% |
| `(evento + assento) % 4` | 1.999 / 2.000 / 2.001 / 2.000 | 2.001/s, 25,01% do lote | 33,35% |

Nos assentos sequenciais desta amostra, a composição espalha as escritas
do evento quente. Isso não garante equilíbrio em outras cargas: pedidos
concentrados no mesmo assento continuam com o mesmo dono. A composição
também pode exigir consultar mais de um shard para listar todo o evento.

Para cada regra, a reserva de `(evento=0, assento=13)` vai sempre para
o mesmo shard. O primeiro pedido é aceito; a repetição encontra o par
ocupado. Um teste usa outro evento com o mesmo assento no mesmo shard para
mostrar que a identidade inclui **o par**, não só o assento. A demonstração
é sequencial, em memória e sem concorrência. Não implementa idempotência,
transação, failover ou reprocessamento de um sistema real. Alterar a regra
ou o número de shards muda o roteamento e exige um plano de migração.
