# Segurança em escala: quem pode ver esta reserva?

## Entrar no app não dá permissão para ver todas as reservas

Alice comprou um ingresso. Bruno também está autenticado, mas a reserva dela não pertence a ele. A API precisa responder a duas perguntas separadas: quem está fazendo a requisição e o que essa pessoa pode ver ou alterar? No episódio 9 de System Design em 5 minutos, vamos usar a API de ingressos para aplicar essas regras e testá-las em Python, Go e Rust.

## 1. Comece pelo que você precisa proteger

Na API de ingressos, os dados incluem identidade do cliente, reserva, informação de pagamento e acesso administrativo. Trace as fronteiras: navegador, gateway, serviços, banco, operadores e terceiros. Para cada fronteira, anote quem chama, o que pode fazer, onde a permissão é verificada e como você saberia se algo saiu do esperado. No sistema de vendas, devolver a reserva errada é um incidente mesmo se o gráfico de erros HTTP estiver perfeito.

## 2. Autenticação é identidade. Autorização é escopo e contexto.

Em produção, deixe o login com um provedor confiável. OpenID Connect acrescenta identidade sobre o OAuth 2.0; o access token é destinado à API, não confunda com o ID token do cliente. Para apps web ou mobile, use um fluxo suportado pelo provedor, como Authorization Code com PKCE. Use bibliotecas mantidas. Se o access token for JWT, verifique assinatura com chaves confiáveis, algoritmo permitido, emissor, audiência e validade antes de confiar nas afirmações do token. Se for opaco, use a validação suportada pelo emissor. JWT assinado não esconde seu conteúdo.

Para contas administrativas, habilite MFA e prefira opções resistentes a phishing, como passkeys, quando o provedor oferecer. Se você precisar armazenar senhas, use uma implementação mantida de Argon2id com salt aleatório por senha e parâmetros recomendados; não guarde senha em texto puro nem use um hash rápido genérico.

Depois de identificar o principal, confira a ação e a relação com o objeto. Um papel como “atendimento” pode conceder um conjunto de ações (RBAC); atributos ou relações como organização, turno ou titularidade restringem em quais registros elas valem. Negue por padrão e verifique no backend em cada operação relevante. O gateway pode rejeitar credenciais inválidas cedo, mas ele não substitui o serviço que sabe quem é dono da reserva.

No banco, limite a consulta pelo principal e pelo tenant quando esse for o modelo do produto. Conceitualmente: procurar pela reserva **e** pelo titular no mesmo recorte de dados. Use parâmetros do driver; não construa SQL concatenando entrada. Para mutações, mantenha a condição de autorização no mesmo fluxo atômico da gravação quando necessário. Um identificador aleatório não é um controle de acesso.

![Verificação por identidade, permissão e reserva](diagramas/decisao.svg)

## 3. Laboratório: a mesma regra nas três linguagens

Os servidores locais expõem a mesma rota de consulta. Usam identidades sintéticas e tokens fixos de demonstração, aceitos só em loopback. Não são um provedor de identidade, não usam dados reais e não devem ser expostos à rede.

- **200:** identidade válida, permissão de leitura e reserva própria.
- **401:** credencial ausente ou não reconhecida; a API oferece o desafio Bearer.
- **403:** identidade reconhecida, mas sem permissão para a operação; o serviço decide antes de consultar a reserva.
- **404:** nesse produto, a resposta pública é igual para reserva inexistente e reserva fora do acesso do cliente. O objetivo é não divulgar a existência do registro pela resposta; o teste não prova ausência de diferenças de tempo ou de outros canais.

Em endpoints sensíveis, trate cache como parte da autorização. Este exemplo usa `Cache-Control: no-store`. Se um produto precisar cachear dados privados, defina a chave e as regras de invalidação para não compartilhar respostas entre identidades ou permissões. Não reutilize a política de CDN que serve pôsteres públicos para servir ingressos individuais.

## 4. Defesa em camadas para um sistema distribuído

