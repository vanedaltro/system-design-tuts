"""Estimativas de demanda, não benchmarks."""
import argparse
import math

def estimate(users, interval, hit_rate, per_replica, failures, viewers, bitrate):
    if (users < 0 or viewers < 0 or failures < 0 or interval <= 0
            or not 0 <= hit_rate <= 1 or per_replica <= 0 or bitrate < 0):
        raise ValueError("intervalo e capacidade devem ser positivos; hit rate entre 0 e 1")
    rps = users / interval
    return rps, rps * (1 - hit_rate), math.ceil(rps / per_replica) + failures, viewers * bitrate / 1000

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--usuarios", type=int, default=10_000)
    p.add_argument("--intervalo", type=float, default=20)
    p.add_argument("--hit-rate", type=float, default=.9)
    p.add_argument("--rps-replica", type=float, default=200)
    p.add_argument("--falhas", type=int, default=1)
    p.add_argument("--espectadores", type=int, default=10_000)
    p.add_argument("--mbps", type=float, default=4)
    a = p.parse_args()
    rps, db, replicas, gbps = estimate(a.usuarios, a.intervalo, a.hit_rate, a.rps_replica, a.falhas, a.espectadores, a.mbps)
    print(f"Leitura: {rps:.2f} RPS | Misses: {db:.2f}/s | Réplicas nominais: {replicas} | Vídeo: {gbps:.2f} Gb/s")
