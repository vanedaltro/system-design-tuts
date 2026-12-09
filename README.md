# System Design em 5 minutos

Código e exercícios da série em português.

## 01 · De um servidor a milhões de usuários

[Artigo com vídeo](https://www.linkedin.com/pulse/system-design-em-5-minutos-de-um-servidor-milh%C3%B5es-santos-daltro-rvkje/) · [Post no LinkedIn](https://www.linkedin.com/feed/update/urn:li:ugcPost:7536436532803698688/)

![Caminhos de requisições com load balancer, cache, banco e filas](episodios/01-fundamentos/escala.png)

O exemplo roda em Python 3, sem dependências:

```bash
python3 episodios/01-fundamentos/escala.py
python3 episodios/01-fundamentos/escala.py --usuarios 100000 --intervalo 20
```

O cenário padrão estima 500 RPS de leitura, 50 misses/s no cache e quatro réplicas para tolerar uma falha. O cenário de vídeo, separado, estima 40 Gb/s.

São estimativas didáticas, não benchmarks. Em produção, valide picos, latência, capacidade dos serviços compartilhados e comportamento durante falhas.

[Calculadora](episodios/01-fundamentos/escala.py) · [Fonte do diagrama (Graphviz)](episodios/01-fundamentos/escala.dot)
