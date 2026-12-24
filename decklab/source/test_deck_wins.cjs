// Tournament wins: only first places count, and unknown places never do.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
assert.deepEqual(['Winner', 'champion', '1st Place', 'Standing 1', 'Runner-Up', '3rd Place', 'Top 8', 'Standing 12', '', null].map(L.placing), [1, 1, 1, 1, 2, 3, 8, 12, 9999, 9999]);
assert.equal(L.wins(['Winner', 'Runner-Up', 'Top 4', 'Top 16', null, '1st Place'].map(placement => ({ placement }))), 2);
assert.equal(L.wins([]), 0);
const { decks } = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json'), 'utf8'));
const places = new Set(decks.map(d => d[4])); // every recorded place is understood
assert.deepEqual([...places].filter(p => p && L.placing(p) === 9999), []);
console.log(`deck wins: ok (${L.wins(decks.map(d => ({ placement: d[4] })))} recorded)`);
