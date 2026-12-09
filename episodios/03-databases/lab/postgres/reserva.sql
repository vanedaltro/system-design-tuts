-- Executada em uma transação independente por cada pedido.
-- search_path é definido pelo laboratório para um schema descartável.
UPDATE seats
SET status = 'reserved', reserved_by = :'request'
WHERE seat_id = 12 AND status = 'available'
RETURNING reserved_by;
