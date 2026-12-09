# Episódio 10 · Cache KV de prefixo em um mini-Transformer

A API de ingressos recebe IDs de tokens sintéticos em
`POST /v1/tickets/generate`. Ela gera uma sequência curta e devolve
tokens, logits e contadores por meio do laboratório. Não há texto real
de cliente, dados de ingressos ou geração de respostas úteis de suporte:
os pesos são iniciais e fixos, não foram treinados.

- **Python / NumPy:** um bloco causal, quatro cabeças, dimensão 32,
  embedding posicional, normalização, MLP e projeção de saída; atenção e
  logit reais em FP64. Sem downloads de modelos.
- **Go:** proxy reverso mínimo e um destino HTTP fixado na inicialização,
  ambos no loopback. O backend valida o token fictício e resolve o
  namespace; ele nunca aceita que o corpo escolha o namespace.
- **Rust:** cliente local com um teste HTTP completo e 30 pares de
  requisições fria/quente. Sem tráfego para hosts externos.

## Execute

Requer Python 3.11+, Go 1.20+, Rust/Cargo (testado com Rust 1.88) e a
dependência Python declarada. Pode indicar os executáveis com as
variáveis `GO` e `CARGO`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 run.py --test
```

A primeira compilação Rust pode baixar dependências do Cargo.lock.
Depois, o runner usa portas efêmeras locais e compila os executáveis
em pasta temporária. Para ligar as três peças manualmente, cada uma
em um terminal na pasta do lab:

```bash
python3 python/server.py
go run go/main.go -port 8210 -upstream-port 8211
cargo run --locked --manifest-path rust/Cargo.toml -- 8210
```

O cliente testa a primeira chamada com o cache vazio; reinicie o
backend antes de executar o cliente novamente de forma manual.

## Chave, trabalho evitado e isolamento

O snapshot KV reaproveitável é indexado por
`(namespace autenticado, revisão do modelo, ids-v1, sequência exata do prefixo)`.
Um prefixo diferente, outra revisão e os namespaces evento B e demo são
misses, mesmo se todos os demais dados coincidem. O namespace vem de um
token fictício preatribuído no servidor, não de um cabeçalho de
namespace ou de um campo JSON. Sem token, a API devolve 401. Tokens do
lab são públicos e **não implementam autenticação de produção**.

O snapshot do prefixo fica somente leitura e cada requisição recebe uma
cópia de trabalho. KV gerado durante sufixo ou decode não volta para o
snapshot. O cache tem oito entradas LRU numa estrutura compartilhada:
as chaves não geram hits cruzados, mas capacidade e latência globais
podem interferir entre namespaces. Para isolamento forte, considere
cotas e caches separados. Não use este exemplo com dados sensíveis,
tráfego real ou como serviço exposto.

## Resultado de referência

Junção: prefixo de 96 tokens + sufixo de 4 tokens; seis tokens gerados.
A primeira escolha vem dos logits do prefill; os cinco tokens seguintes
exigem cinco chamadas autoregressivas adicionais. Na primeira fixture os
tokens frios e quentes foram `[1,6,26,23,18,23]` e o maior erro absoluto
entre logits frios e quentes foi 0. Os testes Python ainda comparam com
a referência que recompõe toda a sequência a cada passo (tolerância
absoluta de 1e-10), verificam a máscara causal, checam que as cópias KV não
compartilham memória e exercitam limite/expulsão LRU.

| No servidor, mediana de 30 pares | Frio | Quente |
| --- | ---: | ---: |
| Tokens calculados no prefill | 100 | 4 |
| Tokens KV reutilizados no prefill | 0 | 96 |
| Prefill + seleção do primeiro token | 1062,8 µs | 244,6 µs |
| Decode dos cinco tokens restantes | 403,4 µs | 425,1 µs |

Exemplo de uma execução nativa em Linux x86-64, NumPy 2.3.5/CPU,
FP64, uma thread BLAS. O prefill inclui consulta/cópia do cache e
escolha inicial; o decode inclui iterações e coleta de logits.
Não inclui rede, serialização JSON ou tempo de fila antes do handler.
A resposta só sai depois de gerar todos os tokens, de modo que
**não é TTFT percebido pelo cliente** nem teste de streaming,
concorrência, GPU ou um benchmark de produção. O trabalho de
decode continuou em cinco passos; as diferenças pequenas de tempo
não sustentam uma conclusão de ganho ou perda no decode.
