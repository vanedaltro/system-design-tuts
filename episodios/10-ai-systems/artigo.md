# IA em escala: por que a primeira resposta demora?

Duas pessoas abrem o assistente da bilheteria. Uma quer saber como transferir um ingresso; a outra quer saber o horário de abertura. As perguntas são diferentes, mas as duas começam com o mesmo manual de atendimento. Precisamos processar o manual inteiro de novo?

No episódio 10 de **System Design em 5 minutos**, usamos essa pergunta para montar uma API de inferência e medir o que um mini Transformer realmente reaproveita. O vídeo de cinco minutos tem slides em inglês; abaixo, vamos do desenho da arquitetura ao laboratório.

## 1. Antes de escolher a GPU, descubra o que está lento

Uma arquitetura mínima tem **gateway → fila limitada ou scheduler → workers de inferência → cliente**. O gateway autentica, escolhe a versão do modelo, limita o tamanho da entrada e aplica cotas. O scheduler decide o que entra no próximo lote de trabalho. Os workers mantêm pesos prontos e entregam respostas. Em produção, o cliente pode receber tokens por streaming; no nosso laboratório, a resposta HTTP é única.

Dentro do worker, ocorrem duas etapas:

* **Prefill:** o modelo processa os tokens de entrada, prepara o KV cache e produz os logits que permitem escolher o primeiro token.
* **Decode:** cada iteração usa o token anterior e o histórico de chaves e valores para gerar o próximo. O KV cache cresce durante a geração.

Métricas contam histórias diferentes. **TTFT** é quanto o cliente espera até o primeiro token: pode incluir rede, fila, tokenização e prefill. **ITL** mede o intervalo entre tokens consecutivos. **Latência total** termina no último token. **Throughput** mede o trabalho concluído por segundo. Reporte p50 e p95 com diferentes tamanhos de prompt e saída; uma média sozinha esconde quem ficou esperando. Sem streaming, medir o tempo do prefill dentro do servidor não é medir TTFT no cliente.

![Da pergunta ao primeiro token](figuras/01-inferencia.svg)

## 2. O que reaproveitamos entre pedidos?

O **KV cache dentro de uma requisição** evita recomputar os K/V anteriores a cada passo de decode. O **prefix cache entre requisições** guarda K/V de um início idêntico de prompt. Um mesmo manual pode servir a muitas perguntas, desde que tenha exatamente os mesmos tokens nas mesmas posições iniciais e o reuso seja autorizado. A parte nova ainda precisa passar pelo modelo.

Na prática, a chave precisa considerar o contexto de execução. Além dos tokens e da revisão, pense em templates, tokenizer, adapters, configurações posicionais e entradas multimodais quando relevantes. No laboratório, a identidade de demonstração determina o namespace no servidor. Uma alteração no prefixo ou no namespace começa com cache frio. Em produção, estabeleça as fronteiras por tenant, não confie em um identificador solto fornecido pelo cliente e avalie sinais indiretos, como diferença de latência. Nunca devolva metadados de cache entre clientes.

