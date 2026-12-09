// Simulação de consistência eventual. Ticks são passos lógicos, não tempo real.
package main

import (
	"fmt"
	"io"
	"os"
)

const lagTicks = 2

type seat struct {
	available bool
	version   int
}

type change struct {
	applyAt int
	value   seat
}

type simulation struct {
	tick    int
	primary seat
	replica seat
	pending []change // atualizações em ordem de gravação
}

func newSimulation() *simulation {
	initial := seat{available: true}
	return &simulation{primary: initial, replica: initial}
}

func (s *simulation) write(available bool) {
	s.primary = seat{available: available, version: s.primary.version + 1}
	s.pending = append(s.pending, change{s.tick + lagTicks, s.primary})
}

func (s *simulation) advance() {
	s.tick++
	for len(s.pending) > 0 && s.pending[0].applyAt <= s.tick {
		s.replica = s.pending[0].value
		s.pending = s.pending[1:]
	}
}

func (s *simulation) report(w io.Writer, moment string) {
	fmt.Fprintf(w, "tick %d | %s | primário: disponível=%t (v%d) | réplica: disponível=%t (v%d)\n",
		s.tick, moment, s.primary.available, s.primary.version, s.replica.available, s.replica.version)
}

func demo(w io.Writer) {
	s := newSimulation()
	fmt.Fprintln(w, "Assento 12 · atraso fixo de 2 ticks · simulação, não benchmark")
	s.report(w, "antes da gravação")
	s.write(false)
	s.report(w, "logo após a gravação")
	s.advance()
	s.report(w, "réplica ainda atrasada")
	s.advance()
	s.report(w, "réplica alcançou o primário")
}

func main() {
	demo(os.Stdout)
}
