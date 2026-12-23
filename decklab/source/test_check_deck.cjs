// Check your deck: reading pasted decks, format rules and closest lists.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const L = require('../engine.js');
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8'));
const cards = new Map([[1000100, 'Alpha', 'Effect Monster'], [1000200, 'Beta', 'Spell Card'], [1000300, 'Gamma', 'Fusion Monster'],
  [1000400, '7 Completed', 'Spell Card'], [1000500, 'Delta', 'Link Monster'], [1000600, 'Level 8', 'Trap Card']].map(([id, name, type]) => [id, { name, type }]));
const names = new Map([...cards].map(([id, c]) => [L.normalize(c.name), id]));
const parse = text => L.parseDeck(text, cards, { 55: 1000100 }, names);
const plain = d => Object.fromEntries(['main', 'extra', 'side'].map(k => [k, [...d[k]]]));

// The same deck as a file, a link and a list.
const deck = { main: [[1000100, 2], [1000200, 1]], extra: [[1000300, 1]], side: [[1000200, 1]] };
const b64 = ids => { const b = Buffer.alloc(ids.length * 4); ids.forEach((n, i) => b.writeUInt32LE(n, i * 4)); return b.toString('base64'); };
assert.deepEqual(plain(parse('#created by x\r\n#main\r\n1000100\r\n1000100\r\n1000200\r\n#extra\r\n1000300\r\n!side\r\n1000200')), deck);
assert.deepEqual(plain(parse(`ydke://${b64([1000100, 1000100, 1000200])}!${b64([1000300])}!${b64([1000200])}!`)), deck);
assert.deepEqual(plain(parse('Main Deck (3)\n2 Alpha\nbeta x1\n\nExtra Deck (1)\n1x Gamma\n\nSide Deck (1)\nBeta')), deck);
// Download a parsed list with original order, including mixed artwork copies.
const download = text => L.formatParsedDeck(parse(text), cards, {55: 1000100});
const mixed = '#created by Deck Lab\n#main\n55\n1000200\n1000100\n55\n#extra\n1000300\n!side\n1000100\n55\n';
assert.equal(download(mixed).text, mixed);
assert.equal(download(`ydke://${b64([55,1000200,1000100,55])}!${b64([1000300])}!${b64([1000100,55])}!`).text, mixed);
const named = download('Main Deck (3)\n2 Alpha\nBeta\nExtra Deck (1)\nGamma\nSide Deck (1)\nAlpha');
assert.equal(named.text, '#created by Deck Lab\n#main\n1000100\n1000100\n1000200\n#extra\n1000300\n!side\n1000100\n');
for (const text of ['#main\n1000100\nunknown row', '#main\n1000100\n1000101', 'ydke://%%%!!!',
  '0 Alpha', 'Alpha\n' + 'x'.repeat(20000), '#extra\n1000300', '',
  Array(11).fill('99 Alpha').join('\n')]) {
  assert.equal(download(text).text, null, text.slice(0,60));
}
// Card names that start or end with a number.
assert.deepEqual(plain(parse('3 7 Completed\n7 Completed\nLevel 8\n2 Level 8')).main, [[1000400, 4], [1000600, 3]]);
// Alternate artwork: only an exact known alias is accepted; nearby codes are not evidence.
assert.deepEqual([...parse('#main\n55\n1000101').images], [[1000100, 55]]);
assert.deepEqual(plain(parse('#main\n55\n1000101')).main, [[1000100, 1]]);
assert.deepEqual(parse('#main\n55\n1000101').unknown, ['Card #1000101']);
// Nothing is dropped silently, and odd input never throws.
assert.deepEqual(parse('2 Alpha\n1 Missing Card').unknown, ['1 Missing Card']);
assert.deepEqual(parse('#main\n1000100\n5000000').unknown, ['Card #5000000']);
assert.deepEqual(parse('ydke://%%%!!!').unknown, ['Part of the link']);
assert.deepEqual(parse('#main\n1000100\nwrong code\n#extra oops').unknown, ['wrong code', '#extra oops']);
assert.deepEqual(parse('#main\n1000100\n!side\n1000200').unknown, []);
assert.deepEqual(parse('ydke://'+b64([1000100])+'!!').unknown, ['Malformed deck link']);
assert.deepEqual(parse('ydke://'+b64([1000100])+'!!!!').unknown, ['Malformed deck link']);
const partial = parse('ydke://'+Buffer.concat([Buffer.from(b64([1000100]), 'base64'), Buffer.from([1])]).toString('base64')+'!!!');
assert.deepEqual(partial.unknown, ['Part of the link']);
assert.equal(partial.main.size, 0);
assert.deepEqual(parse('1000100\n'+'x'.repeat(20000)).unknown, ['Deck text is too long']);
for (const odd of [null, '', '0 Alpha', '<b>x</b>', '#main', 'ydke://']) parse(odd);

