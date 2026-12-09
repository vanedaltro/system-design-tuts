# Tempo real em 5 minutos: a conexão caiu. E os ingressos?

A página mostrava oito lugares. A internet caiu. Nesse intervalo alguém reservou um ingresso, outra pessoa cancelou, e a conexão voltou. O indicador deve seguir de onde parou ou baixar tudo de novo? A resposta depende de quanto histórico ainda existe.

Neste episódio 11 de **System Design em 5 minutos**, vamos construir a contagem ao vivo de uma bilheteria e demonstrar a recuperação em Python, Go e Rust. O vídeo original de cinco minutos, com slides em inglês, apresenta o panorama; o laboratório mostra o que precisa funcionar quando a rede falha.

## 1. Defina “tempo real” com uma meta

Aqui, tempo real significa que uma alteração chega rápido o bastante para a interface ser útil. Não é hard real-time, em que perder um prazo pode invalidar a operação. Para a bilheteria, uma meta inicial de produto poderia ser “95% das alterações confirmadas aparecem na tela em até um segundo”. É um exemplo de SLO, não um requisito universal nem um resultado deste laboratório.

A métrica útil vai do **commit da reserva até a atualização da UI**. Separe fila, fan-out, rede e renderização ao investigar atraso. E quando o stream cair, a interface deve mostrar que o número pode estar desatualizado. O carrinho e o checkout continuam usando o backend transacional: se duas pessoas tentam pegar o último lugar, a decisão é no estoque, não na tela.

## 2. Polling, SSE ou WebSocket?

* **Polling:** o cliente pergunta periodicamente. Fácil de implantar, bom para baixa frequência e uma pequena tolerância a atraso. Com 20 mil clientes consultando a cada cinco segundos, são em média 4 mil requisições/s, mesmo sem mudanças. Jitter ajuda a evitar que todas cheguem juntas.
* **Long polling:** o servidor segura a requisição até mudar algo ou até o timeout. Reduz consultas vazias, mas a cada resposta o cliente abre outra requisição. Ainda precisa explicar como retomar sem perder atualizações.
* **SSE (Server-Sent Events):** o servidor envia eventos de texto por uma conexão HTTP. É uma boa escolha quando a maior parte do tráfego vai do servidor para a tela. O navegador com EventSource pode retomar a conexão e enviar o último ID recebido como Last-Event-ID. Isso pede um contrato de replay no servidor; não aparece automaticamente por usar SSE.
* **WebSocket:** mantém um canal de duas vias. Faz sentido para colaboração em que os dois lados enviam mensagens frequentes, como um editor compartilhado. Reconexão, ordenação, permissões e replay continuam sendo responsabilidades da aplicação.

Para o contador, eu usaria **SSE para leitura e HTTP normal para reservar**. Em um exemplo no estilo de um app de corridas, atualizações de posição podem substituir amostras obsoletas, mas a confirmação de uma corrida merece recuperação explícita. É um exercício de arquitetura, não uma descrição do sistema interno do Uber.

![Fluxo da reserva ao contador ao vivo](figuras/01-fluxo.svg)

## 3. Sequência, replay e snapshot

A cada mudança confirmada, publique um evento como “101: um lugar a menos”. A sequência é crescente e contígua **por show** no laboratório. Em produção, faça o evento nascer junto da mudança de estoque, por exemplo com o transactional outbox do episódio 4. Um broker facilita fan-out; a reconexão ainda precisa de histórico persistido ou de um snapshot verificável.

O cliente guarda o último evento aplicado. Se receber o mesmo ID de novo, ignora. Se espera 103 e recebe 104, detecta uma lacuna: não deve aplicar o 104 no escuro. O servidor tenta reenviar tudo após o cursor. Se o histórico expirou, o cliente precisa de um snapshot com a contagem e o cursor do **mesmo ponto no tempo**. O cliente substitui o estado e aplica apenas o que vier depois daquele cursor.

![Retomada por replay ou snapshot](figuras/02-retomada.svg)

