"""Servidor HTTP local. Ejecutar con python3 -m app.server desde desarrollo."""
import argparse
import hashlib
import json
import re
import secrets
import sqlite3
import subprocess
import tempfile
import uuid
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import db, portfolio, research, releases, market_data

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).parent / "static"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
CATALOG = json.loads((ROOT / "constituyentes.js").read_text(encoding="utf-8")
                     .removeprefix("const constituents = ").strip().removesuffix(";"))
TOKEN = secrets.token_urlsafe(32)

def local_today():
    return datetime.now(timezone(timedelta(hours=-5))).date()

def add_quote(connection, data, study_id):
    source = str(data.get("quote_source") or "").strip()
    if not source:
        raise ValueError("Indica la fuente del precio de mercado")
    price = portfolio.positive(data["market_price"], "Precio")
    if date.fromisoformat(data["cutoff"]) > local_today():
        raise ValueError("La fecha de cotización no puede ser futura")
    connection.execute("INSERT INTO quotes VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (str(uuid.uuid4()), data["ticker"], date.fromisoformat(data["cutoff"]).isoformat(),
                        str(price), source, 0, study_id))


def void_trade(connection, data):
    identifier = str(data.get("id") or "")
    reason = str(data.get("reason") or "").strip()
    if not reason or data.get("confirmed") is not True:
        raise ValueError("Confirma la corrección e indica el motivo")
    if not connection.execute("SELECT 1 FROM trades WHERE id = ?", (identifier,)).fetchone():
        raise ValueError("Movimiento inexistente")
    connection.execute("INSERT INTO voids VALUES (?, ?, ?)", (identifier, db.timestamp(), reason))
    portfolio.positions(db.trades(connection))
    portfolio.cash_ledger(db.trades(connection))
    db.event(connection, "trade.voided", identifier)
    return identifier


