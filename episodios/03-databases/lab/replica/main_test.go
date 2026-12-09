package main

import (
	"bytes"
	"testing"
)

func TestReplicaCatchesUp(t *testing.T) {
	s := newSimulation()
	if s.primary != (seat{true, 0}) || s.replica != s.primary {
		t.Fatal("primário e réplica devem começar com o assento disponível")
	}
	s.write(false)
	if s.primary != (seat{false, 1}) || s.replica != (seat{true, 0}) {
		t.Fatalf("leitura logo após gravar: primário=%+v réplica=%+v", s.primary, s.replica)
	}
	s.advance()
	if s.replica != (seat{true, 0}) {
		t.Fatalf("réplica atualizou cedo demais: %+v", s.replica)
	}
	s.advance()
	if s.replica != s.primary || len(s.pending) != 0 {
		t.Fatalf("réplica deveria estar atualizada: %+v", s)
	}
}

func TestWritesRespectTheirOwnTick(t *testing.T) {
	s := newSimulation()
	s.write(false) // v1, programada para o tick 2
	s.advance()
	s.write(true) // v2, programada para o tick 3
	s.advance()
	if s.primary != (seat{true, 2}) || s.replica != (seat{false, 1}) {
		t.Fatalf("no tick 2, somente a primeira mudança deve chegar: %+v", s)
	}
	s.advance()
	if s.replica != (seat{true, 2}) || len(s.pending) != 0 {
		t.Fatalf("no tick 3, as duas mudanças devem ter chegado: %+v", s)
	}
}

func TestDemo(t *testing.T) {
	var got bytes.Buffer
	demo(&got)
	const want = `Assento 12 · atraso fixo de 2 ticks · simulação, não benchmark
tick 0 | antes da gravação | primário: disponível=true (v0) | réplica: disponível=true (v0)
tick 0 | logo após a gravação | primário: disponível=false (v1) | réplica: disponível=true (v0)
tick 1 | réplica ainda atrasada | primário: disponível=false (v1) | réplica: disponível=true (v0)
tick 2 | réplica alcançou o primário | primário: disponível=false (v1) | réplica: disponível=false (v1)
`
	if got.String() != want {
		t.Fatalf("saída inesperada:\n%s", got.String())
	}
}
