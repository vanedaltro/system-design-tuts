// Estimativa de distribuição de escritas. Não mede latência nem throughput.
package main

import "fmt"

const shards = 4
const shardLimit = 6000

var writes = [...]int{6400, 534, 533, 533}

type key struct{ event, seat int }

func owner(k key, bySeat bool) int {
	if bySeat {
		return (k.event + k.seat) % shards
	}
	return k.event % shards
}

func distribute(bySeat bool) [shards]int {
	var counts [shards]int
	for event, quantity := range writes {
		for seat := 0; seat < quantity; seat++ {
			counts[owner(key{event, seat}, bySeat)]++
		}
	}
	return counts
}

func reserve(stores [shards]map[key]struct{}, k key, bySeat bool) (int, string) {
	shard := owner(k, bySeat)
	if _, exists := stores[shard][k]; exists {
		return shard, "ocupado"
	}
	stores[shard][k] = struct{}{}
	return shard, "aceito"
}

func main() {
	total := 0
	for _, count := range writes {
		total += count
	}
	fmt.Println("Simulador de sharding | não é benchmark")
	fmt.Printf("Janela simulada: 1 s | lote: %d escritas | evento 0: %.2f%% | limite hipotético: %d escritas/s por shard\n",
		total, float64(writes[0])/float64(total)*100, shardLimit)
	for _, strategy := range []struct {
		name   string
		bySeat bool
	}{{"evento", false}, {"evento+assento", true}} {
		counts := distribute(strategy.bySeat)
		peak := 0
		for _, count := range counts {
			if count > peak {
				peak = count
			}
		}
		fraction := float64(peak) / float64(total)
		fmt.Printf("%s: %d, %d, %d, %d | maior shard: %.2f%% | pico: %d escritas/s | carga/limite: %.2f%%\n",
			strategy.name, counts[0], counts[1], counts[2], counts[3], fraction*100, peak, float64(peak)/shardLimit*100)
		var stores [shards]map[key]struct{}
		for i := range stores {
			stores[i] = make(map[key]struct{})
		}
		a, first := reserve(stores, key{0, 13}, strategy.bySeat)
		b, retry := reserve(stores, key{0, 13}, strategy.bySeat)
		c, other := reserve(stores, key{1, 13}, strategy.bySeat)
		fmt.Printf("%s | reserva (0,13): shard %d %s; repetição: shard %d %s; reserva (1,13): shard %d %s\n",
			strategy.name, a, first, b, retry, c, other)
	}
}
