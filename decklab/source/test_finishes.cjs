// Every recorded deck counts once, under its own finish, and unknown labels are never guessed.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { finishOf, finishCounts, wins } = require('../engine.js');
for (const [finish, labels] of Object.entries({
  Winner: ['Winner', 'champion', '1st Place', 'Standing 1', 'Top 1'], 'Runner-Up': ['Runner-Up', 'Finalist', '2nd Place'], 'Top 4': ['Top 4', '3rd Place', 'Standing 4'],
  'Top 8': ['Top 8', 'Standing 7'], 'Top 16': ['Standing 12'], 'Top 32': ['Top 32'], 'Top 128': ['Top 100'], Other: ['', null, undefined, 'Day 2', 'Top cut 8', 'Top 256', 'Top 0']
})) for (const label of labels) assert.equal(finishOf(label), finish, String(label));

const as = labels => labels.map(placement => ({ placement }));
assert.deepEqual(finishCounts(as(['Top 8', 'Winner', 'Top 8', '', 'Top 4'])), [['Winner', 1], ['Top 4', 1], ['Top 8', 2], ['Other', 1]]);
assert.deepEqual(finishCounts([]), []);

const { decks } = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json'))), byType = new Map();
for (const d of decks) byType.set(d[3], [...(byType.get(d[3]) || []), { placement: d[4] }]);
for (const [name, ds] of byType) {
  const counts = finishCounts(ds);
  assert.equal(counts.reduce((n, [, k]) => n + k, 0), ds.length, name);
  assert.equal(new Map(counts).get('Winner') || 0, wins(ds), name);
}
console.log('finishes passed', byType.size, 'deck types');
