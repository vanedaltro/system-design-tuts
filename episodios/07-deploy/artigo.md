# Deploy em 5 minutos: Docker, Kubernetes e CI/CD sem tirar a API do ar

## O deploy que eu gostaria de ver antes de abrir a venda

O show começa a vender às 10h. Às 9h55, uma versão nova da API sobe, mas ainda não consegue atender. O que deveria acontecer com quem está tentando comprar? O tráfego precisa continuar na versão anterior enquanto a nova não estiver pronta. O episódio 7 de System Design em 5 minutos mostra como preparar esse caminho, do commit até o rollback.

## 1. Imagem, container e Docker Compose

Uma imagem empacota a aplicação, suas dependências e o comando de inicialização. O container é uma instância em execução dessa imagem. Um Dockerfile pode ter uma etapa com as ferramentas de build e outra contendo só o necessário para rodar. No nosso exemplo, a interface HTTP é a mesma para Python/FastAPI, Go/Huma e Rust/Axum: `GET /healthz` e `GET /v1/seats/12`.

Docker Compose descreve os serviços, as portas e a rede que eles usam numa máquina. É um bom primeiro passo para subir os três backends e comparar respostas. Um volume pode manter dados fora do filesystem descartável do container. Não hospede três cópias independentes do estoque dentro dos três containers: pedidos reais precisam de uma fonte de verdade compartilhada e de uma operação atômica para reservar.

Em produção, guarde configuração fora da imagem e injete credenciais por um mecanismo apropriado. Evite usar uma tag mutável como referência de deploy. Teste um artefato, identifique-o pelo digest e promova o mesmo artefato entre ambientes.

## 2. O papel do Kubernetes

- **Pod:** unidade que o Kubernetes agenda. Trate seu endereço e seu filesystem local como descartáveis.
- **Deployment:** mantém o número desejado de réplicas e coordena mudanças de versão.
- **Service:** oferece um endereço estável para os clientes e normalmente encaminha novas conexões aos endpoints prontos.
- **Ingress ou Gateway:** pode encaminhar tráfego externo para Services. O recurso depende de um controller compatível.

O control plane mantém o estado desejado e decide onde novos Pods podem rodar. Os worker nodes executam os Pods. O HPA pode pedir mais réplicas a partir de métricas, enquanto um autoscaler de nós, se instalado, pode adicionar capacidade para Pods que não cabem. Nem um nem outro aumenta a capacidade do banco por mágica.

As probes respondem a perguntas diferentes: startup, “já inicializou?”; readiness, “pode receber tráfego agora?”; liveness, “travou e precisa reiniciar?”. Uma falha de readiness normalmente retira o Pod dos endpoints prontos, sem reiniciar o processo. Uma liveness que depende do banco pode transformar uma indisponibilidade de banco em uma tempestade de reinícios.

## 3. O que acontece num rolling update

Comece com dois Pods prontos da versão A. Com `maxSurge: 1` e `maxUnavailable: 0`, o Deployment pode criar um Pod novo acima do total desejado e, durante o rollout, aguarda capacidade disponível antes de reduzir a versão anterior. Se não houver CPU ou memória para o Pod a mais, a mudança pode ficar parada. Isso não garante zero falhas: conexões em curso, dependências e a propagação de endpoints precisam ser consideradas.

O laboratório inclui a mudança que dá certo e uma que falha de propósito: apontar a readiness da versão nova para uma rota inexistente. O Pod pode estar `Running` e ainda assim não estar `Ready`. O cliente de teste chama o DNS do Service de dentro do cluster. Isso importa: `kubectl port-forward service/...` escolhe um Pod e não demonstra a troca de endpoints durante o rollout.

```bash
cd episodios/07-deploy/lab
docker compose up --build -d
python3 smoke.py
docker compose down

# Em máquina com Docker, kind e kubectl:
bash demo.sh rust
```

Troque `rust` por `python` ou `go` para repetir o roteiro. O exemplo de pipeline no GitHub é opcional: o arquivo serve como referência e não é executado por este repositório.

