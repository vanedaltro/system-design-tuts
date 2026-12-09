# APIs em 5 minutos: contratos, API gateways e retries sem duplicar reservas

Você aperta “Reservar”, a conexão cai e o app não recebe a resposta. O banco pode ter confirmado a reserva. Se o app repetir a solicitação, como garantir que vai receber a mesma reserva em vez de fazer outra?

No episódio 3, a transação protegeu o último assento. No 4, uma outbox protegeu o evento de confirmação. Neste, a API precisa explicar ao cliente como repetir a operação e o gateway precisa impor limites sem decidir se o assento está livre.

## 1. O contrato inclui o caminho que deu errado

Para uma API de reservas eu começaria com **REST sobre HTTP**. O POST cria e devolve **201 Created** com Location; o GET retorna o recurso. Se o ingresso ainda estiver sendo emitido, isso pode ser um campo da reserva já criada. Se o pedido só foi aceito e a criação ainda não aconteceu, é outro contrato, por exemplo **202 Accepted** com um caminho para acompanhar.

```http
POST /v1/reservations
Content-Type: application/json
Idempotency-Key: exemplo-cliente-42

{"seat":"A-12"}
```

```http
HTTP/1.1 201 Created
Location: /v1/reservations/9007199254740993
Content-Type: application/json

{"id":"9007199254740993","seat":"A-12"}
```

O cliente deve saber tratar também 400 (entrada inválida no laboratório), 404 (recurso inexistente), 409 (conflito), 429 (limite) e 504 (gateway não recebeu a resposta a tempo). Em produção, 401 pede credencial válida; 403 é uma política que não permite aquela ação. Login e autorização sobre **o recurso específico** são perguntas diferentes.

## 2. Retry seguro não é só tentar de novo

O app cria a chave uma vez para a operação. Depois de timeout ou perda de conexão, usa **a mesma chave e a mesma intenção**. O backend armazena a reserva e a resposta (status, corpo e Location) na mesma transação local. Depois:

- Mesma chave, mesmo assento: repete o 201 e a mesma Location.
- Mesma chave, outro assento: 409 `idempotency_conflict`.
- Outra chave, assento já ocupado: 409 `seat_taken`.

Em produção, deduplicação precisa de escopo (por exemplo cliente autenticado + operação + chave), restrição no banco, política de expiração e análise da janela de retries. O gateway pode encaminhar a chave, mas não consegue adivinhar a regra de negócio nem usar uma memória local como fonte da verdade. Um 504 também **não cancela** algo que o backend já confirmou. Não faça retry automático de escrita sem um contrato seguro para repetição.

## 3. Gateway, load balancer e BFF fazem trabalhos diferentes

- **Load balancer** distribui tráfego por instâncias saudáveis.
- **API gateway** dá uma entrada comum, roteia chamadas, pode impor quotas e timeouts e gerar sinais para observabilidade. Em produção, também pode validar credenciais e TLS, com configuração e serviços apropriados.
- **BFF (Backend for Frontend)** adapta os dados para um cliente específico. Um app móvel pode receber um resumo da reserva e um desktop pode pedir detalhes. Não duplique a regra da reserva no BFF.

No laboratório, o proxy HTTP em Go tem um único upstream local configurado na inicialização, rota explícita, X-Request-ID, limite opcional e timeout. Ele não faz autenticação, TLS, quotas distribuídas nem autorização. Não exponha esse exemplo à rede. Na arquitetura real, mantenha a autorização de objeto nos serviços e preserve a linha de confiança entre borda e backend.

## 4. REST, gRPC e GraphQL: escolha pelo consumidor

**REST:** encaixa bem para recursos públicos como reservas; funciona com as semânticas de HTTP, caches apropriados e ferramentas comuns de integração. **gRPC:** eu consideraria entre serviços que usam contratos tipados e código gerado, ou precisam de streaming, lembrando deadlines e compatibilidade de campos. **GraphQL:** vale comparar quando telas muito diferentes precisam selecionar combinações de dados; exige orçamento de execução, limites e cuidado com N+1. Para push ao navegador, compare SSE (servidor para cliente) e WebSocket (conversa nos dois sentidos). Nenhum deles substitui o evento de negócio do episódio 4.

O formato não salva um contrato mal definido. Padronize paginação, campos obrigatórios e o que pode mudar. OpenAPI ajuda a documentar REST e a gerar clientes/stubs, mas teste o que o servidor realmente devolve. Adicionar um campo só é compatível se os consumidores toleram campos desconhecidos. Não mude tipo, significado ou obrigatoriedade em silêncio; planeje migração e desativação da versão antiga.

## 5. Por que o ID é string?

Garanta que os identificadores sobrevivam ao cliente, não só ao banco. O valor 9007199254740993 é válido em um inteiro de 64 bits, mas não é seguro como Number em JavaScript. No teste em Node, dois números JSON vizinhos (9007199254740992 e 9007199254740993) viraram o mesmo valor. Como strings decimais eles continuam diferentes; quando precisa fazer contas, BigInt lê a string sem perda. No recurso HTTP, o cliente deve tratar o ID como identificador opaco.

## 6. Um teste de integração vale mais que um desenho bonito

O laboratório usa Python e SQLite no serviço, Go no gateway e Node para validar a precisão do ID. A verificação passou pelo HTTP real: criação, retry, GET e os dois conflitos. Os cinco testes do backend incluem reinício e concorrência; os seis do gateway incluem limite 429, timeout 504 e propagação de cabeçalhos. A checagem de IDs passou no Node.

Para dimensionar, não use “10 mil usuários = precisa de gateway”. Se cada um consultar a cada 20 segundos, são 500 leituras/s em média, e o pico de abertura de vendas pode ser muito maior. Compare RPS, erros, rejeições 429, p95/p99, saturação de banco e latência no upstream. Uma quota configurada não é promessa de capacidade. Se você replicar um gateway com quotas em memória, cada réplica tem seu próprio contador; um limite global precisa de outra arquitetura.

**Pergunta de entrevista:** o cliente recebeu 504 e o banco gravou. O que deve acontecer? A tentativa seguinte usa a mesma chave; o backend devolve o resultado original e não cria outra reserva. O gateway limita tráfego. O backend preserva o significado da operação.

[Laboratório e diagramas](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/05-apis)

Referências: [Semântica HTTP (RFC 9110)](https://www.rfc-editor.org/rfc/rfc9110.html) · [Interoperabilidade de números JSON (RFC 8259 §6)](https://www.rfc-editor.org/rfc/rfc8259.html#section-6) · [Conceitos do Amazon API Gateway](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-basic-concept.html) · [Introdução ao gRPC](https://grpc.io/docs/what-is-grpc/introduction/).
