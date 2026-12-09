package main

import (
	"bytes"
	"reflect"
	"strings"
	"testing"
)

func fixture() *stream {
	s := newStream()
	s.append("RES-12", "criada")
	s.append("RES-13", "criada")
	s.append("RES-12", "confirmada")
	return s
}

func TestStablePartitionsAndLocalOrder(t *testing.T) {
	s := fixture()
	p, other := partitionOf("RES-12"), partitionOf("RES-13")
	if p != 2 || other != 0 {
		t.Fatalf("mapeamento da amostra mudou: RES-12=p%d RES-13=p%d", p, other)
	}
	if got := s.read("grupo", p); !reflect.DeepEqual(got, []record{
		{p, 0, "RES-12", "criada"}, {p, 1, "RES-12", "confirmada"},
	}) {
		t.Fatalf("ordem ou offset incorretos: %+v", got)
	}
	if got := s.read("grupo", other); len(got) != 1 || got[0].offset != 0 {
		t.Fatalf("a outra partição tem offsets independentes: %+v", got)
	}
}

func TestReadDoesNotCommitOrChangeLog(t *testing.T) {
	s := fixture()
	p := partitionOf("RES-12")
	initial := s.read("grupo", p)
	initial[0].value = "mutação do consumidor"
	again := s.read("grupo", p)
	if len(again) != 2 || again[0].value != "criada" || s.checkpoints["grupo"][p] != 0 {
		t.Fatalf("leitura mudou log ou checkpoint: %+v, %v", again, s.checkpoints)
	}
}

func TestIndependentGroupReplay(t *testing.T) {
	s := fixture()
	p, other := partitionOf("RES-12"), partitionOf("RES-13")
	if err := s.commit("notificações", p, 2); err != nil {
		t.Fatal(err)
	}
	if got := s.read("auditoria", p); len(got) != 2 {
		t.Fatalf("checkpoint de notificações afetou auditoria: %+v", got)
	}
	if err := s.commit("auditoria", p, 2); err != nil {
		t.Fatal(err)
	}
	if err := s.commit("auditoria", other, 1); err != nil {
		t.Fatal(err)
	}
	if err := s.reset("auditoria", p, 0); err != nil {
		t.Fatal(err)
	}
	if len(s.read("auditoria", p)) != 2 || len(s.read("notificações", p)) != 0 ||
		len(s.read("auditoria", other)) != 0 {
		t.Fatalf("replay não ficou restrito ao grupo/partição: %v", s.checkpoints)
	}
}

func TestRejectsInvalidCheckpoints(t *testing.T) {
	s := fixture()
	p := partitionOf("RES-12")
	if err := s.commit("g", p, 2); err != nil {
		t.Fatal(err)
	}
	for _, err := range []error{
		s.commit("g", p, 1), s.commit("g", p, 3), s.commit("g", -1, 0),
		s.reset("g", p, -1), s.reset("g", p, 3), s.reset("g", numPartitions, 0),
	} {
		if err == nil {
			t.Fatal("checkpoint inválido foi aceito")
		}
	}
	if got := s.checkpoints["g"][p]; got != 2 {
		t.Fatalf("checkpoint válido foi alterado para %d", got)
	}
}

func TestDemoReplay(t *testing.T) {
	var output bytes.Buffer
	demo(&output)
	got := output.String()
	if !strings.Contains(got, "reset: apenas auditoria em p2 volta ao offset 0") ||
		!strings.Contains(got, "notificações · p2 · checkpoint antes=2\n  sem evento novo") ||
		!strings.Contains(got, "auditoria · p0 · checkpoint antes=1\n  sem evento novo") ||
		strings.Count(got, "auditoria · p2 · checkpoint antes=0") != 2 {
		t.Fatalf("transcrição inesperada:\n%s", got)
	}
}
