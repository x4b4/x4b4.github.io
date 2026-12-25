// The recorded lists most like a deck, and exactly which copies differ.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const events = [{ format: 'TCG', date: '2026-12-01' }, { format: 'TCG', date: '2026-12-08' }, { format: 'OCG', date: '2026-12-08' }];
const deck = (id, event, main, extra = [], side = []) => ({ id, event, main: new Map(main), extra: new Map(extra), side: new Map(side) });
const ev = d => events[d.event], verified = d => d.id !== 12, ids = rows => rows.map(r => r.deck.id);
const a = deck(1, 0, [[1, 38], [2, 2]], [[3, 1]], [[4, 3]]);
const swap = deck(2, 0, [[1, 38], [2, 1], [5, 1]], [[3, 1]], [[4, 3]]);
const same = deck(3, 0, [[2, 2], [1, 38]], [[3, 1]], [[4, 3]]), newer = deck(4, 1, [[1, 38], [2, 2]], [[3, 1]], [[4, 3]]);
const bigger = deck(5, 1, [[1, 38], [2, 2], [6, 3]], [[3, 1]], [[4, 3]]);
const ocg = deck(6, 2, [[1, 38], [2, 2]], [[3, 1]], [[4, 3]]), short = deck(7, 1, [[1, 38]], [[3, 1]], [[4, 3]]);
const tooLong = deck(9, 0, [[1, 61]]), extraLong = deck(10, 0, [[1, 38], [2, 2]], [[3, 16]]), sideLong = deck(11, 0, [[1, 38], [2, 2]], [[3, 1]], [[4, 16]]), unknown = deck(12, 1, [[1, 38], [2, 2]], [[3, 1]], [[4, 3]]);
const all = [a, swap, same, newer, bigger, ocg, short, tooLong, extraLong, sideLong, unknown];
// Same lists first, newest on top. Other formats, partial lists and the deck itself are left out.
assert.deepEqual(ids(L.closestLists(a, all, ev, verified)), [4, 3, 2, 5]);
assert.deepEqual(ids(L.closestLists(a, all, ev, verified, 2)), [4, 3]);
assert.deepEqual(L.closestLists(a, all, ev, verified).map(r => r.changed), [0, 0, 1, 3]); // one card swapped is one change, not two
for (const incomplete of [short, tooLong, extraLong, sideLong, unknown]) {
  assert.equal(L.completeRecordedDeck(incomplete, verified), false);
  assert.deepEqual(L.closestLists(incomplete, all, ev, verified), []);
}
assert.equal(L.completeRecordedDeck(deck(13, 0, [[1, 60]], [[3, 15]], [[4, 15]]), verified), true);
// The same card in another section is a difference.
assert.equal(L.closestLists(a, [deck(8, 0, [[1, 38], [5, 2]], [[3, 1]], [[4, 3], [2, 2]])], ev, verified)[0].changed, 4);
// Every recorded list: applying the changes to one list gives the other.
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8')), catalog = read('cards.json'), { aliases } = catalog, data = read('decks.json');
const known = new Map([...catalog.cards, ...read('catalog_delta.json').cards].map(row => [row[0], row]));
const verifiedSource = d => !!L.formatYdk(d.rawParts, known, aliases).text;
const part = x => { const m = new Map(); for (let i = 0; i < x.length; i += 2) { const id = aliases[x[i]] ?? x[i]; m.set(id, (m.get(id) || 0) + x[i + 1]); } return m; };
const decks = data.decks.map(d => ({ id: d[0], event: d[1], main: part(d[8]), extra: part(d[9]), side: part(d[10]), rawParts: d.slice(8) }));
const on = d => ({ date: data.events[d.event][1], format: data.events[d.event][2] });
let found = 0;
for (const d of decks.filter((_, i) => i % 100 === 0)) for (const { deck: x, diff } of L.closestLists(d, decks, on, verifiedSource)) {
  assert.ok(L.completeRecordedDeck(d, verifiedSource));
  assert.ok(L.completeRecordedDeck(x, verifiedSource));
  for (const { section, mine, theirs } of diff) {
    const m = new Map(d[section]);
    for (const [id, n] of mine) m.set(id, m.get(id) - n);
    for (const [id, n] of theirs) m.set(id, (m.get(id) || 0) + n);
    assert.deepEqual([...m].filter(([, n]) => n).sort(), [...x[section]].sort());
  }
  found++;
}
assert.ok(found > 100);
// Real regression: an unverified Magnet Warrior list previously ranked among five close matches.
const byId = id => decks.find(d => d.id === id);
assert.equal(verifiedSource(byId(4642)), false);
assert.equal(verifiedSource(byId(2040)), false);
assert.deepEqual(L.closestLists(byId(2040), decks, on, verifiedSource), []);
const closest = L.closestLists(byId(4650), decks, on, verifiedSource);
assert.equal(closest.length, 5);
assert.ok(closest.every(row => row.deck.id !== 4642 && verifiedSource(row.deck)));
console.log(`closest lists: ok (${found} pairs)`);
