"""Serve site/ and the /api/chat endpoint locally, for testing the page before deploying."""
import importlib.util
import pathlib
from http.server import HTTPServer, SimpleHTTPRequestHandler

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("chat", ROOT / "api" / "chat.py")
chat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chat)


class H(chat.handler, SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        SimpleHTTPRequestHandler.__init__(self, *a, directory=str(ROOT / "site"), **k)

    def log_message(self, *a):
        pass

    def do_GET(self):
        return chat.handler.do_GET(self) if self.path.startswith("/api/chat") else SimpleHTTPRequestHandler.do_GET(self)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8770), H).serve_forever()
