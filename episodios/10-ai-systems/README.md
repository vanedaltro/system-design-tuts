# Episódio 10 · IA em escala

[Leia o artigo](artigo.md) e veja [o caminho até o primeiro token](figuras/01-inferencia.svg) e [como o prefixo comum é reaproveitado](figuras/02-cache.svg).

O laboratório usa um mini Transformer causal em **Python/NumPy**, um gateway HTTP em **Go** e um cliente de validação e medição em **Rust**. Todos os serviços são locais. O modelo tem pesos sintéticos e as credenciais são fixtures. Não use como serviço público.

```bash
cd lab
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python run.py --test
```

Confira o [README do laboratório](lab/README.md) para interpretar os números. O benchmark mede etapas dentro do worker; não mede TTFT de streaming, concorrência em produção ou GPU.
