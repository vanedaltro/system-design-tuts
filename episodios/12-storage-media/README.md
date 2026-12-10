# 12 · Storage and Media: do upload ao play

O site de ingressos quer exibir um teaser do espetáculo. O arquivo pode chegar inteiro ao storage e, mesmo assim, ainda não estar pronto para assistir. Este episódio separa **transferência**, **processamento** e **publicação**.

[Abra o laboratório em Python, Go e Rust](lab/) para reproduzir o fluxo, os testes e os limites do exemplo local.

```mermaid
flowchart LR
  C["Cliente"] -->|"1. Inicia upload"| API["API · metadados"]
  API -->|"2. URL temporária"| C
  C -->|"3. Envia o arquivo diretamente"| O["Object storage · original privado"]
  O -->|"4. Sinaliza conclusão"| W["Worker · valida e transcodifica"]
  W -->|"5. Grava playlists e segmentos versionados"| P["Origem de mídia"]
  W -->|"6. Só então marca ready"| API
  P --> CDN["CDN"]
  CDN -->|"7. Entrega os segmentos"| V["Player"]
```

O diagrama mostra a arquitetura de produção. No laboratório, storage e origem rodam em localhost; não há CDN nem assinatura de URLs.

**O que decide quando tocar?** O estado registrado na API. Um evento de upload não é prova de que o arquivo é válido ou de que a playlist e seus segmentos já existem. Em produção, trate eventos repetidos e publicação atômica dos metadados; mantenha arquivos de entrada não validados fora da rota de playback.

**Como estimar capacidade?** Dez mil pessoas assistindo simultaneamente a uma taxa média de 2 Mb/s representam cerca de 20 Gb/s para os espectadores. É uma estimativa de tráfego na borda, não de tráfego na origem. A CDN muda quanto volta à origem; bitrate adaptativo e concentração de acessos mudam a conta. Não existe um número fixo de usuários para introduzir CDN.

**Para levar além do laboratório:** multipart upload e limpeza de uploads abandonados; retries com fila e chave de idempotência; empacotar mais de um bitrate; cachear segmentos em URLs imutáveis e decidir separadamente o TTL do manifesto. Um download parcial com HTTP Range não substitui um protocolo de streaming adaptativo como HLS.

Referências: [presigned URLs no Amazon S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html) · [HTTP Live Streaming (RFC 8216)](https://www.rfc-editor.org/rfc/rfc8216.html).