// Format rules.
const full = parts => ({ main: new Map(), extra: new Map(), side: new Map(), ...parts });
const texts = (d, limits, f = 'TCG') => L.deckProblems(d, cards, id => limits[id] === undefined ? 3 : limits[id], f).problems.map(p => p.text);
const forty = new Map([[1000100, 37], [1000200, 3]]);
assert.deepEqual(texts(full({ main: forty }), { 1000100: 60 }), []);
assert.deepEqual(texts(full({ main: forty, side: new Map([[1000200, 1]]) }), { 1000100: 60 }), ['4 copies, limit 3']);
assert.deepEqual(texts(full({ main: forty }), { 1000100: 60, 1000200: 0 }), ['Forbidden']);
// No recorded status is reported as unknown, not as a ban.
assert.deepEqual(L.deckProblems(full({ main: forty }), cards, id => id === 1000200 ? null : 60, 'TCG'), { problems: [], unsure: [1000200], points: 0 });
assert.match(texts(full({ main: new Map([[1000200, 3]]) }), {})[0], /has 3 cards/);
assert.deepEqual(texts(full({ main: forty, extra: new Map([[1000200, 1]]) }), { 1000100: 60, 1000200: 9 }), ['belongs in the Main Deck']);
const three = new Map([[1000200, 3]]);
assert.ok(texts(full({ main: three }), { 1000200: 40 }, 'Genesys').includes('120 points. The usual limit is 100.'));
assert.equal(L.deckProblems(full({ main: three }), cards, () => 10, 'Genesys').points, 30);
assert.ok(texts(full({ extra: new Map([[1000500, 1]]) }), {}, 'Genesys').includes('not allowed in Genesys'));

// Every public deck that can be downloaded reads back exactly.
const catalog = read('cards.json'), { decks, events } = read('decks.json');
const real = new Map(catalog.cards.map(c => [c[0], { name: c[1], type: c[2] }]));
let same = 0; const lists = [];
for (const row of decks) {
  const parts = row.slice(8), { text } = L.formatYdk(parts, real, catalog.aliases); if (!text) continue;
  const got = L.parseDeck(text, real, catalog.aliases);
  assert.deepEqual(got.unknown, []);
  assert.equal(L.formatParsedDeck(got, real, catalog.aliases).text, text, 'exact raw ID order for deck '+ row[0]);
  parts.forEach((raw, i) => {
    const original = new Map();
    for (let k = 0; k < raw.length; k += 2) {
      const id = real.has(raw[k]) ? raw[k] : catalog.aliases[raw[k]];
      original.set(id, (original.get(id) || 0) + raw[k+1]);
    }
    assert.deepEqual(got[['main', 'extra', 'side'][i]], original);
  });
  lists.push({ id: row[0], ...got }); same++;
}
const best = L.closestDecks(lists[0], lists);
assert.equal(best.length, 4); assert.equal(best[0].share, 1);
assert.ok(best.every((x, i) => !i || x.share <= best[i - 1].share));
const m = rows => new Map(rows), one = { main: m([[1, 3], [2, 1]]), extra: m([[9, 1]]), side: m([[5, 3]]) }, two = { main: m([[1, 1], [3, 2]]), extra: m([[9, 2]]), side: m([]) };
assert.deepEqual(L.deckDiff(one, two), { mine: m([[1, 2], [2, 1]]), theirs: m([[3, 2], [9, 1]]) }, 'counts extra copies, leaves out the Side Deck');
assert.deepEqual(L.deckDiff(one, one), { mine: m([]), theirs: m([]) });
assert.deepEqual(L.closestDecks(full({}), lists), []);
// Recent TCG lists should nearly all pass today's TCG rules.
const limits = new Map(read('format_lists.json').formats.TCG.rows), base = new Map(catalog.cards.map(c => [c[0], c[9]]));
const recent = lists.filter(d => { const e = events[decks.find(r => r[0] === d.id)[1]]; return e[2] === 'TCG' && e[1] >= '2026-11-20'; });
const bad = recent.filter(d => L.deckProblems(d, real, id => limits.get(id) ?? base.get(id), 'TCG').problems.length);
console.log(`Deck check: fixtures passed, ${same} public decks read back, ${recent.length - bad.length} of ${recent.length} recent TCG lists legal.`);
if (process.argv[2]) for (const d of bad.slice(0, 12)) console.log(d.id, L.deckProblems(d, real, id => limits.get(id) ?? base.get(id), 'TCG').problems.map(p => (real.get(p.id)?.name || '') + ' ' + p.text));
assert.ok(bad.length < recent.length * .1);
