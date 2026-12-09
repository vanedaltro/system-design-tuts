# Cliente Rust para o contrato de reservas

O cliente chama o gateway Go no loopback; ele não substitui o gateway nem o backend Python/SQLite. Use somente um banco descartável. Requer Rust/Cargo e `curl` 7.84 ou posterior (para ler o cabeçalho com `%header{location}`). O Rust orquestra as chamadas, preserva os bytes da resposta e interpreta JSON com Serde. O curl implementa HTTP, sem shell, proxy, redirecionamento ou autenticação.

Inicie o [backend](../backend/) e o [gateway](../gateway/) conforme as instruções do laboratório. Depois, a partir de `lab`:

```sh
cd rust-client
cargo test --locked
cargo run --locked -- A-14
```

`A-14` é o assento padrão. Para repetir, use um banco limpo ou outro assento livre. O segundo argumento opcional é a porta do gateway, padrão `8100`. O endereço é sempre `127.0.0.1`.

O cliente executa cinco chamadas:

| Chamada | Verificação |
| --- | --- |
| POST com nova chave e assento livre | 201; ID é string decimal acima de 2⁵³; `Location` aponta para a reserva |
| Mesmo POST, mesma chave e corpo | 201 com o mesmo `Location` e os bytes de corpo idênticos |
| GET no `Location` | 200, mesmo ID e mesmo assento |
| POST com mesma chave e outro assento | 409 `idempotency_conflict` |
| POST com nova chave e assento já ocupado | 409 `seat_taken` |

Não há retries automáticos. Neste exercício, o cliente cria a chave para uma execução. Em um produto, persista uma chave por intenção de negócio para reaproveitá-la após uma falha ou reinício. O exemplo não implementa credenciais, TLS ou teste de carga.
