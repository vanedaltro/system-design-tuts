# Episódio 4 · Log particionado e replay em Go

Simulador didático em memória, sem broker e sem dependências externas. Não é um benchmark nem reproduz o algoritmo de partição, a entrega ou as garantias de um serviço específico.

Da pasta deste laboratório:

```bash
go run main.go
go test -v main.go main_test.go
go vet main.go main_test.go
```

## Como ler a saída

1. A chave é o ID da reserva. Neste simulador, `FNV-1a(chave) % 3` mapeia `RES-12` para p2 e `RES-13` para p0. Com o mesmo número de partições, cada chave volta à mesma partição. A ordem e os offsets são locais a cada partição: em p2, `RES-12` aparece como `criada` no offset 0 e `confirmada` no 1, sem que isso atribua ordem global a p0.
2. Um checkpoint indica o **próximo** offset a ler. Auditoria e notificações leem p2 a partir de 0 e confirmam 2 separadamente. A confirmação muda o checkpoint do grupo, não remove eventos do log.
3. Voltar o checkpoint de **auditoria em p2** a 0 repete os dois eventos ali. Notificações em p2 continua no offset 2, e auditoria em p0 continua no 1. Nenhum desses dois checkpoints é afetado.
4. O mesmo evento pode ser lido mais de uma vez. Neste exemplo, processar é só imprimir. Em um sistema real, confirmar depois de garantir o efeito e projetar efeitos idempotentes ajuda a lidar com repetição. Replay depende de o evento ainda estar retido.

O programa perde o log e os checkpoints ao encerrar. Não simula replicação, retenção por prazo/tamanho, concorrência, rebalanceamento ou garantias de entrega.
