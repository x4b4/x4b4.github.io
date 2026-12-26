// Which cards add which from the Deck, read from card text.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const add = (what, rest = '') => L.cardAdds(`You can add 1 ${what} from your Deck to your hand${rest}. You can only use this effect once per turn.`);

assert.deepEqual(add('"Toon" card'), [{ names: ['Toon'], kind: 'card' }]);
assert.deepEqual(add('Level 4 or lower Beast-Warrior monster'), [{ level: [0, 4], races: ['Beast-Warrior'], kind: 'monster' }]);
assert.deepEqual(add('"A" or "B" Spell/Trap', ', except "A One"'), [{ names: ['A', 'B'], kind: 'spell/trap', except: ['A One'] }]);
assert.deepEqual(add('"A" monster or 1 "B World"').map(w => [w.names[0], w.kind]), [['A', 'monster'], ['B World', undefined]]);
assert.deepEqual(add('Spell/Trap', ' that mentions "Dark Magician"'), [{ kind: 'spell/trap', mentions: ['Dark Magician'] }]);
assert.deepEqual(add('"A One", or 1 monster that mentions it,')[1].mentions, ['A One']);
// Anything not fully understood is left out, not guessed.
for (const [what, rest] of [['monster'], ['Spell/Trap'], ['such monster'], ['"A" card of the same type'], ['WATER monster', ' with the same Type'], ['"A" card', ', except a card like that']]) assert.deepEqual(add(what, rest), [], what);
assert.deepEqual(L.cardAdds('Add 1 "A" card from your GY to your hand.'), []);
assert.deepEqual(L.cardAdds('Add 1 Pendulum Monster from your Deck to your Extra Deck face-up.'), []);
assert.deepEqual(L.cardAdds(undefined), []);

const card = (id, name, type, race, more = {}) => ({ id, name, type, race, attribute: 'DARK', level: 4, atk: 1000, def: 1000, ...more });
const cards = [
  card(1, 'Toon Table', 'Spell Card', 'Normal'), card(2, 'Toon World', 'Spell Card', 'Continuous'), card(3, 'Cartoonist', 'Effect Monster', 'Fairy'),
  card(4, 'Honorary Drawing', 'Effect Monster', 'Fairy'), card(5, 'Toon Fusion Dragon', 'Fusion Monster', 'Dragon'), card(6, 'World Finder', 'Effect Monster', 'Warrior', { level: 7 }),
  card(7, 'Small Fairy Call', 'Trap Card', 'Normal'), card(8, 'Not Really Toon', 'Effect Monster', 'Beast')
];
const texts = {
  1: 'Add 1 "Toon" card from your Deck to your hand.', 4: '(This card is always treated as a "Toon" card.)', 6: 'Add 1 "Toon World" from your Deck to your hand.',
  7: 'Add 1 Level 4 or lower Fairy monster from your Deck to your hand, except this card.', 8: '(This card is not treated as a "Toon" card.)'
};
const f = L.cardFinder(cards, texts), ids = rows => rows.map(r => r.id);
assert.deepEqual(ids(f.canAdd(1)), [1, 2, 4], 'by name and by what a card is treated as, never from the Extra Deck');
assert.deepEqual(ids(f.addedBy(2)), [6, 1], 'a card asked for by name comes first');
assert.deepEqual(ids(f.canAdd(7)), [3, 4]);
assert.deepEqual(ids(f.addedBy(5)), []); assert.deepEqual(f.addedBy(99), []); assert.deepEqual(f.canAdd(2), []);

// The real catalog.
const real = require('../data/cards.json').cards.map(([id, name, type, race, attribute, level, atk, def]) => ({ id, name, type, race, attribute, level, atk, def }));
const all = L.cardFinder(real, require('../data/text.json')), name = new Map(real.map(c => [c.id, c.name])), id = new Map(real.map(c => [c.name, c.id]));
const by = n => all.addedBy(id.get(n)).map(r => name.get(r.id)), can = n => all.canAdd(id.get(n)).map(r => name.get(r.id));
assert.ok(by('Dark Magician').includes('Illusion of Chaos') && by('Fallen of Albaz').includes('Nadir Servant'));
assert.ok(can("Magician's Rod").includes('Dark Magical Circle') && !can("Magician's Rod").includes('Dark Magician'));
assert.ok(can('Fire Formation - Tenki').length > 100 && can('Pot of Greed').length === 0);
assert.ok(!can('Kewl Tune Mix').some(n => real.find(c => c.name === n).level === 2), 'except a Level 2 monster');
// A series may be printed in the middle of a word, not only as a separate word.
// Verify real compound targets, reverse relationships, type/attribute constraints,
// and that named exceptions still take precedence over the broader series match.
for (const [finder, target, excluded] of [
  ['Geargiarmor', 'Geargiaccelerator', ['Geargiarmor', 'Geargiagear', 'Geargia Gigant XG']],
  ['Mementotlan Angwitch', 'Mementotlan Dark Blade', ['Mementotlan Angwitch', 'Mementotlan Bone Back']],
  ['Infestation Infection', 'Evilswarm Kerykeion', ['Evilswarm Nightmare']],
  ['Infestation Infection', 'Steelswarm Moth', ['Evilswarm Nightmare']],
  ['Qliphort Scout', 'Qliphort Helix', ['Qliphort Scout', 'Qliphort Genius']],
  ['Dragonroid', 'Expressroid', ['Speedroid Terrortop', 'UFOroid Fighter']],
  ['Megaroid City', 'Dark Jeroid', ['Super Vehicroid - Stealth Union']]
]) {
  assert.ok(can(finder).includes(target), `${finder} should find ${target}`);
  assert.ok(by(target).includes(finder), `${target} should be searched by ${finder}`);
  for (const wrong of excluded) assert.ok(!can(finder).includes(wrong), `${finder} should not include ${wrong}`);
}
// Exact printed case is important; ordinary names containing lowercase "toon"
// don't become "Toon" cards. Explicit treatment and exceptions are unchanged.
assert.deepEqual(ids(f.canAdd(1)), [1, 2, 4]);
console.log('card finder: ok');
