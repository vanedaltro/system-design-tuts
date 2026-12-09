\set ON_ERROR_STOP on
-- Tabela temporária: não sobrevive ao encerramento desta sessão.
CREATE TEMP TABLE search_seats (
    event_id integer NOT NULL,
    seat_id integer NOT NULL,
    status text NOT NULL
);

INSERT INTO search_seats
SELECT (i - 1) / 1000 + 1, (i - 1) % 1000 + 1,
       CASE WHEN i % 3 = 0 THEN 'reserved' ELSE 'available' END
FROM generate_series(1, 200000) AS t(i);

ANALYZE search_seats;

\echo Antes do índice: medição local, não benchmark
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)
SELECT status FROM search_seats WHERE event_id = 123 AND seat_id = 712;

CREATE UNIQUE INDEX search_seats_event_seat_idx
ON search_seats (event_id, seat_id);

ANALYZE search_seats;

\echo Depois do índice: medição local, não benchmark
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)
SELECT status FROM search_seats WHERE event_id = 123 AND seat_id = 712;
