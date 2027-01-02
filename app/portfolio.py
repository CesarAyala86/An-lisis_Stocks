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
                dividends += amount - Decimal(trade.get("fee", "0"))
        elif trade["type"] == "Compra":
            position["cost"] += amount + Decimal(str(trade.get("fee", 0)))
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
            realized += amount - Decimal(trade.get("fee", "0")) - allocated_cost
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
