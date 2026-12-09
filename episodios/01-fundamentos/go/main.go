// Estimativas de demanda, não benchmarks.
package main

import (
	"flag"
	"fmt"
	"math"
	"os"
	"strings"
)

func finite(x float64) bool {
	return !math.IsNaN(x) && !math.IsInf(x, 0)
}

func run(args []string) int {
	flags := flag.NewFlagSet("escala", flag.ContinueOnError)
	users := flags.Int64("usuarios", 10_000, "usuários")
	interval := flags.Float64("intervalo", 20, "segundos entre leituras")
	hitRate := flags.Float64("hit-rate", 0.9, "fração de acertos no cache")
	perReplica := flags.Float64("rps-replica", 200, "capacidade em RPS por réplica")
	failures := flags.Int64("falhas", 1, "réplicas adicionais para falhas")
	viewers := flags.Int64("espectadores", 10_000, "espectadores simultâneos")
	bitrate := flags.Float64("mbps", 4, "Mbps por espectador")

	flags.Usage = func() {
		fmt.Fprintln(flags.Output(), "Estimativas de demanda, não benchmarks.")
		fmt.Fprintln(flags.Output(), "Uso: go run main.go [opções]")
		flags.PrintDefaults()
	}

	if err := flags.Parse(args); err != nil {
		if err == flag.ErrHelp {
			return 0
		}
		return 2
	}
	if flags.NArg() != 0 {
		fmt.Fprintf(os.Stderr, "argumentos inesperados: %s\n", strings.Join(flags.Args(), " "))
		return 2
	}

	if *users < 0 || *viewers < 0 || *failures < 0 || *interval <= 0 ||
		*hitRate < 0 || *hitRate > 1 || *perReplica <= 0 || *bitrate < 0 {
		fmt.Fprintln(os.Stderr, "intervalo e capacidade devem ser positivos; hit rate entre 0 e 1")
		return 1
	}
	if !finite(*interval) || !finite(*hitRate) || !finite(*perReplica) || !finite(*bitrate) {
		fmt.Fprintln(os.Stderr, "os parâmetros devem ser números finitos")
		return 1
	}

	rps := float64(*users) / *interval
	misses := rps * (1 - *hitRate)
	nominal := math.Ceil(rps / *perReplica)
	gbps := float64(*viewers) * *bitrate / 1000

	// MaxInt64 arredonda para 2^63 em float64; esse limite é exclusivo.
	if !finite(nominal) || nominal >= float64(math.MaxInt64) || !finite(gbps) {
		fmt.Fprintln(os.Stderr, "resultado fora do intervalo numérico")
		return 1
	}
	replicas := int64(nominal)
	if *failures > math.MaxInt64-replicas {
		fmt.Fprintln(os.Stderr, "resultado fora do intervalo numérico")
		return 1
	}
	replicas += *failures

	fmt.Printf("Leitura: %.2f RPS | Misses: %.2f/s | Réplicas nominais: %d | Vídeo: %.2f Gb/s\n",
		rps, misses, replicas, gbps)
	return 0
}

func main() {
	os.Exit(run(os.Args[1:]))
}
