const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { closestNames } = require('../engine.js');

const data = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8'));
const cards = data('cards.json').cards.map(([id, name]) => name);
const seen = new Map();
for (const deck of data('decks.json').decks) for (const part of deck.slice(8)) for (let i = 0; i < part.length; i += 2) seen.set(part[i], (seen.get(part[i]) || 0) + 1);
const played = new Map(data('cards.json').cards.map(([id, name]) => [name, seen.get(id) || 0]));
const find = (text, limit) => closestNames(text, cards, n => n, n => played.get(n), limit);

for (const [text, name] of [
  ['ash blosom', 'Ash Blossom & Joyous Spring'],      // a letter missing
  ['infinite impermanance', 'Infinite Impermanence'], // a letter wrong
  ['mulchramy fuwalos', 'Mulcharmy Fuwalos'],         // two letters swapped
  ['blossom ash', 'Ash Blossom & Joyous Spring'],     // another order
  ['blue eyes dragon', 'Blue-Eyes White Dragon'],     // a word left out
  ['blueeyes white', 'Blue-Eyes White Dragon'],       // no space
  ['dark magicain gi', 'Dark Magician Girl'],         // still typing
]) assert(find(text).includes(name), `${text} should suggest ${name}, not ${find(text)}`);
assert.equal(find('ash blosom')[0], 'Ash Blossom & Joyous Spring');
assert.equal(find('dark magicain')[0], 'Dark Magician', 'the whole name comes before longer ones');

for (const nothing of ['', '  ', '?!', 'zz', 'zzzzzz', 'no such result zzzzzz', '99999999', 'ash zzzzzz']) assert.deepEqual(find(nothing), [], nothing);
assert.deepEqual(closestNames('number 39', ['Number 38: Hope'], n => n), [], 'a wrong number is a different card');
assert.deepEqual(closestNames('cat', ['Bat', 'Cats'], n => n), ['Cats'], 'short words get no typos');
assert.deepEqual(closestNames('jinzo', ['Jinza', 'Jinzi'], n => n, n => n === 'Jinzi' ? 5 : 1), ['Jinzi', 'Jinza'], 'popular names first');
assert.equal(find('drago', 3).length, 3);
const start = performance.now(); find('mulchramy impermanance blosom dragn');
const ms = performance.now() - start; assert(ms < 1500, `took ${ms} ms`);
console.log(`closest names: typos, order, missing words, spacing, numbers and nonsense passed (${Math.round(ms)} ms)`);
