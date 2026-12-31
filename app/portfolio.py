"""Reconstrucción del portafolio a partir de movimientos inmutables."""
from decimal import Decimal, InvalidOperation


def positive(value, field):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} inválido") from None
    if not number.is_finite() or number <= 0:
        raise ValueError(f"{field} debe ser positivo y finito")
    return number


def positions(trades):
    result = {}
    for trade in sorted(trades, key=lambda t: (t["date"], t["sequence"])):
        ticker = trade["ticker"]
        position = result.setdefault(ticker, {
            "ticker": ticker, "quantity": Decimal(0), "cost": Decimal(0),
        })
        amount = positive(trade["amount"], "Importe")
        price = positive(trade["price"], "Precio") if trade.get("price") else None
        quantity = amount / price if price else None
        if trade["type"] == "Compra":
            position["cost"] += amount + Decimal(str(trade.get("fee", 0)))
            if position["quantity"] is None or quantity is None:
                position["quantity"] = None
            else:
                position["quantity"] += quantity
        elif trade["type"] == "Venta":
            if position["cost"] <= 0:
                raise ValueError(f"No existe posición abierta en {ticker} en esa fecha")
            if trade.get("close"):
                position.update(quantity=Decimal(0), cost=Decimal(0))
            else:
                held = position["quantity"]
                if held is None or quantity is None:
                    raise ValueError("Una venta parcial requiere precios de ejecución conocidos")
                if quantity > held and quantity - held > Decimal("0.00000001"):
                    raise ValueError(f"La venta supera la posición de {ticker}")
                quantity = min(quantity, held)
                position["cost"] -= position["cost"] / held * quantity
                position["quantity"] -= quantity
                if position["quantity"] <= Decimal("0.00000001"):
                    position.update(quantity=Decimal(0), cost=Decimal(0))
        else:
            raise ValueError("Tipo de movimiento inválido")
    return [p for p in result.values() if p["cost"] > 0]


def serialize(position):
    return {key: str(value) if isinstance(value, Decimal) else value
            for key, value in position.items()}
