"""Instrumentos cotizados adicionales al catálogo de acciones."""

FUNDS = {
    "SPY5.L": {"name": "State Street SPDR S&P 500 UCITS ETF", "provider": "SPY5.LON", "type": "ETF", "exchange": "LSE"},
    "CNDX.L": {"name": "iShares NASDAQ 100 UCITS ETF", "provider": "CNDX.LON", "type": "ETF", "exchange": "LSE"},
    "IEFA": {"name": "iShares Core MSCI EAFE ETF", "provider": "IEFA", "type": "ETF", "exchange": "Cboe BZX"},
    "ILF": {"name": "iShares Latin America 40 ETF", "provider": "ILF", "type": "ETF", "exchange": "NYSE Arca"},
    "TIP": {"name": "iShares TIPS Bond ETF", "provider": "TIP", "type": "ETF", "exchange": "NYSE Arca"},
    "SLV": {"name": "iShares Silver Trust", "provider": "SLV", "type": "Trust", "exchange": "NYSE Arca"},
    "GLD": {"name": "SPDR Gold Shares", "provider": "GLD", "type": "Trust", "exchange": "NYSE Arca"},
}
ALIASES = {"ILF.US": "ILF", "IEFA.US": "IEFA", "TIP.US": "TIP", "SLV.US": "SLV",
           "GLD.US": "GLD", "SPY5.LON": "SPY5.L", "CNDX.LON": "CNDX.L"}


def canonical(symbol):
    return ALIASES.get(symbol, symbol)


def provider_symbol(symbol):
    return FUNDS.get(symbol, {}).get("provider", symbol)