Quando a promoção não progride, confira os eventos, o estado dos Pods e os EndpointSlices antes de mudar o código. Uma condição de falta de progresso no Deployment é um sinal, não um rollback automático. O exercício volta para a revisão anterior. Esse rollback troca o template de Pods; ele não desfaz migrations nem recupera dados.

![Readiness exclui o Pod novo dos endpoints prontos](diagramas/rollout.svg)

## 4. CI/CD: o que automatizar, em que ordem

- **CI:** rode lint e testes; construa as imagens e cheque se os três serviços implementam o mesmo contrato HTTP, inclusive o `404` para assento inexistente.
- **Entrega:** publique uma imagem identificada pelo commit e registre o digest. Valide o manifesto e promova o artefato para um ambiente de teste.
- **Deploy:** espere o rollout, faça smoke tests pelo Service e observe taxa de erro, latência e saturação. Em produção, um canary com tráfego limitado e critérios explícitos reduz a exposição inicial. Um rolling update comum, sozinho, não controla porcentagens de tráfego.
- **Recuperação:** escolha quando pausar, reverter a imagem ou corrigir para frente. Use migrations compatíveis entre duas versões durante a transição: primeiro acrescente o novo formato, migre os dados e só remova o antigo depois da janela de rollback.

Em GitOps, o Git descreve a versão que deve estar no cluster; um reconciliador como Argo CD compara esse estado com o ambiente e sincroniza conforme a política configurada. Blue-green prepara uma segunda versão em paralelo e troca o destino do tráfego; custa capacidade extra e segue exigindo compatibilidade de dados. Canary expõe primeiro uma parte pequena do tráfego. Feature flags separam instalar o código de liberar a funcionalidade, útil para abrir a venda no horário sem publicar uma imagem naquele minuto.

Continuous delivery deixa um artefato aprovado pronto para promoção; continuous deployment automatiza a ida a produção quando os critérios passam. Uma automação de CI não precisa ter credenciais de produção para testar o código.

![Do commit ao smoke test pelo Service](diagramas/pipeline.svg)

## 5. Quando cada opção vale a pena?

Para uma API ou poucas dependências numa máquina, eu começaria com Compose ou uma plataforma gerenciada, desde que o risco de falha da máquina seja aceitável. Kubernetes faz mais sentido quando várias equipes ou serviços precisam de rollouts e operação padronizados e já existe capacidade para manter o cluster. O número de usuários, sozinho, não decide.

Exemplo de dimensionamento: se cada réplica sustenta 200 RPS dentro do seu objetivo de latência, três réplicas dão 600 RPS nominais. Perdendo uma, restam 400 RPS, insuficientes para um pico de 500 RPS. Quatro manteriam 600 RPS após perder uma, se banco e rede também comportarem esse pico. É uma hipótese de capacidade, não um benchmark nem garantia de disponibilidade.

Em um sistema ao estilo Uber, clientes repetem chamadas durante falhas ou deploys, então as operações de escrita precisam lidar com repetições. Em um streaming ao estilo Netflix ou YouTube, o rollout do catálogo e a entrega de mídia por cache/CDN têm riscos distintos. São exercícios de arquitetura, não afirmações sobre a infraestrutura atual dessas empresas.

Limite do laboratório: o roteiro de Compose e Kubernetes é reproduzível em uma máquina com as ferramentas indicadas. O rolling update e o rollback foram preparados, mas não executados em um cluster nesta revisão. Não há medição de disponibilidade ou latência do rollout.

## Conclusão: passar no build não encerra o deploy

Você precisa saber se a versão nova consegue receber tráfego, quem atende enquanto ela não está pronta e se a versão anterior ainda funciona com os dados de hoje. Comece pelo contrato da API, teste pelo mesmo endereço que o cliente usa e documente o caminho de volta.

[Código, diagramas e laboratório no GitHub](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/07-deploy) · [Docker Compose](https://docs.docker.com/compose/) · [Kubernetes: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) · [Kubernetes: Probes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/)

