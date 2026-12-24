// One-click fixes for deck problems keep artwork and order, and solve exactly the problem shown.
const assert = require('node:assert/strict'), L = require('../engine.js');
const cards = new Map([[10, { type: 'Effect Monster' }], [20, { type: 'Spell Card' }], [30, { type: 'Fusion Monster' }], [40, { type: 'Link Monster' }], [50, { type: 'Token' }]]), aliases = { 11: 10 };
const ydk = (main, extra = [], side = []) => ['#created by Deck Lab', '#main', ...main, '#extra', ...extra, '!side', ...side].join('\n') + '\n';
const check = (text, limits = {}, format = 'TCG') => {
  const deck = L.parseDeck(text, cards, aliases);
  const { problems } = L.deckProblems(deck, cards, id => id in limits ? limits[id] : format === 'Genesys' ? 0 : 3, format);
  return { problems, fix: at => L.fixProblem(deck.rawParts, aliases, problems[at]) };
};
/** Fixes the one problem about a card, and checks it's gone. */
const fixed = (text, limits, format) => {
  const { problems, fix } = check(text, limits, format), at = problems.findIndex(p => p.id), next = fix(at);
  assert.ok(!check(next, limits, format).problems.some(p => p.id === problems[at].id && p.text === problems[at].text), problems[at].text);
  return next;
};
assert.equal(fixed(ydk([10, 11, 20, 10], [], [11, 20])), ydk([10, 11, 20, 10], [], [20]), 'the Side Deck copy goes first');
assert.equal(fixed(ydk([11, 10, 20, 10], [], [10]), { 10: 1 }), ydk([11, 20]), 'keeps the first copy and its artwork');
assert.equal(fixed(ydk([10, 20], [], [10]), { 10: 0 }), ydk([20]), 'a Forbidden card goes everywhere');
assert.equal(fixed(ydk([10], [40, 30]), {}, 'Genesys'), ydk([10], [30]), 'not allowed in Genesys');
assert.equal(fixed(ydk([10, 50])), ydk([10]));
assert.equal(fixed(ydk([30, 10, 30], [30])), ydk([10], [30, 30, 30]), 'moves every copy to the Extra Deck');
assert.equal(fixed(ydk([10], [30, 20], [20])), ydk([10, 20], [30], [20]), 'moves to the Main Deck and leaves the Side Deck');
assert.equal(fixed(ydk([20]), { 20: 0 }), '', 'an empty deck is empty text');
assert.equal(check(ydk([10])).fix(0), null, 'too few cards has no single fix');
// A card in the wrong place and over its limit has two rows, each with its own fix.
const both = check(ydk([30, 30, 30, 30]));
assert.deepEqual(both.problems.slice(1).map(p => [p.to, p.max]), [['extra', undefined], [undefined, 3]]);
assert.equal(both.fix(2), ydk([30, 30, 30]));
console.log('Deck fix fixtures passed.');
