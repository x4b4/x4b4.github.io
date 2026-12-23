// Unit and full public-snapshot coverage for the YDK formatter.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {formatYdk, ydkFilename} = require('../engine.js');
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8'));
const catalog = read('cards.json'), {decks} = read('decks.json');
const known = new Set(catalog.cards.map(c => c[0]));
const alias = {12345: 100};
const fixtureKnown = new Set([100, 200]);
const example = formatYdk([[100,2,12345,1],[200,1],[12345,2]], fixtureKnown, alias);
assert.equal(example.text, '#created by Deck Lab\n#main\n100\n100\n12345\n#extra\n200\n!side\n12345\n12345\n');
assert.equal(formatYdk([[100,1],[],[]], fixtureKnown, alias).text, '#created by Deck Lab\n#main\n100\n#extra\n!side\n');
for (const parts of [
  [], [[100,1],[]], [[],[100,1],[]], [[100],[],[]],
  [[100,1],[],[999,1]], [[100,1],['200',1],[]],
  [[100,1],[],[12345,0]], [[100,1.5],[],[]],
  [[100,1001],[],[]], [[0,1],[],[]], [[-100,1],[],[]],
  [[100,1],[],[2**32,1]], [[100,1],[],[12345,-1]],
  [[100,1],[],[12345,NaN]], [[100,1],[],[12345,'2']],
]) {
  const out = formatYdk(parts, fixtureKnown, alias);
  assert.equal(out.text, null);
  assert.ok(out.reason);
}
assert.equal(formatYdk([[12345,1],[],[]], fixtureKnown, {12345:999}).text, null);
assert.equal(ydkFilename('../CON/< >', 'a/b\\c', 7), 'deck-con-a-b-c-7.ydk');
assert.equal(ydkFilename(null, null, 5), 'deck-list-5.ydk');
assert.ok(ydkFilename('a'.repeat(1000), '', 9).length < 125);

let successful = 0, rejected = 0, originalAliasCopies = 0;
for (const deck of decks) {
  const parts = deck.slice(8);
  const expected = ['#created by Deck Lab'];
  let invalid = !parts[0].length, total = 0, aliasCopies = 0;
  parts.forEach((raw, section) => {
    expected.push(['#main', '#extra', '!side'][section]);
    assert.equal(raw.length % 2, 0, 'malformed exported data');
    for (let j = 0; j < raw.length; j += 2) {
      const id = raw[j], quantity = raw[j+1];
      if (!Number.isSafeInteger(id) || id < 1 || id > 0xffffffff || !Number.isSafeInteger(quantity) || quantity < 1 || total + quantity > 1000 ||
          (!known.has(id) && !known.has(catalog.aliases[id]))) { invalid = true; continue; }
      total += quantity;
      if (!known.has(id) && known.has(catalog.aliases[id])) aliasCopies += quantity;
      for (let n = 0; n < quantity; n++) expected.push(String(id));
    }
  });
  const result = formatYdk(parts, known, catalog.aliases);
  if (invalid) { assert.equal(result.text, null); rejected++; }
  else {
    assert.equal(result.text, expected.join('\n') + '\n', 'deck ' + deck[0]);
    successful++; originalAliasCopies += aliasCopies;
  }
}
assert.ok(successful > 0 && originalAliasCopies > 0, 'public data must exercise real alias exports');
console.log(`YDK fixtures and ${decks.length} public decks: ${successful} exact exports, ${rejected} blocked with reason; ${originalAliasCopies} artwork-alias copies preserved.`);
