"""Consulta explícita de precios de cierre de Alpha Vantage."""
import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from . import db, portfolio


def key_path(database):
    return Path(database).parent / "alphavantage.key"


def read_key(database):
    if os.environ.get("ALPHAVANTAGE_API_KEY"):
        return os.environ["ALPHAVANTAGE_API_KEY"].strip()
    try:
        return key_path(database).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def save_key(database, key):
    key = str(key).strip()
    if not re.fullmatch(r"[A-Za-z0-9]{8,64}", key):
        raise ValueError("La clave debe contener entre 8 y 64 letras o números")
    path = key_path(database)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        f.write(key)
    try:
        temporary.chmod(0o600)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class RateLimitError(ValueError):
    pass


def fetch_quote(ticker, key):
    query = urlencode({"function": "GLOBAL_QUOTE", "symbol": ticker, "apikey": key})
    try:
        with urlopen("https://www.alphavantage.co/query?" + query, timeout=12) as response:
            payload = json.loads(response.read(100_000))
    except HTTPError as error:
        if error.code == 429:
            raise RateLimitError("Alpha Vantage alcanzó su límite de consultas") from None
        raise ValueError("Alpha Vantage devolvió un error HTTP") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise ValueError("No se pudo consultar Alpha Vantage") from None
    if not isinstance(payload, dict):
        raise ValueError("Respuesta del proveedor inválida")
    message = str(payload.get("Information", "")) + " " + str(payload.get("Note", ""))
    if any(term in message.lower() for term in ("rate limit", "requests per day", "call frequency", "too many requests")):
        raise RateLimitError("Alpha Vantage alcanzó su límite de consultas")
    quote = payload.get("Global Quote", {})
    if not quote:
        raise ValueError("Alpha Vantage no devolvió un precio para este ticker")
    if quote.get("01. symbol", "").upper() != ticker:
        raise ValueError("El símbolo devuelto no coincide")
    price = portfolio.positive(quote.get("05. price"), "Precio")
    try:
        market_date = date.fromisoformat(quote["07. latest trading day"]).isoformat()
    except (KeyError, ValueError):
        raise ValueError("Fecha de mercado inválida") from None
    return {"ticker": ticker, "price": str(price), "market_date": market_date,
            "fetched_at": db.timestamp(), "source": "Alpha Vantage"}


def priority_order(tickers, quotes):
    by_ticker = {quote["ticker"]: quote for quote in quotes}
    def priority(ticker):
        quote = by_ticker.get(ticker)
        return (0, "", "", ticker) if not quote else (
            1, quote["market_date"], quote["fetched_at"], ticker)
    return sorted(set(tickers), key=priority)


def refresh(database, tickers, progress=None):
    key = read_key(database)
    if not key:
        raise ValueError("Configura primero la clave de Alpha Vantage")
    with db.connect(database) as connection:
        ordered = priority_order(tickers, db.online_quotes(connection))
    successes, errors = [], []
    for ticker in ordered:
        try:
            successes.append(fetch_quote(ticker, key))
        except ValueError as error:
            errors.append({"ticker": ticker, "error": str(error)})
            if isinstance(error, RateLimitError):
                if progress:
                    progress(len(successes) + len(errors))
                break
        if progress:
            progress(len(successes) + len(errors))
    with db.connect(database) as connection:
        for quote in successes:
            connection.execute("""INSERT OR REPLACE INTO online_quotes
                (ticker, price, market_date, fetched_at, source) VALUES
                (:ticker, :price, :market_date, :fetched_at, :source)""", quote)
    return {"updated": len(successes), "errors": errors}

class RefreshJobs:
    """Una consulta por vez, con estado consultable mientras vive el servidor."""
    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.state = {"active": False, "completed": 0, "total": 0}

    def status(self):
        with self.lock:
            return dict(self.state)

    def start(self, database, tickers):
        import threading
        if not read_key(database):
            raise ValueError("Configura primero la clave de Alpha Vantage")
        with self.lock:
            if self.state["active"]:
                return dict(self.state)
            self.state = {"active": True, "completed": 0, "total": len(set(tickers))}
            initial = dict(self.state)
        def progress(count):
            with self.lock:
                self.state["completed"] = count
        def work():
            try:
                result = refresh(database, tickers, progress)
                with self.lock:
                    self.state.update(result)
            except Exception:
                with self.lock:
                    self.state["error"] = "La consulta no pudo completarse"
            finally:
                with self.lock:
                    self.state["active"] = False
        threading.Thread(target=work, daemon=True).start()
        return initial
