# Observabilidade em 5 minutos: o gateway deu 504. E a minha reserva?

## O gateway respondeu 504. A reserva foi feita?

Você aperta “Reservar”, espera e recebe um erro. Aperta de novo ou aguarda? Do outro lado, o gateway estourou o prazo de resposta. Isso não prova que a reserva falhou. O banco pode ter concluído a escrita e a resposta não ter chegado a tempo. No episódio 8 de System Design em 5 minutos, vamos reproduzir o incidente numa API de ingressos, identificar o que aconteceu e verificar a recuperação.

## 1. Observability: três sinais, três perguntas

- **Métricas:** mostram tamanho e tendência do problema. Quantas requisições estão falhando? O p95 subiu? A fila ou o pool de conexões está cheio? Comece pelos quatro sinais: latência, tráfego, erros e saturação.
- **Logs:** registram eventos específicos. Qual tentativa recebeu 504? O backend confirmou a transação? Use JSON com horário, serviço, rota, status, duração e identificadores de correlação. Não registre credenciais, corpos de requisição nem chaves de idempotência brutas.
- **Traces:** conectam as etapas de uma requisição. Um span é um trecho do trabalho, como chamar o backend ou gravar no banco. Propague o contexto entre componentes. Dois retries podem ter tentativas diferentes para a mesma operação; o identificador da tentativa e a chave da intenção resolvem problemas distintos.

OpenTelemetry padroniza instrumentação, propagação e exportação. O OpenTelemetry Collector pode receber, processar e encaminhar a telemetria a destinos diferentes. Um arranjo possível é Prometheus para métricas, Grafana para painéis, Loki para logs e Tempo para traces. Neste laboratório, a correlação é local; ele não instala uma plataforma completa de telemetria.

![Métricas, logs e traces](diagramas/sinais.svg)

## 2. O laboratório: uma escrita real e uma resposta atrasada

O cliente Rust fala com o gateway Go. O backend Python grava em SQLite. Um sinal explícito do teste segura a primeira resposta depois do commit, sem depender de adivinhar o instante da falha com um sleep. A requisição passa pelo mesmo gateway na primeira tentativa e no retry.

O gateway devolve 504 porque não recebeu a resposta a tempo. O teste então inspeciona o banco antes de qualquer retry. Com a mesma chave e intenção, o cliente deve receber o 201 original, com Location e corpo preservados. Alterar a chave mantendo o assento ocupado é o controle: deve retornar 409. A tabela precisa continuar com uma reserva. Essa contagem, sozinha, não comprova idempotência: a restrição de assento pode impedir duplicação mesmo que a resposta correta não tenha sido recuperada.

Em produção, guarde a resposta reaproveitável e a mudança de estado na mesma transação quando possível. Defina o escopo e a validade da chave e rejeite a mesma chave com outro conteúdo. Para falhas transitórias, limite retries, reaproveite a chave, use backoff com jitter e respeite um prazo total. Se a ação não puder ser repetida com segurança, ofereça consulta de estado em vez de mandar o cliente tentar qualquer POST de novo.

![Sequência do 504 e resposta recuperada](diagramas/timeout.svg)

## 3. De um erro isolado ao impacto para o cliente

**SLI** é o indicador medido, por exemplo a proporção de tentativas válidas que receberam uma resposta correta no prazo. **SLO** é o alvo interno, por exemplo 99,9% em 30 dias. **SLA** é um compromisso de serviço acordado, que pode ter consequências contratuais. Modele a jornada: um 409 por assento genuinamente vendido pode ser uma resposta correta; um 504 na confirmação conta como falha mesmo se a escrita acabou ocorrendo. Se também medir a intenção final após retry, publique o indicador à parte: ele não apaga o timeout inicial.

