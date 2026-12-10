# Episódio 13: quatro estudos de caso de System Design

Dimensione primeiro. Os volumes a seguir são **hipóteses**, não tráfego medido. Uma média diária não é um pico; modele a hora mais movimentada e chaves populares antes de escolher ferramentas.

| Caso | Estimativa inicial | Arquitetura sugerida |
| --- | --- | --- |
| Encurtador de URL | 10 milhões de redirecionamentos/dia ÷ 86.400 ≈ **116/s** em média; pico hipotético de 10× ≈ **1.160/s**. 100 mil criações/dia a 500 B por registro ≈ **50 MB/dia**, sem índices ou réplicas. | Unicidade no armazenamento para criar aliases; cache para leituras populares, com expiração e invalidação para remoções. |
| Chat | 150 mil usuários ativos × 20 mensagens/dia = **3 milhões/dia**, ~**35 novas mensagens/s** em média. A 1 KiB por mensagem: **~2,86 GiB/dia**, sem anexos. | Log por sala com cursor; conexões persistentes para notificações e retomada. Ordenar dentro de uma sala, não o mundo todo. Conexões e entregas a vários membros são contas distintas. |
| Feed | **1 milhão de destinatários × 3 posts = 3 milhões de entradas** pré-materializadas se cada post chegar a todos. **60 mil aberturas** são outra unidade: pedidos que podem consultar vários autores e ordenar muitos candidatos. | Pré-materializar caixas de autores comuns; manter posts de alto alcance por autor e mesclar na leitura. Avaliar volume real de candidatos, cache, picos e custo dos dois caminhos. |
| Corridas | 20 mil motoristas ativos com atualizações a cada 5 s geram **4 mil posições/s** se todos estiverem conectados. Isso não é taxa de corrida. | Índice espacial para candidatos e atribuição transacional; limitar a idade das posições. Buscar perto não resolve duas corridas disputando o mesmo motorista. |

Essas contas não incluem retransmissão, retenção, overhead ou crescimento. Escolha metas de latência e frescor, então valide hipóteses com medidas apropriadas.

## Rodar tudo

A partir desta pasta, com Python 3.10+, Go e Rust (edição 2021) no PATH:

```sh
python3 -B test_lab.py
```

O script usa apenas as bibliotecas padrão, compila Go e Rust em uma pasta temporária e testa as três implementações com os mesmos dados. Não usa rede, banco, containers ou serviços externos. Caminhos alternativos de ferramentas: variáveis GO e RUSTC. Para rodar separadamente:

```sh
python3 -B oracle.py < feed.txt
go run push.go < feed.txt
rustc --edition=2021 hybrid.rs -o feed-hybrid
./feed-hybrid < feed.txt
python3 -B microcasos.py
```

## Feed: o mesmo contrato em três caminhos

- **Python:** oráculo simples. Filtra todos os posts a cada consulta, ordena e pega os primeiros k. É referência de comportamento, não arquitetura para escalar.
- **Go:** materializa a distribuição antecipadamente para todos os seguidores dos autores. A leitura consulta a caixa local.
- **Rust:** pré-distribui apenas para autores de baixo alcance. A partir de três seguidores externos, guarda os posts públicos uma vez por autor em um índice de leitura. Ao abrir a caixa, mescla as duas fontes. Três é um limiar didático para exercitar ambos os caminhos.

A comparação é de **algoritmos**, não das qualidades das linguagens. Em produção o limiar vem da relação entre leitores ativos e publicações, do custo de filas e das metas de frescor. O laboratório ordena todos os candidatos; um sistema maior pode manter fontes ordenadas e mesclar só o necessário. Sem medir candidatos, distribuição das consultas e cache não há economia de produção demonstrada.

### Formato da massa

Tokens ASCII separados por espaço. IDs não podem conter vírgula ou barra vertical. Timestamps inteiros não negativos de até 2⁶³−1; k de 0 a 2³¹−1.

```text
F seguidor autor
P id autor timestamp public|private
Q leitor k
```

A massa é uma fotografia: relações e posts são carregados antes de atender consultas. O autor vê seus próprios posts. Seguidores veem só os posts públicos dos autores que seguem. Público aqui significa **elegível para o feed de seguidores**, não que apareça automaticamente no feed de todo mundo. Reentregas idênticas contam uma vez; conteúdo divergente com o mesmo ID é rejeitado. Ordenação por timestamp decrescente e, em empate, por ID crescente. Saída: leitor|id1,id2,...

Em produção, aplique autorização também na entrega da resposta, inclusive em caixas pré-materializadas. Bloqueio, remoção de posts, revogação, invalidação e durabilidade ficam fora deste exemplo.

### O que foi verificado

Na massa fixa, Ana recebe p5,p4,p1,p2; Bia recebe p4,p1,p2,p6; k=0 retorna caixa vazia. p3 é privado de pop: não aparece para seguidores. Go e Rust coincidiram com o oráculo em **101 massas e 3.207 consultas**; as três versões rejeitaram IDs incompatíveis.

Com FEED_STATS=1, Go e Rust mostram os contadores no stderr sem alterar a saída dos feeds. No exemplo fixo, Go faz 10 inserções de referências nas caixas dos seguidores. Rust faz 4 e indexa 2 posts no caminho pull. O contador exclui caixas dos autores. Uma entrada no índice não é uma leitura de produção; isso não mede tempo, bytes ou rede.

## Três exercícios menores

Também em Python, microcasos.py roda exemplos reduzidos para isolar uma regra de correção por caso:

1. **URL:** repetir a mesma associação é aceito. Trocar o destino de um alias já ocupado é rejeitado. Em produção, imponha a unicidade no armazenamento; a validação de URL aqui é mínima, não uma política completa de segurança.
2. **Chat:** página depois do cursor 1 retorna 2; a próxima, depois de 2, retorna 3. Em produção, persista os envios, deduplique reentregas e não confie na ordem de chegada de pacotes ao cliente.
3. **Corridas:** duas solicitações seriais competem pelo mesmo motorista; a primeira vence e a segunda não sobrescreve. Em produção, concorrência exige uma operação condicional no estado autoritativo e o fluxo pode depender do aceite do motorista. Posições temporárias e histórico pessoal exigem políticas de retenção distintas.

Uma estimativa ajuda a escolher **onde** pagar pelo trabalho. A regra de correção diz **o que não pode mudar** quando o trabalho muda de lugar.
