//! Modelo didático em memória. Não emula um broker específico.
use std::collections::{BTreeMap, BTreeSet, VecDeque};

const MAX_ENTREGAS: u8 = 3; // A primeira entrega conta no limite.

#[derive(Clone, Copy, Debug)]
enum Cenario {
    AckPerdidoUmaVez,
    FalhaTransitoria,
    FalhaPersistente,
}

#[derive(Clone, Copy, Debug)]
struct Mensagem {
    event_id: &'static str,
    cenario: Cenario,
    entregas: u8,
}

#[derive(Debug, Default)]
struct Relatorio {
    entregas: BTreeMap<&'static str, u8>,
    ack: BTreeSet<&'static str>,
    dlq: Vec<Mensagem>,
    // O conjunto representa o próprio efeito (registrar este event_id).
    efeitos: BTreeSet<&'static str>,
    trilha: Vec<String>,
}

fn simular(mut fila: VecDeque<Mensagem>) -> Relatorio {
    let mut r = Relatorio::default();
    while let Some(mut msg) = fila.pop_front() {
        msg.entregas += 1;
        let id = msg.event_id;
        let tentativa = msg.entregas;
        r.entregas.insert(id, tentativa);

        let falhou = match msg.cenario {
            Cenario::FalhaPersistente => true,
            Cenario::FalhaTransitoria => tentativa == 1,
            Cenario::AckPerdidoUmaVez => false,
        };
        let motivo = if falhou {
            "falha antes do efeito"
        } else {
            if r.efeitos.insert(id) {
                r.trilha.push(format!("{id}: efeito aplicado"));
            } else {
                r.trilha.push(format!("{id}: efeito já aplicado; duplicata ignorada"));
            }
            if matches!(msg.cenario, Cenario::AckPerdidoUmaVez) && tentativa == 1 {
                "ACK não chegou ao broker (simulado)"
            } else {
                r.ack.insert(id);
                r.trilha.push(format!("{id}: entrega {tentativa}, ACK"));
                continue;
            }
        };

        if tentativa < MAX_ENTREGAS {
            r.trilha.push(format!("{id}: entrega {tentativa}, {motivo}; reenfileirada"));
            fila.push_back(msg); // Preserva o event_id e o contador deste modelo.
        } else {
            r.trilha.push(format!("{id}: entrega {tentativa}, {motivo}; DLQ"));
            r.dlq.push(msg);
        }
    }
    r
}

fn demo() -> Relatorio {
    simular(VecDeque::from([
        Mensagem { event_id: "evt-ack", cenario: Cenario::AckPerdidoUmaVez, entregas: 0 },
        Mensagem { event_id: "evt-transitoria", cenario: Cenario::FalhaTransitoria, entregas: 0 },
        Mensagem { event_id: "evt-persistente", cenario: Cenario::FalhaPersistente, entregas: 0 },
    ]))
}

fn main() {
    let r = demo();
    for linha in r.trilha {
        println!("{linha}");
    }
    println!("Resumo: {} ACKs, {} na DLQ, {} efeitos distintos.",
        r.ack.len(), r.dlq.len(), r.efeitos.len());
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ack_perdido_gera_nova_entrega_sem_duplicar_efeito() {
        let r = demo();
        assert_eq!(r.entregas["evt-ack"], 2);
        assert!(r.ack.contains("evt-ack"));
        assert_eq!(r.trilha.iter().filter(|s| *s == "evt-ack: efeito aplicado").count(), 1);
        assert!(r.trilha.iter().any(|s| s == "evt-ack: efeito já aplicado; duplicata ignorada"));
    }

    #[test]
    fn falha_transitoria_recupera() {
        let r = demo();
        assert_eq!(r.entregas["evt-transitoria"], 2);
        assert!(r.ack.contains("evt-transitoria"));
        assert!(r.efeitos.contains("evt-transitoria"));
    }

    #[test]
    fn falha_persistente_chega_a_dlq_sem_ack_nem_efeito() {
        let r = demo();
        assert_eq!(r.dlq.len(), 1);
        assert_eq!(r.dlq[0].event_id, "evt-persistente");
        assert_eq!(r.dlq[0].entregas, MAX_ENTREGAS);
        assert!(!r.ack.contains("evt-persistente"));
        assert!(!r.efeitos.contains("evt-persistente"));
        assert_eq!(r.ack.len(), 2);
        assert_eq!(r.efeitos.len(), 2);
    }
}
