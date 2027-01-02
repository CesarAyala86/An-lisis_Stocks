import json
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from app import db, instruments, market_data, portfolio, research
from app.server import CATALOG, STOCKS, add_trade, ticker


class InstrumentTests(unittest.TestCase):
    def test_catalog_and_full_portfolio_flow(self):
        self.assertTrue(set(instruments.FUNDS).issubset(CATALOG))
        self.assertTrue(set(instruments.FUNDS).isdisjoint(STOCKS))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            db.initialize(path)
            with db.connect(path) as connection:
                for symbol in instruments.FUNDS:
                    add_trade(connection, dict(ticker=symbol, date="2025-12-31", type="Compra",
                                               quantity="10", price="10"))
                    add_trade(connection, dict(ticker=symbol, date="2026-12-31", type="Dividendo", amount="1"))
                trades = db.trades(connection)
                positions = portfolio.positions(trades)
                quotes = [dict(ticker=symbol, price="11", market_date="2026-12-31")
                          for symbol in instruments.FUNDS]
                self.assertEqual(len(positions), 7)
                self.assertTrue(all(p["quantity"] == 10 and p["average_cost"] == 10 for p in positions))
                self.assertEqual(Decimal(portfolio.performance(trades)["dividends"]), 7)
                self.assertEqual(portfolio.cash_ledger(trades)["dividend_cash"], 7)
                rate = portfolio.annualized_return(trades, positions, quotes, date(2026, 12, 31))
                self.assertAlmostEqual(rate["rate"], .11, places=8)
                self.assertIsNone(portfolio.annualized_return(
                    trades, positions, quotes[:-1], date(2026, 12, 31))["rate"])

    def test_fund_dividend_reinvestment_and_partial_sale(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            db.initialize(path)
            with db.connect(path) as connection:
                for movement in (
                    dict(date="2026-01-01", type="Compra", quantity="10", price="10"),
                    dict(date="2026-01-02", type="Dividendo", amount="12"),
                    dict(date="2026-01-03", type="Compra", quantity="1", price="10"),
                    dict(date="2026-01-04", type="Venta", quantity="2", price="11"),
                ):
                    add_trade(connection, {"ticker": "GLD", **movement})
                trades = db.trades(connection)
                position = portfolio.positions(trades)[0]
                ledger = portfolio.cash_ledger(trades)
                self.assertEqual(position["quantity"], 9)
                self.assertEqual(position["cost"], 90)
                self.assertEqual(ledger["reinvested"], 10)
                self.assertEqual(ledger["dividend_cash"], 2)
                self.assertEqual(ledger["contributed"], 100)
                self.assertEqual(ledger["sale_cash"], 22)
                self.assertEqual(len(db.trade_history(connection)), 4)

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
