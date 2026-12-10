# 13 · System Design na prática: quatro estudos de caso

Comece pelos fluxos, estime o volume e escolha qual regra não pode quebrar. Só depois decida onde entram cache, filas, partitions ou replicação.

[Abra o laboratório em Python, Go e Rust](lab/) para executar os exemplos e conferir a comparação do feed por resultados, não só pelo desenho.

| Caso | Comece pela pergunta | Regra que merece um teste |
| --- | --- | --- |
| URL shortener | Quantos redirects por criação? Quanto tempo os links vivem? | Um código aponta para um único destino; colisão não sobrescreve link. |
| Chat | Quantas mensagens por conversa, quantas conexões simultâneas? | Reentrega não duplica mensagem; reconexão recupera as que faltam. |
| Feed | Quantos seguidores recebem cada post? Quantos realmente abrem o feed? | Mudanças no modo de distribuir não mudam ordem nem visibilidade. |
| Ride sharing | Quantos motoristas enviam posição por segundo? | Dois pedidos não podem fechar uma corrida com o mesmo motorista. |

```mermaid
flowchart LR
  A["Autor comum"] -->|"Push: pré-materializa"| F["Feed do usuário"]
  B["Autor com muitos seguidores"] -->|"Grava uma vez"| S["Posts por autor"]
  F --> M["Merge na leitura"]
  S -->|"Pull: busca ao abrir"| M
  M -->|"Filtra, deduplica, ordena"| T["Top-k"]
```

**O que o feed híbrido troca?** Diminui a amplificação de escrita de autores com muitos seguidores e desloca parte do trabalho para a leitura. Se as aberturas aumentarem muito ou consultarem várias fontes, o merge também custa. Compare picos de escrita, número de candidatos lidos por abertura, latência de leitura e consistência antes de escolher um limiar. As contagens do laboratório são didáticas, não uma medição do X ou de outro serviço real.
