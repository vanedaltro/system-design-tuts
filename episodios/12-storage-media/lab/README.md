# Episódio 12 · Do upload direto ao vídeo pronto

Um teaser **sintético** de ingressos, sem serviços externos. Python mantém
metadados e estado. O Rust pede o identificador e entrega o MP4 **diretamente**
ao armazenamento Go, separado do canal de controle. O Go também representa
a origem HTTP de mídia. O FFmpeg produz HLS real em disco.

## Rode

Requer Python 3.11+, Go, Rust/Cargo e FFmpeg com `ffprobe` e encoder
`libx264`. Python e Go usam a biblioteca padrão; o cliente Rust usa
`serde_json` travado em `Cargo.lock`.

```bash
python3 run.py --test
```

O runner cria o vídeo de teste, compila os programas em diretório
temporário, usa portas efêmeras em `127.0.0.1` e remove a fixture no fim.
Pode indicar executáveis com `GO` e `CARGO`. Não usa serviços, dados ou
credenciais reais. A primeira compilação Rust pode baixar dependências;
se já estiverem em cache, pode usar `CARGO_NET_OFFLINE=true`.

## Leia o fluxo

1. `POST /v1/media` recebe tamanho e SHA-256, devolve ID e caminho do
   upload. Status inicial: `awaiting_upload`, **sem URL de playback**.
2. `PUT /objects/{id}` envia o MP4 ao Go. O arquivo vira visível por
   inteiro via criação exclusiva no mesmo sistema de arquivos. Tipo
   incorreto retorna 415 e uma tentativa de sobrescrever retorna 409.
3. `POST /v1/media/{id}/complete` recebe só o ID. Sem objeto, retorna
   409. Tamanho e SHA-256 são verificados antes de o FFprobe validar
   a mídia. Um tipo MIME alegado não prova que o vídeo é válido.
   MP4 inválido ou checksum incorreto gera 422, sem playback.
4. O FFmpeg cria uma playlist VOD e segmentos TS. A playlist e todos
   os arquivos referenciados têm de existir; o controle decodifica a
   playlist antes de publicar o diretório de forma atômica.
   Só então o estado muda para `ready` e a API retorna
   `/media/{id}/v1/index.m3u8`. A duplicata durante `processing`
   recebe 202; depois de pronto recebe a mesma resposta 200.
5. O Rust verifica playlist e segmentos pela origem. O Go retorna
   cabeçalhos de cache imutável nos caminhos versionados e aceita
   `Range` para os segmentos. O runner confirma a decodificação
   por HTTP, separada da confirmação interna do empacotador.

A origem indica `Cache-Control: public, max-age=31536000, immutable`
para esse conteúdo sintético e versionado; **não há CDN real**,
nó de borda, teste de cache-hit ou benchmark de custo. A rota de upload
local tampouco é URL pré-assinada ou controle de acesso. Não exponha
esta demo. No produto seriam necessários, entre outros: autorização
do upload, políticas/tamanho e expiração conforme o provedor, chaves
imutáveis, isolamento do processamento, armazenamento/métricas
duráveis, política de retries e suporte a multipart em arquivos grandes.
Uma URL pré-assinada não é automaticamente de uso único.

Referências: [muxer HLS no FFmpeg](https://ffmpeg.org/ffmpeg-formats.html#hls-2),
[URLs pré-assinadas no S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)
e [limites multipart](https://docs.aws.amazon.com/AmazonS3/latest/userguide/qfacts.html).
