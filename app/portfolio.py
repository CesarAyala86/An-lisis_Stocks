"""Reconstrucción del portafolio a partir de movimientos inmutables."""
from decimal import Decimal, InvalidOperation


def positive(value, field):
    if len(str(value)) > 100:
        raise ValueError(f"{field} excede la precisión admitida")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} inválido") from None
    if not number.is_finite() or number <= 0:
        raise ValueError(f"{field} debe ser positivo y finito")
    if number.adjusted() < -12 or number.adjusted() > 18 or len(number.as_tuple().digits) > 40:
        raise ValueError(f"{field} excede el rango admitido")
    return number


def calculate(trades):
    result = {}
    realized = Decimal(0)
    dividends = Decimal(0)
    for trade in sorted(trades, key=lambda t: (t["date"], t["sequence"])):
        ticker = trade["ticker"]
        position = result.setdefault(ticker, {
            "ticker": ticker, "quantity": Decimal(0), "cost": Decimal(0),
        })
        amount = positive(trade["amount"], "Importe")
        price = positive(trade["price"], "Precio") if trade.get("price") else None
        quantity = (positive(trade["quantity"], "Cantidad") if trade.get("quantity")
                    else amount / price if price else None)
        if trade["type"] in ("Dividendo", "Desdoblamiento"):
            if position["cost"] <= 0:
                raise ValueError(f"No existe posición abierta en {ticker} en esa fecha")
            if trade["type"] == "Desdoblamiento" and position["quantity"] is not None:
                position["quantity"] *= amount
            elif trade["type"] == "Dividendo":
                dividends += amount
        elif trade["type"] == "Compra":
            position["cost"] += amount
            if position["quantity"] is None or quantity is None:
                position["quantity"] = None
            else:
                position["quantity"] += quantity
        elif trade["type"] == "Venta":
            if position["cost"] <= 0:
                raise ValueError(f"No existe posición abierta en {ticker} en esa fecha")
            previous_cost = position["cost"]
            if trade.get("close"):
                if position["quantity"] is not None and quantity is not None:
                    tolerance = max(abs(quantity), abs(position["quantity"])) * Decimal("1e-24")
                    if abs(quantity - position["quantity"]) > tolerance:
                        raise ValueError("El precio y el importe no coinciden con el cierre completo")
                position.update(quantity=Decimal(0), cost=Decimal(0))
            else:
                held = position["quantity"]
                if held is None or quantity is None:
                    raise ValueError("Una venta parcial requiere precios de ejecución conocidos")
                tolerance = max(abs(quantity), abs(held)) * Decimal("1e-24")
                if quantity - held > tolerance:
                    raise ValueError(f"La venta supera la posición de {ticker}")
                quantity = min(quantity, held)
                position["cost"] -= position["cost"] / held * quantity
                position["quantity"] -= quantity
                if position["quantity"] <= tolerance:
                    position.update(quantity=Decimal(0), cost=Decimal(0))
            allocated_cost = previous_cost - position["cost"]
            realized += amount - allocated_cost
        else:
            raise ValueError("Tipo de movimiento inválido")
    open_positions = [p for p in result.values() if p["cost"] > 0]
    for position in open_positions:
        quantity = position["quantity"]
        position["average_cost"] = position["cost"] / quantity if quantity else None
    return (open_positions, {"realized": str(realized), "dividends": str(dividends)})


def positions(trades):
    return calculate(trades)[0]


def serialize(position):
    return {key: str(value) if isinstance(value, Decimal) else value
            for key, value in position.items()}


def performance(trades):
    """Resultados realizados en USD, sin impuestos ni conversión de moneda."""
    return calculate(trades)[1]


