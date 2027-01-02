import io
import json
import tempfile
import unittest
import uuid
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

from app import db
from app.server import Handler, TOKEN


class HandlerTests(unittest.TestCase):
    def test_trade_filter_script_is_served(self):
        handler = Handler.__new__(Handler)
        handler.server = SimpleNamespace(server_port=8766, mode="development")
        handler.path = "/trade-filter.js"
        handler.headers = Message()
        handler.headers["Host"] = "127.0.0.1:8766"
        responses = []
        handler.send = lambda *args: responses.append(args)
        handler.do_GET()
        status, content, content_type = responses[0]
        self.assertEqual(status, 200)
        self.assertIn(b"function filterTrades", content)
        self.assertIn("javascript", content_type)

    def test_retry_does_not_duplicate_a_trade(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            db.initialize(path)
            server = SimpleNamespace(database=path, server_port=8766, mode="development",
                                     sync_methods=lambda: None, release_status=lambda: {"releases": []})
            request_id = str(uuid.uuid4())
            payload = json.dumps(dict(ticker="AAPL", date="2026-01-01", type="Compra",
                                      amount=None, quantity=10, price=10, close=False)).encode()
            responses = []
            for _ in range(2):
                handler = Handler.__new__(Handler)
                handler.server = server
                handler.path = "/api/trades"
                handler.headers = Message()
                handler.headers["Host"] = "127.0.0.1:8766"
                handler.headers["X-Local-Token"] = TOKEN
                handler.headers["X-Request-ID"] = request_id
                handler.headers["Content-Length"] = str(len(payload))
                handler.rfile = io.BytesIO(payload)
                handler.send = lambda status, body: responses.append((status, body))
                handler.do_POST()
            self.assertEqual(responses[0], responses[1])
            self.assertEqual(responses[0][0], 200)
            with db.connect(path) as connection:
                self.assertEqual(len(db.trades(connection)), 1)


if __name__ == "__main__":
    unittest.main()
