const assert = require('node:assert/strict');
const L = require('../engine.js');
const fresh = {fmt:'TCG',period:'all',section:'all',page:0,lists:{open:false,qty:null,page:0,sort:'recent',q:''}};
assert.equal(L.cardUsageLink(fresh,'TCG'),'');
const state = {...fresh,fmt:'OCG',period:'90',section:'main',page:2,
  lists:{open:true,qty:2,page:3,sort:'finish',q:'Ash + Droll & 50% / #'}};
assert.deepEqual(L.readCardUsageLink(L.cardUsageLink(state,'TCG'),'TCG'),state);
assert.deepEqual(L.readCardUsageLink('fmt=bad&period=bad&section=bad&page=0&qty=-3&sort=bad&q=%3Cimg%3E','TCG'),fresh);
assert.equal(L.readCardUsageLink('open=1&q='+'x'.repeat(500),'TCG').lists.q.length,128);
assert.equal(L.readCardUsageLink('open=1&q=%253Cimg%253E','TCG').lists.q,'%3Cimg%3E');
assert.equal(L.readCardUsageLink('page=10000&listPage=10000&open=1','TCG').page,9999);
assert.equal(L.readCardUsageLink('page=01&listPage=1.5&open=1','TCG').lists.page,0);
assert.equal(L.readCardUsageLink('fmt=Genesys&qty=9999','TCG').lists.qty,null);
assert.equal(L.cardUsageLink({...fresh,lists:{...state.lists,open:false,qty:null}},'TCG'),'');
assert.deepEqual(L.readCardUsageLink(L.cardUsageLink({...fresh,fmt:'Genesys'},'TCG'),'TCG'),{...fresh,fmt:'Genesys'});
console.log('card tournament usage links: ok');