Atenção à passagem do histórico para as mensagens novas: se o servidor termina o replay e só então assina uma fonte que publica apenas os eventos futuros, uma alteração pode escapar nesse intervalo. Uma solução é consumir um log durável a partir do próximo offset. Outra é assinar e bufferizar antes do replay, depois deduplicar ao juntar os fluxos. O exemplo local coordena o registro e a espera na fonte de verdade em memória; em produção, o log precisa sobreviver a reinícios. Um ACK da aplicação só prova processamento se o cliente confirmar depois de aplicar o evento. Não dependa de entrega exatamente uma vez: deduplique pelo ID.

## 4. Como escalar sem quebrar a recuperação

Com SSE ou WebSocket, você troca parte das requisições repetidas por conexões abertas. Planeje descritores, memória por cliente, TLS, timeouts de proxy e tempestades de reconexão. Um heartbeat (no SSE, um comentário simples) ajuda a manter a conexão ativa e perceber quedas; não substitui a checagem de sequência.

Faça buffer limitado por cliente. Se o cliente for lento, não deixe sua fila crescer indefinidamente. Para estados substituíveis, compor um snapshot recente pode bastar; para deltas que precisam de ordem, desconecte com retomada planejada. Distribua clientes entre gateways e mantenha a posição de recuperação fora de uma única instância. Se o show lotado virar uma partição quente, separe o fan-out de leitura da ordem de escrita: multiplicar escritores para o mesmo estoque sem coordenação não resolve a reserva.

Para um chat, é comum particionar a sequência por conversa e distribuir eventos entre gateways via pub/sub. Se o celular estiver offline, uma notificação via APNs ou FCM pode avisar que existe mensagem nova; quando o app abrir, o cursor decide o que buscar. Um push não substitui o histórico.

No plantão, eu acompanharia conexões ativas, taxa de reconexão, atraso entre commit e entrega, idade do cursor, volume de snapshots e filas por gateway. Testaria também um proxy real: buffering pode atrasar eventos mesmo que o servidor envie imediatamente. Para contadores privados, valide o acesso ao stream e ao replay; um cursor não concede permissão.

## 5. Laboratório: provoque a queda, depois compare o estado

O Python mantém o estado da bilheteria e o histórico sintético. O Go expõe o stream SSE com flush das mensagens e encaminha as requisições à fonte Python. O Rust fecha a conexão, reconecta com Last-Event-ID, aplica os eventos em ordem e verifica o resultado. Não precisa de framework no navegador para reproduzir o teste pelo terminal.

**Resultado 1: replay.** O show A começa com 10 lugares no cursor 100. O teste abre o stream antes da primeira alteração, recebe 101 e 102 e desconecta com oito lugares. Na volta com Last-Event-ID: 102, recupera 103 a 105. O teste força uma reentrega do 104 e o cliente a ignora. O 106 chega ao vivo: **oito lugares no cursor 106**, sem lacunas nem aplicação dupla.

**Resultado 2: cursor expirado.** No show B, o cursor 100 está longe demais para o histórico de quatro eventos. O stream responde **HTTP 410**. O cliente do laboratório pede um snapshot e recebe o par **105 / sete lugares**. O evento 106 é publicado entre o snapshot e a nova conexão; o replay ainda o recupera, produzindo **106 / oito lugares**. O cliente compara o próprio contador com a fonte de verdade. Um cursor à frente também foi rejeitado com 409. Esses códigos são decisões da nossa API, não exigências do SSE. No navegador, implemente o caminho de recuperação explicitamente: EventSource não baixa esse snapshot por conta própria.

```bash
cd episodios/11-realtime/lab
python3 run.py --test  # requer Go e Rust/Cargo
```

Passaram três testes em Python, dois em Rust, a checagem Go vet e os cenários HTTP entre os três programas. O log é em memória e a desconexão é provocada pelo cliente. Não medimos escala, tempo de entrega por proxy ou recuperação após reiniciar o servidor.

## Conclusão

Escolher SSE ou WebSocket resolve só o transporte. A parte que mantém a tela correta é o contrato: identifique o evento, saiba até onde o cliente aplicou, reenvie o que estiver retido e entregue snapshot coerente quando não der para recuperar. O indicador ajuda a pessoa a decidir; o backend decide se ainda pode vender.

[Código, diagramas e laboratório](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/11-realtime) · [WHATWG: Server-Sent Events e Last-Event-ID](https://html.spec.whatwg.org/multipage/server-sent-events.html) · [RFC 6455: WebSocket](https://www.rfc-editor.org/rfc/rfc6455)
