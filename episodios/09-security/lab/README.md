# Episódio 9 · Autorização por objeto

Três APIs didáticas ouvem somente em `127.0.0.1`: Python (biblioteca
padrão), Go (biblioteca padrão) e Rust (Axum/Tokio). Nenhum serviço de
identidade, dado real ou host externo é usado. Os tokens são strings
públicas e predefinidas **só para o laboratório**. Isto não implementa
OAuth, emissão ou validação de tokens de produção. Não exponha o serviço.

```bash
python3 check.py
```

O verificador precisa de Python 3, Go 1.22+ e Rust/Cargo. Compila os
binários em área temporária, inicia os serviços em portas efêmeras no
loopback e repete a mesma matriz HTTP nas três linguagens. `GO` e
`CARGO` podem apontar para os executáveis locais.

Para inspecionar uma API, rode de um terminal separado:

```bash
python3 python/main.py
go run go/main.go
cargo run --locked --manifest-path rust/Cargo.toml
```

As portas padrão são 8201, 8202 e 8203. Exemplo na implementação Python:

```bash
curl -i http://127.0.0.1:8201/v1/reservations/r-1
curl -i -H 'Authorization: Bearer lab-alice-read' http://127.0.0.1:8201/v1/reservations/r-1
```

## Política defensiva

Primeiro autentica; sem credencial conhecida e única, `401` com challenge
`WWW-Authenticate: Bearer`. Depois exige a única permissão que a rota
reconhece, `reservation:read`. Sem ela ou com permissão desconhecida, `403`
**antes de consultar a reserva**. Por fim, recupera a reserva e confere a
propriedade com a identidade autenticada. Recurso ausente e recurso de
outro dono devolvem o mesmo `404` genérico. Respostas da rota têm
`Cache-Control: no-store`. O cabeçalho de autorização não vai aos logs.

| Caso | HTTP |
| --- | ---: |
| Sem token, com token não reconhecido ou dois cabeçalhos de autorização | 401 |
| Alice, leitura permitida, objeto de Alice | 200 |
| Bob com leitura, objeto de Alice ou inexistente | 404 |
| Alice sem leitura, objeto existente ou inexistente | 403 |
| Alice com permissão desconhecida | 403 |

O `404` uniforme reduz o que a resposta revela; não prova ausência de
diferenças de tempo ou de outros canais. Em produção, use um provedor de
identidade e bibliotecas consolidadas, TLS e política consistente em cada
operação que recebe identificadores de objetos, inclusive escrita.

Leituras: [RFC 6750, cabeçalhos Bearer e erros](https://www.rfc-editor.org/rfc/rfc6750#section-3),
[RFC 9110, semântica HTTP](https://www.rfc-editor.org/rfc/rfc9110.html#name-status-codes)
e [OWASP API1:2023, autorização por objeto](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/).
