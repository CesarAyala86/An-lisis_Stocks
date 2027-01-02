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


def fetch_quote(ticker, key):
    query = urlencode({"function": "GLOBAL_QUOTE", "symbol": ticker, "apikey": key})
    try:
        with urlopen("https://www.alphavantage.co/query?" + query, timeout=12) as response:
            payload = json.loads(response.read(100_000))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        raise ValueError("No se pudo consultar Alpha Vantage") from None
    quote = payload.get("Global Quote", {})
    if not quote:
        raise ValueError("Proveedor sin datos o límite de consultas alcanzado")
    if quote.get("01. symbol", "").upper() != ticker:
        raise ValueError("El símbolo devuelto no coincide")
    price = portfolio.positive(quote.get("05. price"), "Precio")
    try:
        market_date = date.fromisoformat(quote["07. latest trading day"]).isoformat()
    except (KeyError, ValueError):
        raise ValueError("Fecha de mercado inválida") from None
    return {"ticker": ticker, "price": str(price), "market_date": market_date,
            "fetched_at": db.timestamp(), "source": "Alpha Vantage"}


def refresh(database, tickers):
    key = read_key(database)
    if not key:
        raise ValueError("Configura primero la clave de Alpha Vantage")
    successes, errors = [], []
    for ticker in sorted(set(tickers)):
        try:
            successes.append(fetch_quote(ticker, key))
        except ValueError as error:
            errors.append({"ticker": ticker, "error": str(error)})
            if "límite" in str(error):
                break
    with db.connect(database) as connection:
        for quote in successes:
            connection.execute("""INSERT OR REPLACE INTO online_quotes
                (ticker, price, market_date, fetched_at, source) VALUES
                (:ticker, :price, :market_date, :fetched_at, :source)""", quote)
    return {"updated": len(successes), "errors": errors}