class LocalServer(ThreadingHTTPServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.market_jobs = market_data.RefreshJobs()

    def release_status(self):
        if self.mode == "production":
            manifest, _ = releases.verify(self.manifest, self.repository)
            published = [{key: item[key] for key in ("version", "commit", "tag", "date", "source")}
                         for item, _ in self.available_releases()]
            return {"mode": self.mode, "approved": True, "clean": True,
                    "commit": manifest["commit"], "releases": published}
        result = releases.status(ROOT, self.release_dir, self.startup, self.repository)
        return {**result, "mode": self.mode}

    def code_commit(self):
        status = self.release_status()
        if not status["clean"]:
            raise ValueError("Confirma los cambios en Git y reinicia el aplicativo")
        return status["commit"]

    def sync_methods(self):
        if self.mode != "production" or not self.governance.exists():
            return
        approved_commits = {manifest["commit"] for manifest, _ in self.available_releases()}
        with db.connect(self.governance) as source, db.connect(self.database) as target:
            for method in db.methods(source):
                if method["reviewer"] and method["code_commit"] in approved_commits:
                    target.execute("INSERT OR IGNORE INTO methods VALUES (?, ?, ?, ?, ?, ?)",
                                   tuple(method[k] for k in ("id", "name", "revision", "description", "code_commit", "created")))
                    target.execute("INSERT OR IGNORE INTO method_approvals VALUES (?, ?, ?, ?)",
                                   tuple(method[k] for k in ("id", "reviewer", "approved_at", "approval_comment")))

    def available_releases(self):
        return releases.installed(self.release_dir, self.repository)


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
    if date.fromisoformat(day) > local_today():
        raise ValueError("La fecha del movimiento no puede ser futura")
    kind = data.get("type")
    if kind not in ("Compra", "Venta", "Dividendo", "Desdoblamiento"):
        raise ValueError("Tipo de movimiento inválido")
    price = str(portfolio.positive(data["price"], "Precio")) if data.get("price") not in (None, "") else None
    raw_quantity = data.get("quantity") if not legacy else data.get("qty")
    quantity = None
    if raw_quantity not in (None, ""):
        if kind not in ("Compra", "Venta") or price is None:
            raise ValueError("La cantidad de acciones requiere compra o venta y precio unitario")
        quantity = portfolio.positive(raw_quantity, "Cantidad")
    if not legacy and kind == "Compra" and (quantity is None or price is None):
        raise ValueError("Toda compra requiere cantidad de acciones y precio unitario")
    amount = data.get("amount")
    if quantity is not None:
        calculated = quantity * portfolio.positive(price, "Precio")
        tolerance = portfolio.Decimal("0.000001" if legacy else "0.00000001")
        if amount not in (None, "") and abs(portfolio.positive(amount, "Importe") - calculated) > tolerance:
            raise ValueError("Cantidad, precio e importe inconsistentes")
        if amount in (None, ""):
            amount = calculated
    amount = str(portfolio.positive(amount, "Importe"))
    if kind in ("Dividendo", "Desdoblamiento") and price is not None:
        raise ValueError("Dividendos y desdoblamientos no admiten precio unitario")
    fee = str(data.get("fee") or 0) if legacy else "0"
    if fee != "0":
        portfolio.positive(fee, "Comisión histórica")
    close = data.get("close", False)
    if type(close) is not bool or (close and kind != "Venta"):
        raise ValueError("Indicador de cierre inválido")
    dividend_funding = data.get("dividend_funding") if not legacy else None
    if dividend_funding not in (None, ""):
        if kind != "Compra":
            raise ValueError("Solo las compras admiten reinversión de dividendos")
        try:
            value = portfolio.Decimal(str(dividend_funding))
            if not value.is_finite() or value < 0 or value > portfolio.Decimal(amount):
                raise ValueError()
        except (ValueError, ArithmeticError):
            raise ValueError("Importe de reinversión inválido") from None
        dividend_funding = str(value)
    else:
        dividend_funding = None
    identifier = str(data.get("id") or uuid.uuid4()) if legacy else str(uuid.uuid4())
    connection.execute("""
        INSERT INTO trades(id,date,ticker,type,amount,price,close,fee,quantity,dividend_funding)
        VALUES (?,?,?,?,?,?,?,?,?,?)
    """, (identifier, day, symbol, kind, amount, price, int(close), fee,
          str(quantity) if quantity is not None else None, dividend_funding))
    portfolio.positions(db.trades(connection))
    portfolio.cash_ledger(db.trades(connection))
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
        if self.server.mode == "production":
            try:
                releases.verify(self.server.manifest, self.server.repository)
            except (ValueError, OSError, KeyError):
                return self.send(503, {"error": "La publicación aprobada no supera la verificación"})
        path = urlparse(self.path).path
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            name, content_type = files[path]
            return self.send(200, (STATIC / name).read_bytes(), content_type)
        if path == "/api/market-status":
            return self.send(200, self.server.market_jobs.status())
        if path == "/api/governance":
            return self.send(200, self.server.release_status())
        if path == "/api/state":
            self.server.sync_methods()
            with db.connect(self.server.database) as connection:
                trades = db.trades(connection)
                raw_positions = portfolio.positions(trades)
                positions = [portfolio.serialize(p) for p in raw_positions]
                online_quotes = db.online_quotes(connection)
                ledger = portfolio.cash_ledger(trades)
                annualized = portfolio.annualized_return(trades, raw_positions, online_quotes, local_today())
                governance = self.server.release_status()
                quotes = [dict(row) for row in connection.execute(
                    "SELECT * FROM quotes WHERE verified = 1 ORDER BY date DESC, rowid DESC")]
                return self.send(200, {"version": VERSION, "token": TOKEN, "catalog": CATALOG, "chapters": research.CHAPTERS,
                                       "trades": db.trade_history(connection), "positions": positions,
                                       "performance": portfolio.performance(trades),
                                       "studies": db.studies(connection), "methods": db.methods(connection),
                                       "quotes": quotes, "online_quotes": online_quotes, "annualized": annualized,
                                       "cash": portfolio.cash_summary(ledger), "funding": ledger["funding"],
                                       "market_configured": bool(market_data.read_key(self.server.database)),
                                       "governance": governance})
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
            if self.server.mode == "production":
                releases.verify(self.server.manifest, self.server.repository)
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 10_000_000:
                raise ValueError("Tamaño de solicitud inválido")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Se esperaba un objeto JSON")
            path = urlparse(self.path).path
            self.server.sync_methods()
            governance = self.server.release_status()
            if path == "/api/market-key":
                market_data.save_key(self.server.database, data.get("key", ""))
                return self.send(200, {"ok": True})
            if path == "/api/market-refresh":
                with db.connect(self.server.database) as connection:
                    tickers = [p["ticker"] for p in portfolio.positions(db.trades(connection))]
                return self.send(200, self.server.market_jobs.start(self.server.database, tickers))
            if path == "/api/publish":
                if self.server.mode != "development":
                    raise ValueError("Solo desarrollo puede publicar código")
                raise ValueError("La publicación se realiza en GitHub. Usa run.py sync con una versión etiquetada.")
            with db.connect(self.server.database) as connection:
                connection.execute("BEGIN IMMEDIATE")
                request_id = self.headers.get("X-Request-ID", "")
                if not re.fullmatch(r"[a-f0-9-]{36}", request_id):
                    raise ValueError("Identificador de solicitud inválido")
                import hashlib
                fingerprint = hashlib.sha256((path + json.dumps(data, sort_keys=True)).encode()).hexdigest()
                prior = connection.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
                if prior:
                    if prior["fingerprint"] != fingerprint:
                        raise ValueError("Identificador reutilizado con datos distintos")
                    return self.send(200, json.loads(prior["response"]))
                if path == "/api/trades":
                    identifier = add_trade(connection, data)
                elif path == "/api/void":
                    identifier = void_trade(connection, data)
                elif path == "/api/studies":
                    data["ticker"] = ticker(data.get("ticker", ""))
                    if date.fromisoformat(data.get("cutoff", "")) > local_today():
                        raise ValueError("La fecha de corte no puede ser futura")
                    data["code_version"] = self.server.code_commit()
                    identifier = research.create(connection, data, require_method=self.server.mode == "production")
                    if data.get("chapter") == "mercado" and data.get("market_price"):
                        add_quote(connection, data, identifier)
                elif path == "/api/methods":
                    if self.server.mode != "development" or not governance["clean"]:
                        raise ValueError("Crea metodologías desde un commit limpio en desarrollo")
                    identifier = research.create_method(connection, data, self.server.code_commit())
                elif path.startswith("/api/method-approve/"):
                    if self.server.mode != "development":
                        raise ValueError("Aprueba metodologías desde desarrollo")
                    identifier = path.rsplit("/", 1)[-1]
                    method = connection.execute("SELECT code_commit FROM methods WHERE id = ?", (identifier,)).fetchone()
                    if not method or method["code_commit"] not in {r["commit"] for r in governance["releases"]}:
                        raise ValueError("El código de la metodología debe pertenecer a una publicación aprobada")
                    research.approve_method(connection, identifier, data)
                elif path.startswith("/api/approve/"):
                    identifier = path.rsplit("/", 1)[-1]
                    row = connection.execute("SELECT content FROM studies WHERE id = ?", (identifier,)).fetchone()
                    approved_commits = {r["commit"] for r in governance["releases"]}
                    if not row or json.loads(row["content"]).get("code_version") not in approved_commits:
                        raise ValueError("La revisión requiere código de una publicación aprobada")
                    research.approve(connection, identifier, data)
                    connection.execute("UPDATE quotes SET verified = 1 WHERE study_id = ?", (identifier,))
                elif path == "/api/import-trades":
                    identifier = import_legacy(connection, data)
                else:
                    return self.send(404, {"error": "Ruta inexistente"})
                response = {"ok": True, "id": identifier}
                connection.execute("INSERT INTO requests VALUES (?, ?, ?)",
                                   (request_id, fingerprint, json.dumps(response)))
            return self.send(200, response)
        except (ValueError, TypeError, KeyError, sqlite3.Error, OSError, subprocess.SubprocessError) as error:
            return self.send(400, {"error": str(error)})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--mode", choices=("development", "production"), default="development")
    parser.add_argument("--release-manifest", type=Path)
    parser.add_argument("--release-repository", type=Path)
    parser.add_argument("--governance", type=Path)
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    startup = releases.source_state(ROOT) if args.mode == "development" else None
    release_dir = ROOT / "datos/privados/releases"
    if args.mode == "production":
        if not args.release_manifest or not args.release_repository or not args.governance or not args.database:
            parser.error("Producción requiere una publicación aprobada y bases explícitas")
        manifest, snapshot = releases.verify(args.release_manifest, args.release_repository)
        releases.verify_remote(manifest, args.release_repository)
        if snapshot.resolve() != ROOT:
            parser.error("El código no corresponde a la publicación aprobada")
        startup = {"commit": manifest["commit"], "clean": True}
        release_dir = args.release_manifest.resolve().parent.parent
    if args.database is None:
        args.database = ROOT / "datos/privados/seguimiento.sqlite3"
    db.initialize(args.database)
    server = LocalServer(("127.0.0.1", args.port), Handler)
    server.database = args.database
    server.mode = args.mode
    server.startup = startup
    server.release_dir = release_dir
    server.repository = args.release_repository if args.mode == "production" else ROOT
    server.manifest = args.release_manifest
    server.governance = args.governance
    print(f"Abre http://127.0.0.1:{server.server_port} en tu navegador. Ctrl+C para salir.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
