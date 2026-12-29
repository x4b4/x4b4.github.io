// The owner retired one-click deck fixes. Read-only format diagnostics remain.
const assert = require('node:assert/strict'), L = require('../engine.js');
const cards = new Map([[10, { type: 'Effect Monster' }], [20, { type: 'Spell Card' }], [30, { type: 'Fusion Monster' }], [40, { type: 'Link Monster' }], [50, { type: 'Token' }]]), aliases = { 11: 10 };
const ydk = (main, extra = [], side = []) => ['#created by Deck Lab', '#main', ...main, '#extra', ...extra, '!side', ...side].join('\n') + '\n';
assert.equal(Object.hasOwn(L, 'fixProblem'), false);
const check = (text, limits = {}, format = 'TCG') => {
  const deck = L.parseDeck(text, cards, aliases), copy = JSON.stringify(deck.rawParts);
  const { problems } = L.deckProblems(deck, cards, id => id in limits ? limits[id] : format === 'Genesys' ? 0 : 3, format);
  assert.equal(JSON.stringify(deck.rawParts), copy, 'diagnostics do not modify the recorded deck');
  return problems;
};
const cardProblems = (text, limits, format) => check(text, limits, format).filter(p => p.id);
assert.deepEqual(cardProblems(ydk([10, 11, 20, 10], [], [11, 20])), [{id: 10, text: '4 copies, limit 3', max: 3}]);
assert.deepEqual(cardProblems(ydk([11, 10, 20, 10], [], [10]), {10: 1}), [{id: 10, text: '4 copies, limit 1', max: 1}]);
assert.deepEqual(cardProblems(ydk([10, 20], [], [10]), {10: 0}), [{id: 10, text: 'Forbidden', max: 0}]);
assert.deepEqual(cardProblems(ydk([10], [40, 30]), {}, 'Genesys'), [{id: 40, text: 'not allowed in Genesys', max: 0}]);
assert.deepEqual(cardProblems(ydk([10, 50])), [{id: 50, text: 'not allowed in TCG', max: 0}]);
assert.deepEqual(cardProblems(ydk([30, 10, 30], [30])), [{id: 30, text: 'belongs in the Extra Deck', to: 'extra'}]);
assert.deepEqual(cardProblems(ydk([10], [30, 20], [20])), [{id: 20, text: 'belongs in the Main Deck', to: 'main'}]);
assert.deepEqual(cardProblems(ydk([20]), {20: 0}), [{id: 20, text: 'Forbidden', max: 0}]);
assert.deepEqual(check(ydk([10])), [{text: 'Main Deck has 1 cards. It needs 40 to 60.'}]);
// A card in the wrong place and over its limit still has two independent diagnostics.
const both = check(ydk([30, 30, 30, 30]));
assert.deepEqual(both.slice(1).map(p => [p.to, p.max]), [['extra', undefined], [undefined, 3]]);
console.log('Read-only format diagnostics and retired fix helper passed.');
