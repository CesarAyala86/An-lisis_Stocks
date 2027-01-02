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
        from decimal import Decimal
        data = dict(ticker="AAPL", date=day, type=kind, amount=amount, price=price, close=close)
        if kind == "Compra" and price:
            data["quantity"] = str(Decimal(str(amount)) / Decimal(str(price)))
        return data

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

    def test_fractional_quantity_and_price_are_preserved(self):
        from decimal import Decimal
        with db.connect(self.path) as connection:
            add_trade(connection, dict(ticker="AAPL", date="2026-01-01", type="Compra",
                                       quantity="0.123456789012", price="123.456789", amount=None))
            trade = db.trades(connection)[0]
            self.assertEqual(Decimal(trade["quantity"]), Decimal("0.123456789012"))
            self.assertEqual(Decimal(trade["amount"]), Decimal("0.123456789012") * Decimal("123.456789"))
            self.assertEqual(portfolio.positions(db.trades(connection))[0]["quantity"], Decimal("0.123456789012"))
            add_trade(connection, dict(ticker="AAPL", date="2026-01-02", type="Venta",
                                       quantity="0.000000000001", price="123.456789", amount=None))
            self.assertEqual(portfolio.positions(db.trades(connection))[0]["quantity"], Decimal("0.123456789011"))

    def test_average_purchase_cost_after_sales_and_split(self):
        with db.connect(self.path) as connection:
            add_trade(connection, self.trade("Compra", 100, 10))
            add_trade(connection, self.trade("Compra", 60, 12, day="2026-01-02"))
            add_trade(connection, self.trade("Venta", 24, 12, day="2026-01-03"))
            add_trade(connection, self.trade("Desdoblamiento", 2, day="2026-01-04"))
            position = portfolio.positions(db.trades(connection))[0]
            self.assertEqual(position["quantity"], 26)
            self.assertAlmostEqual(position["average_cost"], position["cost"] / 26)

    def test_unknown_purchase_price_has_no_average_cost(self):
        with db.connect(self.path) as connection:
            add_trade(connection, dict(self.trade("Compra", 400), id="legacy"), legacy=True)
            self.assertIsNone(portfolio.positions(db.trades(connection))[0]["average_cost"])

    def test_migration_preserves_existing_trade(self):
        import sqlite3
        path = Path(self.directory.name) / "previous.sqlite3"
        with sqlite3.connect(path) as connection:
            connection.executescript(db.SCHEMA)
            connection.executescript(db.MIGRATION_2)
            connection.execute("INSERT INTO trades(id,date,ticker,type,amount,price) VALUES (?,?,?,?,?,?)",
                               ("old", "2026-01-01", "AAPL", "Compra", "25", "10"))
        db.initialize(path)
        with db.connect(path) as connection:
            trade = db.trades(connection)[0]
            self.assertEqual((trade["amount"], trade["price"], trade["quantity"]), ("25", "10", None))
            self.assertEqual(str(portfolio.positions([trade])[0]["quantity"]), "2.5")

    def test_new_purchases_require_quantity_and_price(self):
        for fields in (dict(amount="400", price="10"), dict(quantity="2", amount="20"),
                       dict(amount="400")):
            with self.assertRaises(ValueError):
                with db.connect(self.path) as connection:
                    add_trade(connection, dict(ticker="AAPL", date="2026-01-01", type="Compra", **fields))

    def test_quantity_requires_price_and_consistent_amount(self):
        for payload in (dict(quantity="0.5", price=None, amount=None),
                        dict(quantity="0.5", price="10", amount="9")):
            with self.assertRaises(ValueError):
                with db.connect(self.path) as connection:
                    add_trade(connection, dict(ticker="AAPL", date="2026-01-01", type="Compra", **payload))
        with db.connect(self.path) as connection:
            self.assertEqual(db.trades(connection), [])

    def test_invalid_sale_rolls_back(self):
        with self.assertRaises(ValueError):
            with db.connect(self.path) as connection:
                add_trade(connection, self.trade("Venta", 10, 10))
        with db.connect(self.path) as connection:
            self.assertEqual(db.trades(connection), [])

    def test_unknown_price_requires_full_close(self):
        with db.connect(self.path) as connection:
            add_trade(connection, dict(self.trade("Compra", 400), id="legacy"), legacy=True)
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
