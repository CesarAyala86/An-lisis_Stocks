const test = require('node:test');
const assert = require('node:assert/strict');
const {filterTrades} = require('../static/trade-filter.js');

const trades = [
  {type: 'Compra'}, {type: 'Venta'}, {type: 'Dividendo'},
  {type: 'Desdoblamiento'}, {type: 'Compra', void_date: '2026-01-01'}
];
test('todos conserva todos los tipos y no modifica el histórico', () => {
  assert.deepEqual(filterTrades(trades, ''), trades);
  filterTrades(trades, '').reverse();
  assert.equal(trades[0].type, 'Compra');
});
test('filtra por tipo e incluye los movimientos anulados', () => {
  assert.equal(filterTrades(trades, 'Compra').length, 2);
  assert.deepEqual(filterTrades(trades, 'Venta'), [trades[1]]);
  assert.deepEqual(filterTrades(trades, 'Dividendo'), [trades[2]]);
  assert.deepEqual(filterTrades([], 'Compra'), []);
});
