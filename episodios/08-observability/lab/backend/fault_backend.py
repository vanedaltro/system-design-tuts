"""Barreira de execução local; não cria rota ou flag de falha na API."""
from http.server import ThreadingHTTPServer
import threading

import server


class Barrier:
    def __init__(self):
        self.first_ready = threading.Event()
        self.release = threading.Event()
        self.log_lock = threading.Lock()
        self.ready_responses = []

    def before_send(self, attempt, status):
        with self.log_lock:
            hold = status == 201 and not self.first_ready.is_set()
            self.ready_responses.append((attempt, status, hold))
            if hold:
                self.first_ready.set()
        if hold:
            self.release.wait()


class FaultHandler(server.Handler):
    def respond(self, status, body, location=None):
        if self.command == "POST" and status in (201, 409):
            # Handler.do_POST invoca respond só após reserve retornar:
            # o contexto da transação SQLite já fez commit e fechou a conexão.
            self.server.barrier.before_send(self.headers.get("X-Request-ID"), status)
        try:
            return super().respond(status, body, location)
        except (BrokenPipeError, ConnectionResetError):
            # Ao liberar a resposta inicial, o gateway já desistiu desta conexão.
            self.close_connection = True


def make_server(db_path):
    server.init(db_path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FaultHandler)
    srv.database_path = db_path
    srv.barrier = Barrier()
    return srv
