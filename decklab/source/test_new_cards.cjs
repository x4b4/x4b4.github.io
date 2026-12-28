// "New in decks": cards first recorded in a format since the given day, and how many decks play each.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const part = ids => new Map(ids.map(id => [id, 1]));
const deck = (date, main, side = [], format = 'TCG') => ({ main: part(main), extra: new Map(), side: part(side), event: { date, format } });
const found = (decks, format = 'TCG', section) => { const m = L.newCards(decks, d => d.event, '2026-11-20', format, section); return m && Object.fromEntries(m); };
const decks = [deck('2026-11-19', [1], [2]), deck('2026-11-20', [1, 3]), deck('2026-12-01', [3], [3, 4]), deck('2026-12-02', [2, 5], [], 'OCG')];
assert.deepEqual(found(decks), { 3: 2, 4: 1 }); // the first day counts, and Main plus Side is one deck
assert.deepEqual(found(decks, 'TCG', 'side'), { 3: 1, 4: 1 });
assert.deepEqual(found([...decks, deck('2026-12-03', [2])], 'TCG', 'main'), { 3: 2 }); // once in a Side Deck isn't new to decks
const extra = (date, ids, main = []) => ({ ...deck(date, main), extra: part(ids) });
assert.deepEqual(found([extra('2026-11-19', [1], [2]), extra('2026-11-20', [1, 2, 3]), extra('2026-12-01', [3]), deck('2026-12-01', [4])], 'TCG', 'extra'), { 3: 2 });
assert.equal(found(decks, 'OCG'), null); assert.equal(found([]), null); // nothing older to compare

// Each format ends at its own latest valid recorded date. A 30-day window
// includes both ends; yesterday's older card cannot be reclassified as new.
const exact = (rows, fmt, section) => {
  const window = L.recordedDebutPeriod(rows, d => d.event, fmt);
  const cards = window && L.newCards(window.history, d => d.event, window.start, fmt, section);
  return { window, cards: cards && Object.fromEntries(cards) };
};
const staggered = [deck('2026-12-31',[1],[2]), deck('2027-01-01',[2,3]), deck('2027-01-30',[3,4]),
  deck('2026-12-21',[5],[],'OCG'), deck('2026-12-22',[6],[],'OCG'), deck('2027-01-20',[6,7],[],'OCG'),
  deck('9999-99-99',[99]), deck('2027-01-30',[8],[],'Genesys')];
const tcg = exact(staggered,'TCG'), ocg = exact(staggered,'OCG');
assert.deepEqual([tcg.window.start,tcg.window.end,tcg.window.decks.length,tcg.window.history.length],['2027-01-01','2027-01-30',2,3]);
assert.deepEqual(tcg.cards,{3:2,4:1});
assert.deepEqual([ocg.window.start,ocg.window.end,ocg.window.decks.length],['2026-12-22','2027-01-20',2]);
assert.deepEqual(ocg.cards,{6:2,7:1});
assert.equal(exact(staggered,'Genesys').cards,null);assert.equal(exact([],'TCG').window,null);

const { events, decks: rows } = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json')));
const ids = list => new Map(list.filter((_, i) => i % 2 === 0).map(id => [id, 1]));
const real = rows.map(d => { const [main = [], extra = [], side = []] = d.filter(Array.isArray); return { main: ids(main), extra: ids(extra), side: ids(side), event: { date: events[d[1]][1], format: events[d[1]][2] } }; });
for (const fmt of ['TCG','OCG','Genesys']) {
  const {window,cards}=exact(real,fmt), since=window.start;
  assert.equal((Date.parse(window.end)-Date.parse(since))/864e5,29);
  for (const [id,n] of Object.entries(cards)) {
    const using=window.history.filter(d=>[d.main,d.extra,d.side].some(p=>p.has(+id)));
    assert.ok(using.length===n && using.every(d=>d.event.date>=since),id);
  }
  console.log(`${fmt} new cards: ${Object.keys(cards).length}, ${since}–${window.end}`);
}
