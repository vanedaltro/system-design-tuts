package main

import "testing"

func TestDistributions(t *testing.T) {
	if got := distribute(false); got != [shards]int{6400, 534, 533, 533} {
		t.Errorf("por evento: %v", got)
	}
	if got := distribute(true); got != [shards]int{1999, 2000, 2001, 2000} {
		t.Errorf("por evento e assento: %v", got)
	}
}

func TestStableOwnerAndScopedIdentity(t *testing.T) {
	for i, bySeat := range []bool{false, true} {
		var stores [shards]map[key]struct{}
		for j := range stores {
			stores[j] = make(map[key]struct{})
		}
		for _, tc := range []struct {
			k    key
			want string
		}{
			{key{0, 13}, "aceito"}, {key{0, 13}, "ocupado"}, {key{4, 13}, "aceito"},
		} {
			shard, outcome := reserve(stores, tc.k, bySeat)
			if shard != i || outcome != tc.want {
				t.Errorf("por assento=%v, chave=%v: shard=%d resultado=%s", bySeat, tc.k, shard, outcome)
			}
		}
		if len(stores[i]) != 2 {
			t.Errorf("quantidade de reservas no shard %d: %d", i, len(stores[i]))
		}
	}
}