Cache de prefixo não é cache de resposta: o primeiro reaproveita um **estado intermediário** e ainda gera saída; o segundo devolve um **resultado pronto** e exige uma chave que cubra todas as entradas relevantes, além de regras para versão, validade e privacidade. Se uma busca em documentos (RAG) retornar trechos diferentes, só o começo que permaneceu idêntico é candidato ao reuso. A descrição do [prefix cache por blocos do vLLM](https://docs.vllm.ai/en/latest/design/prefix_caching/) mostra como um motor de produção identifica e administra esse estado.

![Prefix cache entre pedidos](figuras/02-cache.svg)

## 3. Por que escalar é mais do que subir outra réplica

**Continuous batching** permite que pedidos entrem e saiam conforme o scheduler avança, em vez de prender um lote inteiro ao pedido mais demorado. Isso pode aumentar throughput, mas prompts grandes ainda podem afetar a espera dos pequenos. Uma técnica é processar o prefill longo em partes. O outro limite é memória: pesos ocupam espaço relativamente fixo, mas o KV cache cresce com o contexto e com as sequências vivas.

Uma conta para planejar capacidade: em um modelo com 32 camadas, 8 cabeças K/V, dimensão 128 por cabeça e precisão de 2 bytes, a carga útil de K/V por token é `2 × 32 × 8 × 128 × 2 = 131.072 bytes`. Em uma sequência de 4.096 tokens, são **512 MiB**, sem contar pesos, blocos desperdiçados, ativações e outros buffers. Isso ajuda a decidir entre limitar contexto, reduzir concorrência por réplica, quantizar o cache ou usar mais capacidade. Não é um número de usuários: pessoas inativas não ocupam o mesmo orçamento que gerações simultâneas.

Com pouca carga, eu começaria com um pool simples de réplicas e um limite de fila. Depois, observaria **idade da fila, tokens/s, TTFT p95, ocupação do KV cache e taxa de acerto por tokens reaproveitados**. Adicionar réplicas oferece mais capacidade, mas pode espalhar o mesmo prefixo em caches diferentes. Afinidade com o cache pode ajudar; se concentrar tráfego demais, uma fila mais curta vale mais do que um hit. Mantenha timeout e cancelamento de ponta a ponta e dê ao gateway um modo de recusar o excesso sem derrubar os workers.

## 4. RAG, roteamento e ferramentas: dê limites a cada peça

Se o assistente precisar consultar a política vigente, o orquestrador pode buscar trechos em um vector store e colocar só os resultados autorizados no prompt. A busca semântica ajuda a encontrar documentos, mas similaridade não prova que um trecho basta para responder. Mostre fontes, teste recuperação e resposta separadamente e trate texto recuperado como dado, não como instrução. Um cache semântico de respostas exige cuidado ainda maior: “posso transferir?” e “já transferiram meu ingresso?” podem parecer próximos e pedir decisões diferentes.

Roteie perguntas simples para a opção mais barata que passe a avaliação. Um modelo maior pode atender casos difíceis, mas com limite de tempo e custo. Para ações, como transferir uma reserva, mantenha as ferramentas atrás de um gateway com autorização por operação, parâmetros validados e confirmação para ações sensíveis. Um modelo pode sugerir a ação; o serviço decide se ela é permitida. Para atendimentos particulares, filtre por tenant tanto na busca quanto nas ferramentas.

## 5. Laboratório: Python, Go e Rust no mesmo caminho

O **Python** executa a atenção causal do mini Transformer e mantém os K/V de prefixos. O **Go** faz a ponte HTTP entre o cliente e o worker. O **Rust** dispara os casos repetidos e lê os resultados. Usamos pesos fixos para medir equivalência numérica e quantidade de trabalho, não para avaliar qualidade de texto. Os tokens são sintéticos e as credenciais de teste servem só ao laboratório local.

Para controlar o experimento, mudamos uma coisa por vez: o estado frio ou quente do cache, um token do prefixo, o namespace ou a revisão do modelo. Em um acerto, cada pedido começa com sua própria cópia do estado e anexa seus tokens sem alterar a entrada compartilhada. A condição básica é: mesmos tokens gerados e logits dentro da tolerância. Se a resposta mudar, escalar a otimização seria escalar um erro.

**Resultado:** em 30 pares pelo gateway, o prefixo de 96 tokens já calculado poupou **96 dos 100 tokens de prefill**: foram 100 no frio e 4 no quente. Os seis tokens gerados foram idênticos; a maior diferença de logits frio/quente foi **0** nesta execução. O cache deixou de acertar ao trocar um token do prefixo, o namespace ou a revisão. Uma nova pergunta com o mesmo prefixo continuou acertando.

No backend local, a mediana até escolher o primeiro token passou de **1,063 ms para 0,245 ms**. A mediana dos cinco passos de decode ficou em **0,403 ms no frio e 0,425 ms no quente**. É um recorte em CPU, com NumPy em FP64, um único bloco de atenção de quatro cabeças e pesos não treinados. Sem streaming, o número de prefill não é TTFT de ponta a ponta. Não medimos GPU, carga concorrente nem qualidade de geração.

```bash
cd episodios/10-ai-systems/lab
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python run.py --test  # também requer Go e Rust/Cargo no PATH
```

Além dos pares pela rede local, o comando roda seis testes em Python para verificar, entre outros casos, a máscara causal, o cache independente por pedido e a referência que recalcula todo o histórico.

## 6. O que eu colocaria em produção primeiro

Versione pesos, tokenizer, template e políticas. Defina limites para a fila, tamanho da entrada e tokens gerados. Registre contagens e latência sem pôr prompts privados nos logs. Separe o tempo na fila, o primeiro token e o resto da geração; aplique tráfego de teste com prefixos repetidos **e** inéditos. Para a bilheteria real, a resposta sobre um pedido específico também tem que respeitar a autorização do episódio 9. Reutilizar K/V não libera acesso a reservas.

Se o produto fosse um assistente interno como o da bilheteria, eu testaria cache de prefixo antes de trocar o modelo: a hipótese é forte quando muitos pedidos começam iguais. Para uma API com prompts quase sempre diferentes, eu priorizaria limite de concorrência, batching e métricas de fila. Se o trabalho aumentar só em decode, otimizar prefill não resolve todo o problema.

## Conclusão

A melhor otimização começa medindo o que de fato se repete. O prefix cache poupa trabalho de prefill quando há um início comum e autorização para reutilizá-lo; não economiza a geração que ainda precisa acontecer. O laboratório mede esse ganho com o mini Transformer sem confundir menos tokens processados com a mesma redução de latência em produção.

[Código e comandos no GitHub](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/10-ai-systems) · [vLLM: métricas](https://docs.vllm.ai/en/stable/design/metrics/) · [Paper de PagedAttention](https://arxiv.org/abs/2309.06180)
