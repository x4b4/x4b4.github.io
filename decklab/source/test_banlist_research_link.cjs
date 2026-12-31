const assert = require('node:assert/strict');
const L = require('../engine.js');
const base = { fmt: 'TCG', sort: '', q: '' };
assert.equal(L.banlistResearchLink(base), '');
for (const state of [
  {fmt:'OCG',sort:'compare',q:'éclair & + # % / "50%"'},
  {fmt:'TCG',sort:'played',q:'1455'},
  {fmt:'Genesys',sort:'drops',q:'Flame'},
  {fmt:'Genesys',sort:'',q:''},
]) assert.deepEqual(L.readBanlistResearchLink(L.banlistResearchLink(state)),state);
assert.deepEqual(L.readBanlistResearchLink('fmt=Genesys&sort=compare'), {...base,fmt:'Genesys'});
assert.deepEqual(L.readBanlistResearchLink('fmt=%3Cimg%3E&sort=bad&__proto__=x'),base);
assert.equal(L.readBanlistResearchLink('q='+'x'.repeat(500)).q.length,128);
assert.equal(L.readBanlistResearchLink(L.banlistResearchLink({...base,q:'x'.repeat(500)})).q.length,128);
assert.equal(L.readBanlistResearchLink('q=%26amp%3B').q,'&amp;');
console.log('ban-list research links: ok');
