# System Design em 5 minutos

Código e exercícios da série em português, com exemplos em Python, Go e Rust.

## 01 · De um servidor a milhões de usuários

[Artigo com vídeo](https://www.linkedin.com/pulse/system-design-em-5-minutos-de-um-servidor-milh%C3%B5es-santos-daltro-rvkje/) · [Post no LinkedIn](https://www.linkedin.com/feed/update/urn:li:ugcPost:7536436532803698688/)

![Caminhos de requisições com load balancer, cache, banco e filas](episodios/01-fundamentos/escala.png)

A mesma calculadora, com os mesmos parâmetros e sem dependências externas, em três linguagens. Rode da raiz do repositório com Python 3, Go ou o compilador Rust instalado:

```bash
python3 episodios/01-fundamentos/escala.py
go run episodios/01-fundamentos/go/main.go
rustc --edition=2021 episodios/01-fundamentos/rust/main.rs -o /tmp/escala-rust
/tmp/escala-rust
```

Experimente acrescentar `--usuarios 100000 --intervalo 20` ao comando que executa a calculadora. A demanda média sobe de 500 para 5.000 RPS; com as demais hipóteses fixas, entram 500 misses/s no cálculo.

O cálculo é o mesmo nas três versões:

- RPS de leitura: usuários ativos ÷ segundos entre leituras.
- Misses por segundo: RPS × (1 − hit rate).
- Réplicas nominais: arredondar para cima RPS ÷ capacidade de uma réplica, depois somar a margem para falhas.
- Tráfego de vídeo em Gb/s: espectadores simultâneos × Mb/s por espectador ÷ 1.000.

Para comparar as três versões automaticamente (requer os três toolchains):

```bash
python3 episodios/01-fundamentos/test_paridade.py
```

O cenário padrão estima 500 RPS de leitura, 50 misses/s no cache e quatro réplicas para tolerar uma falha. O cenário de vídeo, separado, estima 40 Gb/s.

São estimativas didáticas, não benchmarks. Em produção, valide picos, latência, capacidade dos serviços compartilhados e comportamento durante falhas.

[Python](episodios/01-fundamentos/escala.py) · [Go](episodios/01-fundamentos/go/main.go) · [Rust](episodios/01-fundamentos/rust/main.rs) · [Fonte do diagrama (Graphviz)](episodios/01-fundamentos/escala.dot)

## 02 · O mesmo backend em Python, Go e Rust

[Artigo, diagramas e laboratório](episodios/02-backends/) com FastAPI, Huma, Axum, Docker Compose e Kubernetes.

## 03 · Bancos de dados em 5 minutos

[Artigo, diagramas e laboratório](episodios/03-databases/): corrida de reserva, índice e simulações de atraso de réplica em Go e Rust.

## 04 · Eventos em 5 minutos

[Artigo, diagramas e laboratórios](episodios/04-events/) sobre Kafka, Kinesis, RabbitMQ e transactional outbox.

## 05 · APIs e gateways em 5 minutos

[Artigo, diagramas e laboratório](episodios/05-apis/) com idempotência no backend Python, gateway Go, cliente Rust e IDs de 64 bits em JSON.

## 06 · Sharding, Partitioning, Clustering e Replication

[Artigo, diagramas e laboratório](episodios/06-sharding/): duas chaves de shard para o mesmo sistema de ingressos em Python, Go e Rust.

## 07 · Docker, Kubernetes e CI/CD

[Artigo, diagramas e laboratório](episodios/07-deploy/): Python, Go e Rust com Compose e um roteiro de rollout e rollback no Kubernetes.

## 08 · Observabilidade e confiabilidade

[Artigo, diagramas e laboratório](episodios/08-observability/): 504 após commit no SQLite, com Python, Go e Rust.

## 09 · Segurança em escala

[Artigo, diagramas e laboratório](episodios/09-security/): autorização por reserva em Python, Go e Rust.

## 10 · IA em escala

[Artigo, diagramas e laboratório](episodios/10-ai-systems/): prefix cache no mini Transformer, gateway Go e benchmark Rust.

## 11 · Tempo real em 5 minutos

[Artigo, diagramas e laboratório](episodios/11-realtime/): contador em tempo real com SSE, replay e snapshot em Python, Go e Rust.

## 12 · Storage and Media em 5 minutos

[Guia e laboratório](episodios/12-storage-media/): do upload direto ao playback de um teaser, com validação e processamento em Python, Go e Rust.

## 13 · System Design na prática

[Guia e laboratório](episodios/13-case-studies/): quatro casos, estimativas de capacidade e um feed com push e pull em Python, Go e Rust.