Com 1 milhão de tentativas elegíveis e SLO de 99,9%, o orçamento é de 1.000 tentativas ruins. Se 40 de 10.000 falharem numa janela, a taxa nessa janela será 0,4%, quatro vezes os 0,1% tolerados pelo SLO. Isso é burn rate de 4×, não a porcentagem total já consumida do orçamento mensal. Se o indicador for tempo disponível em vez de requisições, 99,9% em 30 dias deixa 43,2 minutos; são duas unidades diferentes. Combine janelas curtas e longas para detectar incidentes depressa sem acordar alguém a cada pico breve.

Conte erros por rota normalizada e classe de resposta. Para latência use histogramas, incluindo a experiência no gateway; p95 significa que cerca de 95% da amostra ficou no limite indicado ou abaixo. Não faça média de p95 de máquinas diferentes. IDs únicos entram em logs ou traces, não como labels em métricas. Alerte quando alguém precisar tomar uma ação, não só porque um gráfico mudou.

## 4. O sistema pode estar lento mesmo com o tráfego estável

Imagine 500 leituras/s, uma consulta ao banco por cache miss e capacidade do banco de 120 consultas/s. Com 90% de hits, chegam 50 consultas/s ao banco. Se o cache esfriar e todas as leituras virarem misses, chegam 500 consultas/s. O tráfego de entrada não mudou; a demanda no banco ficou 10 vezes maior. Os números são hipóteses, não medições.

A primeira resposta é proteger a dependência: limite concorrência, corte trabalho não essencial e devolva um erro claro se for necessário. Para um catálogo que tolera atraso, servir dados antigos temporariamente pode ajudar. A disponibilidade de um assento no momento da compra não deve depender de um valor antigo no cache. Um circuit breaker ajuda a não insistir numa dependência doente; não corrige dados, e retries sem controle podem piorar a fila.

## 5. Um roteiro de incidente que cabe no plantão

- Confirme o sintoma da perspectiva do cliente. Houve mais timeouts em uma rota? Afeta só uma região ou versão?
- Compare tráfego, latência, erros e saturação. Correlacione uma tentativa que falhou com o backend e o banco. Diferencie escrever, responder e notificar.
- Mitigue primeiro. Pause um deploy, reduza carga ou desative uma função não crítica, conforme a evidência. Observe se o SLI melhora depois da mudança.
- Depois anote a linha do tempo, o que agravou o incidente e ações com responsáveis. Um postmortem sem caça a culpados pode resultar num alerta melhor, num teste de regressão ou num limite de concorrência.

Num incidente maior, separe coordenação, execução técnica e comunicação. Para um exercício de chaos engineering, declare primeiro o comportamento esperado, injete uma falha pequena num ambiente isolado, defina um critério de interrupção e restaure o estado inicial. Aqui a falha é uma resposta atrasada no laboratório, sem tocar em clientes reais.

## Conclusão: uma resposta atrasada não desfaz uma transação

Em uma API de ingressos, teste não só o caminho feliz, mas também o intervalo entre o commit e o envio da resposta. Use métricas para identificar quantas pessoas sentiram a falha e sinais correlacionados para explicar uma tentativa específica. O laboratório é local, com dados sintéticos; ele não prova entrega exatamente uma vez, segurança de múltiplas regiões nem capacidade de produção.

**Resultado verificado:** o SQLite já tinha uma reserva quando o gateway retornou 504. O retry recuperou 201 com os mesmos bytes e Location. Uma terceira tentativa, com chave nova para o mesmo assento, recebeu 409. As três tentativas tiveram IDs distintos e o banco terminou com uma única reserva.
```bash
cd episodios/08-observability/lab
python3 run.py --test  # requer Python, Go e Rust/Cargo
```

[Código, roteiro e diagramas no GitHub](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/08-observability) · [Google SRE: alertas baseados em SLO](https://sre.google/workbook/alerting-on-slos/) · [OpenTelemetry: sinais](https://opentelemetry.io/docs/concepts/signals/) · [RFC 9110: Gateway Timeout](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.6.5) · [AWS: retries idempotentes](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)

