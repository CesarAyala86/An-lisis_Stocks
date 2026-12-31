import json
import tempfile
import unittest
from pathlib import Path

from app import db, portfolio, research
from app.server import add_trade, import_legacy, void_trade, add_quote


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "test.sqlite3"
        db.initialize(self.path)

    def tearDown(self):
        self.directory.cleanup()

    def trade(self, kind, amount, price=None, close=False, day="2026-01-01"):
        return dict(ticker="AAPL", date=day, type=kind, amount=amount, price=price, close=close)

    def test_partial_and_full_close_preserve_history(self):
        with db.connect(self.path) as connection:
            add_trade(connection, self.trade("Compra", 100, 10))
            add_trade(connection, self.trade("Venta", 60, 12, day="2026-01-02"))
            position = portfolio.positions(db.trades(connection))[0]
            self.assertEqual(position["quantity"], 5)
            self.assertEqual(position["cost"], 50)
            add_trade(connection, self.trade("Venta", 55, close=True, day="2026-01-03"))
        with db.connect(self.path) as connection:
            self.assertEqual(len(db.trades(connection)), 3)
            self.assertEqual(portfolio.positions(db.trades(connection)), [])

    def test_invalid_sale_rolls_back(self):
        with self.assertRaises(ValueError):
            with db.connect(self.path) as connection:
                add_trade(connection, self.trade("Venta", 10, 10))
        with db.connect(self.path) as connection:
            self.assertEqual(db.trades(connection), [])

    def test_unknown_price_requires_full_close(self):
        with db.connect(self.path) as connection:
            add_trade(connection, self.trade("Compra", 400))
        with self.assertRaises(ValueError):
            with db.connect(self.path) as connection:
                add_trade(connection, self.trade("Venta", 100, 12))
        with db.connect(self.path) as connection:
            add_trade(connection, self.trade("Venta", 420, close=True))
            self.assertEqual(portfolio.positions(db.trades(connection)), [])

    def test_chapters_have_independent_revisions_and_approval(self):
        commit = "a" * 40
        payload = dict(ticker="AAPL", chapter="valoracion", cutoff="2026-01-01",
                       title="Estudio", notes="Supuestos", code_version=commit, sources="Estados financieros")
        with db.connect(self.path) as connection:
            method = research.create_method(connection, dict(name="dcf", description="Flujo descontado"), commit)
            research.approve_method(connection, method, dict(reviewer="César", comment="Revisado", confirmed=True))
            payload["method_id"] = method
            first = research.create(connection, payload)
            research.create(connection, dict(payload, chapter="mercado", references=[first]))
            research.create(connection, payload)
            research.create(connection, dict(payload, series="dcf"))
            research.approve(connection, first, dict(reviewer="César", comment="Revisado", confirmed=True))
            records = db.studies(connection)
            self.assertEqual(sorted(r["revision"] for r in records if r["chapter"] == "valoracion" and r["series"] == "principal"), [1, 2])
            self.assertEqual(next(r["revision"] for r in records if r["series"] == "dcf"), 1)
            self.assertEqual(sum(r["reviewer"] is not None for r in records), 1)

    def test_close_must_match_quantity_and_void_preserves_history(self):
        with db.connect(self.path) as connection:
            identifier = add_trade(connection, self.trade("Compra", 100, 10))
        with self.assertRaises(ValueError):
            with db.connect(self.path) as connection:
                add_trade(connection, self.trade("Venta", 1, 100, close=True))
        with db.connect(self.path) as connection:
            void_trade(connection, dict(id=identifier, reason="Error de captura", confirmed=True))
            self.assertEqual(db.trades(connection), [])
            self.assertIsNotNone(db.trade_history(connection)[0]["void_date"])

    def test_dividend_and_split(self):
        with db.connect(self.path) as connection:
            add_trade(connection, self.trade("Compra", 100, 10))
            add_trade(connection, self.trade("Desdoblamiento", 2, day="2026-01-02"))
            add_trade(connection, self.trade("Dividendo", 5, day="2026-01-03"))
            trades = db.trades(connection)
            self.assertEqual(portfolio.positions(trades)[0]["quantity"], 20)
            self.assertEqual(portfolio.performance(trades)["dividends"], "5")

    def test_quote_requires_source_and_approval_for_evaluation(self):
        with db.connect(self.path) as connection:
            payload = dict(ticker="AAPL", chapter="mercado", cutoff="2026-01-01",
                           title="Precio", notes="Fuente")
            study = research.create(connection, payload)
            with self.assertRaises(ValueError):
                add_quote(connection, dict(payload, market_price=100), study)

    def test_import_rejects_inconsistent_legacy_and_rolls_back(self):
        good = dict(self.trade("Compra", 100, 10), id="a", qty=10)
        bad = dict(self.trade("Compra", 100, 10), id="b", qty=-10)
        backup = dict(version=1, trades=[good, bad], analyses=[], news=[], decisions=[])
        with self.assertRaises(ValueError):
            with db.connect(self.path) as connection:
                import_legacy(connection, backup)
        with db.connect(self.path) as connection:
            self.assertEqual(db.trades(connection), [])

    def test_legacy_research_preserved(self):
        backup = dict(version=1, trades=[], analyses=[], decisions=[],
                      news=[dict(id="a", ticker="AAPL", date="2026-01-01",
                                 title="Noticia", notes="Impacto", url="https://example.com")])
        with db.connect(self.path) as connection:
            import_legacy(connection, backup)
            record = db.studies(connection)[0]
            self.assertEqual(record["chapter"], "noticias")
            self.assertEqual(record["content"]["legacy_record"]["url"], "https://example.com")


if __name__ == "__main__":
    unittest.main()
