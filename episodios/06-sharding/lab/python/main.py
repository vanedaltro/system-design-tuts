"""Estimativa de distribuição de escritas. Não mede latência nem throughput."""

import sys

SHARDS = 4
WRITES = (6400, 534, 533, 533)
SHARD_LIMIT = 6000


def owner(event, seat, by_seat):
    return (event + (seat if by_seat else 0)) % SHARDS


def distribute(by_seat):
    counts = [0] * SHARDS
    for event, quantity in enumerate(WRITES):
        for seat in range(quantity):
            counts[owner(event, seat, by_seat)] += 1
    return counts


def reserve(stores, event, seat, by_seat):
    shard = owner(event, seat, by_seat)
    key = (event, seat)
    if key in stores[shard]:
        return shard, "ocupado"
    stores[shard].add(key)
    return shard, "aceito"


def main():
    total = sum(WRITES)
    print("Simulador de sharding | não é benchmark")
    print(f"Janela simulada: 1 s | lote: {total} escritas | evento 0: {WRITES[0] / total:.2%} | "
          f"limite hipotético: {SHARD_LIMIT} escritas/s por shard")
    for name, by_seat in (("evento", False), ("evento+assento", True)):
        counts = distribute(by_seat)
        peak = max(counts)
        fraction = peak / total
        print(f"{name}: {', '.join(map(str, counts))} | maior shard: {fraction:.2%} "
              f"| pico: {peak} escritas/s | carga/limite: {peak / SHARD_LIMIT:.2%}")
        stores = [set() for _ in range(SHARDS)]
        first = reserve(stores, 0, 13, by_seat)
        retry = reserve(stores, 0, 13, by_seat)
        other = reserve(stores, 1, 13, by_seat)
        print(f"{name} | reserva (0,13): shard {first[0]} {first[1]}; "
              f"repetição: shard {retry[0]} {retry[1]}; "
              f"reserva (1,13): shard {other[0]} {other[1]}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    main()
