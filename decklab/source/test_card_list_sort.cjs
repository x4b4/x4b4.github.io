const assert = require('node:assert/strict');
const L = require('../engine.js');
const dates = ['2026-12-24','2026-12-20','2026-12-25'];
const deck = (id, event, placement) => ({id, event, placement});
const rows = [
  deck(5,0,'Winner'), deck(2,0,'Winner'), deck(4,1,'1st Place'),
  deck(1,2,'Top 4'), deck(6,0,'3rd Place'), deck(10,1,'Runner-Up'),
  deck(8,2,'Not ranked 1'), deck(9,1,''), deck(7,0,'Standing 4'),
  deck(11,2,'Top 8'), deck(12,2,'Top 4')
];
const ev = d => ({date: dates[d.event]});
const ids = rs => rs.map(d=>d.id);
assert.deepEqual(ids(L.sortCardLists(rows,ev)), [8,1,12,11,2,5,6,7,4,10,9]);
assert.deepEqual(ids(L.sortCardLists(rows,ev,'finish')), [2,5,4,10,6,1,12,7,11,8,9]);
assert.deepEqual(ids(L.sortCardLists(rows,ev,'invalid')), ids(L.sortCardLists(rows,ev)));
assert.deepEqual(ids(rows), [5,2,4,1,6,10,8,9,7,11,12]);
assert.deepEqual(L.sortCardLists([],ev,'finish'), []);
console.log('Card tournament list ordering: recent default, recorded finish, newest/date ties, unknown labels last, no cohort mutation');
