const assert = require('node:assert/strict');
const {listTypeRank} = require('../engine.js');

const cases = [
  ['Spell Card', 0], ['Trap Card', 1],
  ['Normal Monster', 2], ['Effect Monster', 2], ['Ritual Monster', 2],
  ['Ritual Effect Monster', 2], ['Pendulum Effect Ritual Monster', 2],
  ['Pendulum Effect Monster', 2], ['Tuner Monster', 2], ['Flip Tuner Effect Monster', 2],
  ['Fusion Monster', 3], ['Pendulum Effect Fusion Monster', 3],
  ['Synchro Monster', 4], ['Synchro Tuner Monster', 4], ['Synchro Pendulum Effect Monster', 4],
  ['XYZ Monster', 5], ['XYZ Pendulum Effect Monster', 5], ['Xyz Monster', 5],
  ['Link Monster', 6], ['Token', 7], ['Skill Card', 7], ['', 7], [null, 7],
];
for (const [type, expected] of cases) assert.equal(listTypeRank(type), expected, String(type));
console.log('All restriction list card-type and hybrid classification fixtures passed.');
