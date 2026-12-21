"""Petit serveur HTTP local qui répond ce qu'on lui a prévu, dans l'ordre, et note ce qu'il reçoit.

Sert aux essais du client Kobo face à un serveur qui se comporte mal (panne, redirection, page d'accueil…).
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _Scripted(BaseHTTPRequestHandler):
    """Répond avec les réponses prévues, dans l'ordre ; note les requêtes reçues."""

    protocol_version = "HTTP/1.1"

    def do_GET(self):  # noqa: N802 (nom imposé par http.server)
        self.server.bodies.append(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        self.server.headers.append(dict(self.headers))
        self.server.seen.append(self.path)
        self.server.methods.append(self.command)
        self.server.connections.append(self.client_address)
        status, headers, body = self.server.script.pop(0) if self.server.script else (404, {}, b"")
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        if "Content-Length" not in headers and "Transfer-Encoding" not in headers:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_PATCH = do_DELETE = do_GET  # noqa: N815

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass  # le client a coupé avant la fin : c'est ce que certains essais provoquent

    def log_message(self, *args):
        pass


class ScriptedServer:
    def __init__(self, script):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Scripted)
        self.server.script, self.server.seen, self.server.connections = list(script), [], []
        self.server.bodies, self.server.headers, self.server.methods = [], [], []
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    @property
    def seen(self):
        return self.server.seen

    @property
    def connections(self):
        return self.server.connections

    @property
    def bodies(self):
        return self.server.bodies

    @property
    def methods(self):
        """La méthode de chaque requête reçue, dans l'ordre : GET, POST, PATCH…"""
        return self.server.methods

    @property
    def headers(self):
        return self.server.headers


def json_answer(data, status=200):
    return status, {"Content-Type": "application/json"}, json.dumps(data).encode()
