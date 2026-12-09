//! Simulação de consistência eventual. Ticks são passos lógicos, não tempo real.
use std::{collections::VecDeque, io::{self, Write}};

const LAG_TICKS: usize = 2;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Seat {
    available: bool,
    version: usize,
}

struct Change {
    apply_at: usize,
    value: Seat,
}

struct Simulation {
    tick: usize,
    primary: Seat,
    replica: Seat,
    pending: VecDeque<Change>,
}

impl Simulation {
    fn new() -> Self {
        let initial = Seat { available: true, version: 0 };
        Self { tick: 0, primary: initial, replica: initial, pending: VecDeque::new() }
    }

    fn write(&mut self, available: bool) {
        self.primary = Seat { available, version: self.primary.version + 1 };
        self.pending.push_back(Change {
            apply_at: self.tick + LAG_TICKS,
            value: self.primary,
        });
    }

    fn advance(&mut self) {
        self.tick += 1;
        while self.pending.front().is_some_and(|change| change.apply_at <= self.tick) {
            self.replica = self.pending.pop_front().expect("fila não vazia").value;
        }
    }

    fn report(&self, out: &mut impl Write, moment: &str) -> io::Result<()> {
        writeln!(
            out,
            "tick {} | {} | primário: disponível={} (v{}) | réplica: disponível={} (v{})",
            self.tick, moment,
            self.primary.available, self.primary.version,
            self.replica.available, self.replica.version
        )
    }
}

fn demo(out: &mut impl Write) -> io::Result<()> {
    let mut s = Simulation::new();
    writeln!(out, "Assento 12 · atraso fixo de {LAG_TICKS} ticks · simulação, não benchmark")?;
    s.report(out, "antes da gravação")?;
    s.write(false);
    s.report(out, "logo após a gravação")?;
    s.advance();
    s.report(out, "réplica ainda atrasada")?;
    s.advance();
    s.report(out, "réplica alcançou o primário")
}

fn main() -> io::Result<()> {
    demo(&mut io::stdout().lock())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn replica_alcanca_primario() {
        let mut s = Simulation::new();
        assert_eq!(s.primary, Seat { available: true, version: 0 });
        assert_eq!(s.replica, s.primary);
        s.write(false);
        assert_eq!(s.primary, Seat { available: false, version: 1 });
        assert!(s.replica.available);
        assert_eq!(s.replica.version, 0);
        s.advance();
        assert_eq!(s.replica.version, 0);
        s.advance();
        assert_eq!(s.replica, s.primary);
        assert!(s.pending.is_empty());
    }

    #[test]
    fn escritas_em_ticks_distintos_respeitam_seus_prazos() {
        let mut s = Simulation::new();
        s.write(false); // v1 chega no tick 2
        s.advance();
        s.write(true); // v2 chega no tick 3
        s.advance();
        assert_eq!(s.primary, Seat { available: true, version: 2 });
        assert_eq!(s.replica, Seat { available: false, version: 1 });
        s.advance();
        assert_eq!(s.replica, s.primary);
        assert!(s.pending.is_empty());
    }

    #[test]
    fn escritas_no_mesmo_tick_preservam_ordem() {
        let mut s = Simulation::new();
        s.write(false);
        s.write(true);
        s.advance();
        assert_eq!(s.replica.version, 0);
        s.advance();
        assert_eq!(s.replica, Seat { available: true, version: 2 });
        assert!(s.pending.is_empty());
    }

    #[test]
    fn demo_saida_exata() {
        let mut out = Vec::new();
        demo(&mut out).unwrap();
        let expected = concat!(
            "Assento 12 · atraso fixo de 2 ticks · simulação, não benchmark\n",
            "tick 0 | antes da gravação | primário: disponível=true (v0) | réplica: disponível=true (v0)\n",
            "tick 0 | logo após a gravação | primário: disponível=false (v1) | réplica: disponível=true (v0)\n",
            "tick 1 | réplica ainda atrasada | primário: disponível=false (v1) | réplica: disponível=true (v0)\n",
            "tick 2 | réplica alcançou o primário | primário: disponível=false (v1) | réplica: disponível=false (v1)\n"
        );
        assert_eq!(out, expected.as_bytes());
    }
}