- **Transporte:** TLS protege o tráfego entre os pontos em que está ativo. Se o TLS termina no gateway, avalie também o trecho interno. mTLS pode autenticar ambos os serviços, mas não diz qual cliente final pode acessar uma reserva.
- **Identidade de serviço:** no modelo Zero Trust, não conceda acesso só porque uma chamada veio da rede interna. Use identidade de workload, permissões mínimas e políticas por serviço. O worker que envia e-mails não precisa atualizar a cobrança.
- **Segredos e dados:** use um gerenciador de segredos e credenciais curtas quando possível. Separe ambientes e identidades. Proteja dados armazenados e backups, teste restauração e reduza os campos coletados. Não coloque segredos em imagens, logs ou commits.
- **Abuso e disponibilidade:** rate limits por conta, operação e, quando fizer sentido, origem; filas e limites de concorrência em dependências caras. WAF ajuda na borda, mas não conhece o dono da reserva. Limite a carga antes de ela chegar ao banco.
- **Entrega e operação:** revise mudanças de permissão, atualize bibliotecas, teste regressões no CI, preserve trilhas de auditoria e defina quem pode revogar credenciais ou pausar uma operação. Faça auditoria de decisões sem registrar tokens nem dados de pagamento.

Exemplo de capacidade: com 800 consultas/s, uma verificação remota por requisição gera 800 consultas/s ao provedor; se só 5% das requisições precisassem de consulta remota, seriam 40/s. Isso é uma conta ilustrativa, não um ganho garantido. Validação local de tokens assinados e cache das chaves públicas podem reduzir dependências; a contrapartida é planejar validade curta, rotação e o intervalo aceitável para revogação. Nunca pule autorização para economizar uma chamada.

![Defesa em camadas](diagramas/camadas.svg)

## 5. Como eu aplicaria isso fora do laboratório

Numa plataforma ao estilo streaming, trailers públicos podem passar pela CDN; o direito aos conteúdos da assinatura deve ser verificado antes de emitir um acesso de duração limitada. Num serviço de viagens, motorista e passageiro podem ter visões diferentes da mesma corrida e vê-las apenas nas fases apropriadas. São exercícios de arquitetura, não descrições da infraestrutura de Netflix ou Uber.

No plantão, eu acompanharia aumentos de 401 e 403 por rota e versão, sem pôr tokens ou IDs pessoais em métricas. Se o volume mudar depois de um deploy, confira primeiro o que mudou no emissor, nas chaves ou nas regras. Observe também operações administrativas e alterações de permissão fora do fluxo normal. Tenha um procedimento testado para revogar acessos e comunicar um incidente.

## Conclusão: dê ao serviço apenas o acesso necessário

Na API de ingressos, eu deixaria o provedor cuidar da identidade, o gateway filtrar tráfego e o backend aplicar a decisão final sobre a reserva. O teste mais importante não é só confirmar que a dona consegue ver o ingresso. É confirmar que cada caso não permitido continua fechado quando o código muda.

**Resultado verificado:** nove cenários passaram em cada linguagem, somando 27 chamadas HTTP locais. Validei status e corpo JSON, o desafio Bearer nos 401 e o cabeçalho no-store. Nas três versões, a reserva alheia teve a mesma resposta pública que uma reserva inexistente.
```bash
cd episodios/09-security/lab
python3 check.py  # requer Python, Go e Rust/Cargo
```

[Código, roteiro e diagramas no GitHub](https://github.com/vanedaltro/system-design-tuts/tree/main/episodios/09-security) · [OWASP: Authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) · [OWASP: Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) · [RFC 9700: práticas para OAuth 2.0](https://www.rfc-editor.org/rfc/rfc9700.html) · [NIST: Zero Trust](https://csrc.nist.gov/pubs/sp/800/207/final) · [AWS Well-Architected: Security](https://docs.aws.amazon.com/wellarchitected/latest/security-pillar/welcome.html)

