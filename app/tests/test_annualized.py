import unittest
from datetime import date
from app import portfolio


class AnnualizedTests(unittest.TestCase):
    def test_one_year_gain_and_loss(self):
        trades = [dict(ticker="AAA", type="Compra", date="2025-01-01", amount="100")]
        positions = [dict(ticker="AAA", quantity=1)]
        for price, expected in (("110", .1), ("90", -.1), ("100", 0)):
            quotes = [dict(ticker="AAA", price=price, market_date="2026-01-01")]
            result = portfolio.annualized_return(trades, positions, quotes, date(2026, 1, 1))
            self.assertAlmostEqual(result["rate"], expected, places=8)

    def test_dividend_and_sale_are_cash_flows(self):
        trades = [
            dict(ticker="AAA", type="Compra", date="2025-01-01", amount="100"),
            dict(ticker="AAA", type="Venta", date="2026-01-01", amount="20"),
            dict(ticker="AAA", type="Dividendo", date="2026-01-01", amount="5")
        ]
        result = portfolio.annualized_return(trades, [dict(ticker="AAA", quantity=1)],
            [dict(ticker="AAA", price="85", market_date="2026-01-01")], date(2026, 1, 1))
        self.assertAlmostEqual(result["rate"], .1, places=8)

    def test_missing_quote_has_no_rate(self):
        result = portfolio.annualized_return(
            [dict(type="Compra", date="2025-01-01", amount="100")],
            [dict(ticker="AAA", quantity=1)], [], date(2026, 1, 1))
        self.assertIsNone(result["rate"])


if __name__ == "__main__":
    unittest.main()
