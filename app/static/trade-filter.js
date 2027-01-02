function filterTrades(trades, type) {
  return trades.filter(trade => !type || trade.type === type);
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {filterTrades};
}
