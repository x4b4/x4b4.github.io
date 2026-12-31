const assert = require('node:assert/strict');
const L = require('../engine.js');

const freshEvents = {fmt:'TCG',q:'',period:'all',page:0,kind:''};
const freshTypes = {fmt:'TCG',q:'',period:'30',page:0,sort:''};
for (const [name, fresh, state] of [
  ['events', freshEvents, {...freshEvents,fmt:'OCG',period:'list',kind:'ycs',q:'Ash + Droll & 50% / #',page:1}],
  ['types', freshTypes, {...freshTypes,fmt:'All',period:'90',sort:'wins',q:'Dragon & 雪',page:2}],
]) {
  assert.equal(L.researchListLink(name,fresh),'');
  assert.deepEqual(L.readResearchListLink(name,L.researchListLink(name,state)),state);
  assert.deepEqual(L.readResearchListLink(name,'fmt=bad&period=666&sort=bad&kind=%3Cimg%3E&page=0&__proto__=bad'),fresh);
  assert.equal(L.readResearchListLink(name,'q='+'x'.repeat(500)).q.length,128);
  assert.equal(L.readResearchListLink(name,'q=%253Cimg%253E').q,'%3Cimg%3E');
  assert.equal(L.readResearchListLink(name,'page=10000').page,9999);
  for(const page of ['00','02','1.1','-1','0','2e2','10001']) assert.equal(L.readResearchListLink(name,'page='+page).page,0);
}
assert.equal(L.researchListLink('events',{...freshEvents,sort:'wins'}),'');
assert.equal(L.researchListLink('types',{...freshTypes,kind:'ycs'}),'');
console.log('tournament and deck-type list research links: ok');