def cash_ledger(trades):
    """Los dividendos y ventas quedan en efectivo hasta la siguiente compra."""
    dividend_cash = sale_cash = contributed = received = reinvested = Decimal(0)
    flows, funding = {}, {}
    ordered = sorted(enumerate(trades), key=lambda item: (item[1]["date"], item[1].get("sequence", item[0])))
    for _, trade in ordered:
        amount = positive(trade["amount"], "Importe")
        day = trade["date"]
        if trade["type"] == "Dividendo":
            dividend_cash += amount
            received += amount
        elif trade["type"] == "Venta":
            sale_cash += amount
        elif trade["type"] == "Compra":
            requested = trade.get("dividend_funding")
            if requested in (None, ""):
                from_dividends = min(dividend_cash, amount)
            else:
                from_dividends = Decimal(str(requested))
                if not from_dividends.is_finite() or from_dividends < 0 or from_dividends > min(dividend_cash, amount):
                    raise ValueError("La reinversión supera el dividendo disponible o el importe de compra")
            dividend_cash -= from_dividends
            remaining = amount - from_dividends
            from_sales = min(sale_cash, remaining)
            sale_cash -= from_sales
            external = remaining - from_sales
            contributed += external
            reinvested += from_dividends
            if external:
                flows[day] = flows.get(day, Decimal(0)) - external
            if trade.get("id"):
                funding[trade["id"]] = {"dividends": str(from_dividends), "sales": str(from_sales),
                                        "external": str(external)}
    return {"dividend_cash": dividend_cash, "sale_cash": sale_cash, "contributed": contributed,
            "received": received, "reinvested": reinvested, "flows": flows, "funding": funding}


def cash_summary(ledger):
    return {key: str(ledger[key]) for key in ("dividend_cash", "sale_cash", "contributed", "received", "reinvested")}


def annualized_return(trades, positions, quotes, as_of):
    """Tasa interna de retorno anual ponderada por dinero, base días/365."""
    import math
    from datetime import date

    def unavailable(reason):
        return {"rate": None, "date": as_of.isoformat(), "reason": reason}

    by_ticker = {quote["ticker"]: quote for quote in quotes}
    if not trades:
        return unavailable("No hay movimientos")
    ledger = cash_ledger(trades)
    terminal = ledger["dividend_cash"] + ledger["sale_cash"]
    for position in positions:
        quote = by_ticker.get(position["ticker"])
        if position["quantity"] is None or not quote:
            return unavailable("Faltan cantidades o precios de mercado")
        if date.fromisoformat(quote["market_date"]) > as_of:
            return unavailable("Hay precios posteriores a la fecha de valoración")
        terminal += position["quantity"] * positive(quote["price"], "Precio")

    if any(date.fromisoformat(trade["date"]) > as_of for trade in trades):
        return unavailable("Hay movimientos posteriores a la valoración")
    flows = {date.fromisoformat(day): value for day, value in ledger["flows"].items()}
    flows[as_of] = flows.get(as_of, Decimal(0)) + terminal
    flows = {day: value for day, value in flows.items() if value}
    if len(flows) < 2 or not any(v < 0 for v in flows.values()) or not any(v > 0 for v in flows.values()):
        return unavailable("Se requieren flujos positivos y negativos en fechas distintas")
    origin = min(flows)
    terms = [((day - origin).days / 365, float(value)) for day, value in sorted(flows.items())]

    # Trabajar con log(1 + tasa) permite tasas negativas mayores que -100 %.
    def npv(log_rate):
        exponents = [-years * log_rate for years, _ in terms]
        shift = max(exponents)
        return math.fsum(value * math.exp(exponent - shift)
                         for (_, value), exponent in zip(terms, exponents))

    roots = []
    left, previous = -20.0, npv(-20.0)
    for index in range(1, 801):
        right = -20.0 + index * 0.05
        current = npv(right)
        if previous == 0:
            roots.append(left)
        elif current == 0:
            roots.append(right)
        elif (previous < 0) != (current < 0):
            lo, hi, flo = left, right, previous
            for _ in range(80):
                mid = (lo + hi) / 2
                fm = npv(mid)
                if (flo < 0) == (fm < 0):
                    lo, flo = mid, fm
                else:
                    hi = mid
            roots.append((lo + hi) / 2)
        left, previous = right, current
    unique = []
    for root in roots:
        if not unique or abs(root - unique[-1]) > 1e-7:
            unique.append(root)
    if len(unique) != 1:
        return unavailable("La tasa no tiene una solución única en el rango calculado")
    return {"rate": math.expm1(unique[0]), "date": as_of.isoformat(), "reason": None}
