const assert = require('node:assert/strict');
const { monsterScale, hasMonsterStat, monsterStat, compareMonsterStats, matchesMonsterFilters, CARD_KINDS } = require('../engine.js');
const effect = {type:'Effect Monster', attribute:'DARK', race:'Dragon', level:4};
const xyz = {...effect, type:'XYZ Pendulum Effect Monster'};
const link = {...effect,type:'Link Monster'};
const spell = {type:'Spell Card', attribute:null,race:'Normal',level:null};
const unknown = {...effect,level:null};
assert.equal(monsterScale(effect), 'Level 4');
assert.equal(monsterScale(xyz), 'Rank 4');
assert.equal(monsterScale(link), 'Link 4');
assert.equal(monsterScale(spell), '');
assert.equal(monsterScale(unknown), '');
assert.equal(monsterScale({...effect,level:0}), 'Level 0');
assert(matchesMonsterFilters(spell, {}));
assert(!matchesMonsterFilters(spell, {race:'Normal'}));
assert(matchesMonsterFilters(effect, {attribute:'DARK',race:'Dragon',scale:'Level 4'}));
assert(!matchesMonsterFilters(effect, {attribute:'LIGHT',race:'Dragon',scale:'Level 4'}));
assert(!matchesMonsterFilters(effect, {attribute:'DARK',race:'Warrior'}));
assert(!matchesMonsterFilters(xyz, {scale:'Level 4'}));
assert(matchesMonsterFilters(xyz, {scale:'Rank 4'}));
assert(matchesMonsterFilters(link, {scale:'Link 4'}));
assert(!matchesMonsterFilters(unknown, {scale:'Level 4'}));
// Exact printed combat stats: zero is known, unknown and Link DEF never are.
const zero = {...effect, atk:0, def:2500};
assert.equal(monsterStat(zero, 'atk'), '0');
assert.equal(monsterStat(zero, 'def'), '2500');
assert.equal(monsterStat({...zero, atk:-1}, 'atk'), '');
assert.equal(monsterStat({...zero, atk:null}, 'atk'), '');
assert.equal(monsterStat({...zero, atk:'0'}, 'atk'), '');
assert.equal(monsterStat({...zero, type:'Link Monster', def:0}, 'def'), '');
assert.equal(monsterStat({...spell, atk:0}, 'atk'), '');
assert(matchesMonsterFilters(zero, {atk:'0',def:'2500',attribute:'DARK'}));
assert(!matchesMonsterFilters(zero, {atk:'2500'}));
assert(!matchesMonsterFilters({...zero,atk:null}, {atk:'0'}));
assert(!matchesMonsterFilters({...zero,atk:-1}, {atk:'0'}));
assert(!matchesMonsterFilters({...zero,type:'Link Monster',def:0}, {def:'0'}));
assert(matchesMonsterFilters({...zero,type:'Link Monster'}, {atk:'0'}));
assert(!matchesMonsterFilters({...spell,atk:0}, {atk:'0'}));
// Inclusive thresholds compose with exact stats and the existing monster fields.
assert(matchesMonsterFilters(zero, {atk:'max:1500',def:'min:2500',attribute:'DARK'}));
assert(matchesMonsterFilters({...zero,atk:1500,def:2500}, {atk:'max:1500',def:'min:2500'}));
assert(!matchesMonsterFilters({...zero,atk:1501}, {atk:'max:1500'}));
assert(!matchesMonsterFilters({...zero,def:2499}, {def:'min:2500'}));
assert(matchesMonsterFilters({...zero,atk:1500}, {atk:'min:1500',def:'2500'}));
assert(!matchesMonsterFilters({...zero,atk:-1}, {atk:'max:1500'}));
assert(!matchesMonsterFilters({...zero,atk:null}, {atk:'max:1500'}));
assert(!matchesMonsterFilters({...zero,type:'Link Monster',def:0}, {def:'max:1500'}));
assert(!matchesMonsterFilters({...spell,atk:0}, {atk:'max:1500'}));
for (const bad of ['min:-1','max:?', 'max:', 'min:100000', 'min:1500abc']) assert(!matchesMonsterFilters(zero, {atk:bad}), bad);
// Low or high sort never treats ? as zero, and absent/Link DEF don't participate.
const statRows = [1000, -1, 0, 500, -1].map((atk, id) => ({...effect, atk, id}));
assert.deepEqual([...statRows].sort((a,b) => compareMonsterStats(a,b,'atk',true)).map(c=>c.id), [2,3,0,1,4]);
assert.deepEqual([...statRows].sort((a,b) => compareMonsterStats(a,b,'atk',false)).map(c=>c.id), [0,3,2,1,4]);
assert(hasMonsterStat({...effect,def:-1}, 'def'));
assert(!hasMonsterStat({...link,def:0}, 'def'));
assert(!hasMonsterStat({...spell,atk:0}, 'atk'));
assert(!hasMonsterStat({...effect,atk:null}, 'atk'));
// Card type: every kind finds real cards, and only cards from its own group.
const cards = require('../data/cards.json').cards.map(([id, name, type, race]) => ({ id, name, type, race }));
const is = Object.fromEntries(CARD_KINDS.map(([, name, test]) => [name, test]));
const parent = { Spell: is.Spells, Trap: is.Traps, Monster: c => /Monster/.test(c.type), 'Extra Deck': is['Extra Deck'] };
for (const [group, name, test] of CARD_KINDS) {
  const found = cards.filter(test);
  assert(found.length, name);
  if (group) assert(found.every(parent[group]), name);
}
assert.equal(new Set(CARD_KINDS.map(k => k[1])).size, CARD_KINDS.length);
for (const group of ['Extra Deck', 'Trap'])
  assert(cards.filter(parent[group]).every(c => CARD_KINDS.some(([g, , test]) => g === group && test(c))), group);
assert(is.Xyz(xyz) && is.Pendulum(xyz) && is['Extra Deck'](xyz) && !is.Monsters(xyz));
assert(is.Tuners({type:'Synchro Tuner Monster'}) && !is['Normal Monsters'](effect));
assert(is['Ritual Spells']({type:'Spell Card',race:'Ritual'}) && !is['Ritual Monsters']({type:'Spell Card',race:'Ritual'}));
assert(is['Continuous Traps']({type:'Trap Card',race:'Continuous'}) && !is['Continuous Spells']({type:'Trap Card',race:'Continuous'}));
console.log('monster filters: exact attribute/race/level/rank/link, card kinds and unknown fields passed');
