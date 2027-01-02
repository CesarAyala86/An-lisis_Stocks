import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import db, market_data, portfolio


class MarketDataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "test.sqlite3"
        db.initialize(self.database)

    def tearDown(self):
        self.temp.cleanup()

    def test_key_permissions_and_cache(self):
        market_data.save_key(self.database, "TESTKEY123")
        self.assertEqual(os.stat(market_data.key_path(self.database)).st_mode & 0o777, 0o600)
        quote = dict(ticker="AAPL", price="100.25", market_date="2026-01-02",
                     fetched_at=db.timestamp(), source="Alpha Vantage")
        with patch.object(market_data, "fetch_quote", return_value=quote):
            self.assertEqual(market_data.refresh(self.database, ["AAPL"])["updated"], 1)
        with db.connect(self.database) as connection:
            self.assertEqual(db.online_quotes(connection)[0]["price"], "100.25")

    def test_provider_error_preserves_previous_quote(self):
        market_data.save_key(self.database, "TESTKEY123")
        with patch.object(market_data, "fetch_quote", side_effect=ValueError("Sin datos")):
            result = market_data.refresh(self.database, ["AAPL"])
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["errors"][0]["ticker"], "AAPL")

    def test_quote_response_validated(self):
        from io import BytesIO
        payload = {"Global Quote": {"01. symbol": "AAPL", "05. price": "123.45",
                                    "07. latest trading day": "2026-01-02"}}
        with patch.object(market_data, "urlopen", return_value=BytesIO(json.dumps(payload).encode())):
            quote = market_data.fetch_quote("AAPL", "TESTKEY123")
        self.assertEqual(quote["price"], "123.45")
        self.assertEqual(quote["market_date"], "2026-01-02")

    def test_missing_then_oldest_quotes_are_requested_first(self):
        quotes = [
            dict(ticker="AAA", market_date="2026-12-31", fetched_at="2027-01-01T10:00:00+00:00"),
            dict(ticker="BBB", market_date="2026-12-30", fetched_at="2027-01-01T11:00:00+00:00")
        ]
        self.assertEqual(market_data.priority_order(["AAA", "BBB", "CCC", "CCC"], quotes),
                         ["CCC", "BBB", "AAA"])

    def test_missing_symbol_does_not_block_remaining_tickers(self):
        market_data.save_key(self.database, "TESTKEY123")
        def lookup(ticker, key):
            if ticker == "AAA":
                raise ValueError("Sin precio")
            return dict(ticker=ticker, price="10", market_date="2026-12-31",
                        fetched_at=db.timestamp(), source="Alpha Vantage")
        with patch.object(market_data, "fetch_quote", side_effect=lookup) as fetch:
            result = market_data.refresh(self.database, ["AAA", "BBB"])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(result["updated"], 1)
        self.assertEqual(result["errors"][0]["ticker"], "AAA")

    def test_rate_limit_reports_each_ticker_without_retries(self):
        market_data.save_key(self.database, "TESTKEY123")
        with patch.object(market_data, "fetch_quote", side_effect=market_data.RateLimitError("Límite")) as fetch:
            result = market_data.refresh(self.database, ["AAA", "BBB"])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(len(result["errors"]), 2)

    def test_refresh_jobs_do_not_start_duplicate_requests(self):
        import threading
        import time
        entered, release = threading.Event(), threading.Event()
        market_data.save_key(self.database, "TESTKEY123")
        def slow_refresh(database, tickers, progress):
            entered.set()
            release.wait(5)
            progress(1)
            return {"updated": 1, "errors": []}
        jobs = market_data.RefreshJobs()
        with patch.object(market_data, "refresh", side_effect=slow_refresh) as refresh:
            try:
                self.assertTrue(jobs.start(self.database, ["AAPL"])["active"])
                self.assertTrue(entered.wait(2))
                self.assertTrue(jobs.start(self.database, ["AAPL"])["active"])
            finally:
                release.set()
            for _ in range(100):
                if not jobs.status()["active"]:
                    break
                time.sleep(0.01)
            self.assertFalse(jobs.status()["active"])
            self.assertEqual(jobs.status()["updated"], 1)
            self.assertEqual(refresh.call_count, 1)

    def test_commissions_excluded_from_calculations(self):
        trades = [
            dict(ticker="AAPL", sequence=1, date="2026-01-01", type="Compra",
                 amount="100", price="10", quantity="10", fee="5"),
            dict(ticker="AAPL", sequence=2, date="2026-01-02", type="Venta",
                 amount="60", price="12", quantity="5", fee="3")
        ]
        positions, performance = portfolio.calculate(trades)
        self.assertEqual(positions[0]["cost"], 50)
        self.assertEqual(positions[0]["average_cost"], 10)
        self.assertEqual(performance["realized"], "10")


if __name__ == "__main__":
    unittest.main()
