import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from app import db, instruments, market_data, research
from app.server import add_trade, ticker


class InstrumentTests(unittest.TestCase):
    def test_aliases_and_provider_symbols(self):
        self.assertEqual(ticker(" ilf.us "), "ILF")
        self.assertEqual(ticker("CNDX.LON"), "CNDX.L")
        self.assertEqual(instruments.provider_symbol("SPY5.L"), "SPY5.LON")
        self.assertEqual(instruments.provider_symbol("AAPL"), "AAPL")

    def test_london_quote_uses_provider_symbol_and_keeps_portfolio_symbol(self):
        payload = {"Global Quote": {"01. symbol": "CNDX.LON", "05. price": "1500.25",
                                    "07. latest trading day": "2026-12-31"}}
        with patch.object(market_data, "urlopen", return_value=BytesIO(json.dumps(payload).encode())) as request:
            quote = market_data.fetch_quote("CNDX.L", "TESTKEY123")
        query = parse_qs(urlparse(request.call_args.args[0]).query)
        self.assertEqual(query["symbol"], ["CNDX.LON"])
        self.assertEqual(quote["ticker"], "CNDX.L")

    def test_funds_are_allowed_in_portfolio_and_excluded_from_studies(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            db.initialize(path)
            with db.connect(path) as connection:
                for symbol in instruments.FUNDS:
                    add_trade(connection, dict(ticker=symbol, date="2026-01-01", type="Compra",
                                               quantity="1.25", price="100"))
                    with self.assertRaisesRegex(ValueError, "no admiten valoración"):
                        research.create(connection, dict(ticker=symbol, chapter="valoracion"))
                self.assertEqual(len(db.trades(connection)), len(instruments.FUNDS))


if __name__ == "__main__":
    unittest.main()
