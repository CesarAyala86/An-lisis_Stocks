"""Servidor HTTP local. Ejecutar con python3 -m app.server desde desarrollo."""
import argparse
import json
import re
import secrets
import sqlite3
import tempfile
import uuid
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import db, portfolio, research

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).parent / "static"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
CATALOG = json.loads((ROOT / "constituyentes.js").read_text(encoding="utf-8")
                     .removeprefix("const constituents = ").strip().removesuffix(";"))
TOKEN = secrets.token_urlsafe(32)


def ticker(value):
    value = str(value).strip().upper()
    if not re.fullmatch(r"[A-Z0-9.^=/-]{1,20}", value):
        raise ValueError("Ticker inválido")
    return value


def add_trade(connection, data, legacy=False):
    symbol = ticker(data.get("ticker", ""))
    if not legacy and symbol not in CATALOG:
        raise ValueError("Ticker fuera del catálogo local S&P 500")
    day = date.fromisoformat(data.get("date", "")).isoformat()
    kind = data.get("type")
    if kind not in ("Compra", "Venta"):
        raise ValueError("Tipo de movimiento inválido")
    amount = data.get("amount")
    if amount is None and legacy:
        amount = portfolio.positive(data.get("qty"), "Cantidad") * portfolio.positive(data.get("price"), "Precio")
    amount = str(portfolio.positive(amount, "Importe"))
    price = str(portfolio.positive(data["price"], "Precio")) if data.get("price") is not None else None
    if legacy and data.get("qty") is not None:
        quantity = portfolio.positive(data["qty"], "Cantidad histórica")
        if price is None or abs(quantity * portfolio.positive(price, "Precio") - portfolio.positive(amount, "Importe")) > portfolio.Decimal("0.000001"):
            raise ValueError("Cantidad, precio e importe históricos inconsistentes")
    fee = str(data.get("fee") or 0) if legacy else "0"
    if fee != "0":
        portfolio.positive(fee, "Comisión histórica")
    close = data.get("close", False)
    if type(close) is not bool or (close and kind != "Venta"):
        raise ValueError("Indicador de cierre inválido")
    identifier = str(data.get("id") or uuid.uuid4()) if legacy else str(uuid.uuid4())
    connection.execute("""
        INSERT INTO trades(id,date,ticker,type,amount,price,close,fee)
        VALUES (?,?,?,?,?,?,?,?)
    """, (identifier, day, symbol, kind, amount, price, int(close), fee))
    portfolio.positions(db.trades(connection))
    db.event(connection, "trade.imported" if legacy else "trade.created", identifier)
    return identifier


def import_legacy(connection, data):
    if data.get("version") != 1:
        raise ValueError("Se esperaba un respaldo JSON del prototipo")
    groups = ("trades", "analyses", "news", "decisions")
    if not all(isinstance(data.get(group), list) for group in groups):
        raise ValueError("El respaldo debe contener movimientos, análisis, noticias y evaluaciones")
    for trade in sorted(data["trades"], key=lambda item: item["date"]):
        add_trade(connection, trade, legacy=True)
    for group, chapter in (("analyses", "valoracion"), ("news", "noticias"), ("decisions", "evaluacion")):
        for record in sorted(data[group], key=lambda item: item["date"]):
            identifier = "legacy-" + str(record["id"])
            payload = {
                "ticker": ticker(record["ticker"]), "chapter": chapter,
                "cutoff": record["date"], "title": record.get("title") or chapter,
                "notes": record.get("notes") or record.get("view") or "Registro importado",
                "method": record.get("method", ""),
                "sources": record.get("url", ""),
                "market_price": record.get("market"),
                "target_price": record.get("target"),
                "legacy_record": record,
            }
            research.create(connection, payload, legacy_id=identifier)
    return sum(len(data[group]) for group in groups)


class Handler(BaseHTTPRequestHandler):
    server_version = "SeguimientoLocal/" + VERSION

    def send(self, status, body, content_type="application/json; charset=utf-8", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; frame-ancestors 'none'")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def allowed_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.allowed_host():
            return self.send(403, {"error": "Host inválido"})
        path = urlparse(self.path).path
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            name, content_type = files[path]
            return self.send(200, (STATIC / name).read_bytes(), content_type)
        if path == "/api/state":
            with db.connect(self.server.database) as connection:
                trades = db.trades(connection)
                positions = [portfolio.serialize(p) for p in portfolio.positions(trades)]
                return self.send(200, {"version": VERSION, "token": TOKEN, "catalog": CATALOG, "chapters": research.CHAPTERS,
                                       "trades": trades, "positions": positions,
                                       "studies": db.studies(connection)})
        if path == "/api/backup":
            with tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "seguimiento.sqlite3"
                with db.connect(self.server.database) as source, sqlite3.connect(target) as dest:
                    source.backup(dest)
                return self.send(200, target.read_bytes(), "application/octet-stream",
                                 {"Content-Disposition": 'attachment; filename="seguimiento.sqlite3"'})
        return self.send(404, {"error": "Ruta inexistente"})

    def do_POST(self):
        if not self.allowed_host() or self.headers.get("X-Local-Token") != TOKEN:
            return self.send(403, {"error": "Solicitud no autorizada"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 10_000_000:
                raise ValueError("Tamaño de solicitud inválido")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Se esperaba un objeto JSON")
            path = urlparse(self.path).path
            with db.connect(self.server.database) as connection:
                connection.execute("BEGIN IMMEDIATE")
                if path == "/api/trades":
                    identifier = add_trade(connection, data)
                elif path == "/api/studies":
                    data["ticker"] = ticker(data.get("ticker", ""))
                    identifier = research.create(connection, data)
                elif path.startswith("/api/approve/"):
                    identifier = path.rsplit("/", 1)[-1]
                    research.approve(connection, identifier, data)
                elif path == "/api/import-trades":
                    identifier = import_legacy(connection, data)
                else:
                    return self.send(404, {"error": "Ruta inexistente"})
            return self.send(200, {"ok": True, "id": identifier})
        except (ValueError, TypeError, KeyError, sqlite3.Error) as error:
            return self.send(400, {"error": str(error)})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--database", type=Path, default=ROOT / "datos/privados/seguimiento.sqlite3")
    args = parser.parse_args()
    db.initialize(args.database)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.database = args.database
    print(f"Abre http://127.0.0.1:{server.server_port} en tu navegador. Ctrl+C para salir.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
