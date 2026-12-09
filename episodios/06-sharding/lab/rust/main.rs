// Estimativa de distribuição de escritas. Não mede latência nem throughput.
use std::collections::HashSet;

const SHARDS: usize = 4;
const WRITES: [usize; SHARDS] = [6400, 534, 533, 533];
const SHARD_LIMIT: usize = 6000;

type Key = (usize, usize);

fn owner((event, seat): Key, by_seat: bool) -> usize {
    (event + if by_seat { seat } else { 0 }) % SHARDS
}

fn distribute(by_seat: bool) -> [usize; SHARDS] {
    let mut counts = [0; SHARDS];
    for (event, quantity) in WRITES.into_iter().enumerate() {
        for seat in 0..quantity {
            counts[owner((event, seat), by_seat)] += 1;
        }
    }
    counts
}

fn reserve(stores: &mut [HashSet<Key>; SHARDS], key: Key, by_seat: bool) -> (usize, &'static str) {
    let shard = owner(key, by_seat);
    let outcome = if stores[shard].insert(key) {
        "aceito"
    } else {
        "ocupado"
    };
    (shard, outcome)
}

fn main() {
    let total: usize = WRITES.iter().sum();
    println!("Simulador de sharding | não é benchmark");
    println!(
        "Janela simulada: 1 s | lote: {total} escritas | evento 0: {:.2}% | limite hipotético: {SHARD_LIMIT} escritas/s por shard",
        WRITES[0] as f64 / total as f64 * 100.0,
    );
    for (name, by_seat) in [("evento", false), ("evento+assento", true)] {
        let [a, b, c, d] = distribute(by_seat);
        let peak = a.max(b).max(c).max(d);
        let fraction = peak as f64 / total as f64;
        println!(
            "{name}: {a}, {b}, {c}, {d} | maior shard: {:.2}% | pico: {peak} escritas/s | carga/limite: {:.2}%",
            fraction * 100.0,
            peak as f64 / SHARD_LIMIT as f64 * 100.0,
        );
        let mut stores = std::array::from_fn(|_| HashSet::new());
        let (a, first) = reserve(&mut stores, (0, 13), by_seat);
        let (b, retry) = reserve(&mut stores, (0, 13), by_seat);
        let (c, other) = reserve(&mut stores, (1, 13), by_seat);
        println!(
            "{name} | reserva (0,13): shard {a} {first}; repetição: shard {b} {retry}; reserva (1,13): shard {c} {other}"
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn distributions() {
        assert_eq!(distribute(false), [6400, 534, 533, 533]);
        assert_eq!(distribute(true), [1999, 2000, 2001, 2000]);
    }

    #[test]
    fn stable_owner_and_scoped_identity() {
        for (by_seat, shard) in [(false, 0), (true, 1)] {
            let mut stores = std::array::from_fn(|_| HashSet::new());
            assert_eq!(reserve(&mut stores, (0, 13), by_seat), (shard, "aceito"));
            assert_eq!(reserve(&mut stores, (0, 13), by_seat), (shard, "ocupado"));
            assert_eq!(reserve(&mut stores, (4, 13), by_seat), (shard, "aceito"));
            assert_eq!(stores[shard].len(), 2);
        }
    }
}
