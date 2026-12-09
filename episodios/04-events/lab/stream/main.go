// Modelo didático de log particionado em memória. Não emula um broker.
package main

import (
	"fmt"
	"hash/fnv"
	"io"
	"os"
)

const numPartitions = 3

type record struct {
	partition, offset int
	key, value        string
}

type stream struct {
	log         [numPartitions][]record
	checkpoints map[string][numPartitions]int // próximo offset de cada grupo por partição
}

func newStream() *stream {
	return &stream{checkpoints: make(map[string][numPartitions]int)}
}

func partitionOf(key string) int {
	h := fnv.New32a()
	_, _ = h.Write([]byte(key))
	return int(h.Sum32() % numPartitions)
}

func (s *stream) append(key, value string) record {
	p := partitionOf(key)
	event := record{partition: p, offset: len(s.log[p]), key: key, value: value}
	s.log[p] = append(s.log[p], event)
	return event
}

// Ler não confirma processamento nem apaga os eventos.
func (s *stream) read(group string, partition int) []record {
	offset := s.checkpoints[group][partition]
	return append([]record(nil), s.log[partition][offset:]...)
}

func (s *stream) commit(group string, partition, next int) error {
	if partition < 0 || partition >= numPartitions || next < s.checkpoints[group][partition] {
		return fmt.Errorf("commit não pode retroceder nem usar partição inexistente")
	}
	return s.reset(group, partition, next)
}

// Reset permite retroceder deliberadamente, só neste grupo e partição.
func (s *stream) reset(group string, partition, next int) error {
	if partition < 0 || partition >= numPartitions || next < 0 || next > len(s.log[partition]) {
		return fmt.Errorf("checkpoint fora do intervalo do log")
	}
	offsets := s.checkpoints[group]
	offsets[partition] = next
	s.checkpoints[group] = offsets
	return nil
}

func consume(w io.Writer, s *stream, group string, partition int) {
	fmt.Fprintf(w, "%s · p%d · checkpoint antes=%d\n", group, partition, s.checkpoints[group][partition])
	events := s.read(group, partition)
	if len(events) == 0 {
		fmt.Fprintln(w, "  sem evento novo")
		return
	}
	for _, e := range events {
		fmt.Fprintf(w, "  offset=%d chave=%s evento=%s\n", e.offset, e.key, e.value)
	}
	// Neste exemplo, escrever as linhas representa o processamento.
	last := events[len(events)-1]
	if err := s.commit(group, partition, last.offset+1); err != nil {
		panic(err)
	}
	fmt.Fprintf(w, "  checkpoint após=%d\n", s.checkpoints[group][partition])
}

func demo(w io.Writer) {
	s := newStream()
	fmt.Fprintln(w, "Log particionado em memória · simulação, não benchmark")
	for _, entry := range [][2]string{
		{"RES-12", "criada"},
		{"RES-13", "criada"},
		{"RES-12", "confirmada"},
	} {
		e := s.append(entry[0], entry[1])
		fmt.Fprintf(w, "gravou p%d offset=%d chave=%s evento=%s\n", e.partition, e.offset, e.key, e.value)
	}
	p := partitionOf("RES-12")
	consume(w, s, "notificações", p)
	consume(w, s, "auditoria", p)
	other := partitionOf("RES-13")
	consume(w, s, "auditoria", other)
	fmt.Fprintf(w, "reset: apenas auditoria em p%d volta ao offset 0\n", p)
	if err := s.reset("auditoria", p, 0); err != nil {
		panic(err)
	}
	consume(w, s, "auditoria", p)
	consume(w, s, "notificações", p)
	consume(w, s, "auditoria", other)
}

func main() {
	demo(os.Stdout)
}
