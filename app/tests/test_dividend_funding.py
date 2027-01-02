import unittest
from datetime import date
from decimal import Decimal

from app import portfolio


class DividendFundingTests(unittest.TestCase):
    def test_delayed_reinvestment_and_external_savings(self):
        trades = [
            dict(id="a", sequence=1, date="2025-01-01", type="Compra", amount="100"),
            dict(id="b", sequence=2, date="2025-03-01", type="Dividendo", amount="10"),
            dict(id="c", sequence=3, date="2025-06-01", type="Compra", amount="50", dividend_funding="6"),
            dict(id="d", sequence=4, date="2025-09-01", type="Compra", amount="24", dividend_funding="4")
        ]
        ledger = portfolio.cash_ledger(trades)
        self.assertEqual(ledger["received"], 10)
        self.assertEqual(ledger["reinvested"], 10)
        self.assertEqual(ledger["dividend_cash"], 0)
        self.assertEqual(ledger["contributed"], 164)
        self.assertEqual(ledger["funding"]["c"]["external"], "40")
        self.assertEqual(ledger["flows"]["2025-06-01"], Decimal("-40"))

    def test_unspent_dividends_are_part_of_terminal_cash(self):
        trades = [dict(date="2025-01-01", type="Compra", amount="100"),
                  dict(date="2025-06-01", type="Dividendo", amount="10")]
        result = portfolio.annualized_return(trades, [dict(ticker="AAA", quantity=1)],
            [dict(ticker="AAA", price="100", market_date="2026-01-01")], date(2026, 1, 1))
        self.assertAlmostEqual(result["rate"], .1, places=8)

    def test_reinvestment_is_not_an_external_contribution(self):
        trades = [dict(date="2025-01-01", type="Compra", amount="100"),
                  dict(date="2025-06-01", type="Dividendo", amount="10"),
                  dict(date="2025-09-01", type="Compra", amount="10")]
        result = portfolio.annualized_return(trades, [dict(ticker="AAA", quantity=2)],
            [dict(ticker="AAA", price="55", market_date="2026-01-01")], date(2026, 1, 1))
        self.assertAlmostEqual(result["rate"], .1, places=8)

    def test_historical_manual_funding_does_not_override_dates(self):
        trades = [dict(date="2025-01-01", type="Compra", amount="100", dividend_funding="1")]
        ledger = portfolio.cash_ledger(trades)
        self.assertEqual(ledger["contributed"], 100)
        self.assertEqual(ledger["reinvested"], 0)


if __name__ == "__main__":
    unittest.main()
