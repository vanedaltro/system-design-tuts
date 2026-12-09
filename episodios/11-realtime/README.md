# Episódio 11 · Tempo real em 5 minutos

[Veja o artigo](artigo.md), o [diagrama do fluxo](figuras/01-fluxo.svg) e o [diagrama de retomada](figuras/02-retomada.svg).

O laboratório compara dois caminhos de recuperação do contador da bilheteria. Se o histórico estiver retido, o cliente pede os eventos seguintes. Se o cursor expirou, busca um snapshot coerente e continua a partir dele. Os serviços e dados de teste são locais e sintéticos.

Veja o [roteiro do laboratório](lab/README.md) para rodar em Python, Go e Rust. O experimento verifica consistência e reconexão por HTTP; não é benchmark de concorrência nem de latência de produção.
