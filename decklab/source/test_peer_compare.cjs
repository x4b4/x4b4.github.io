// Offline comparison fixtures and a real public-data cohort.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {compareDecks, formatYdk} = require('../engine.js');
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8'));
const d = (id, date = '2026-12-20', main = [[1,38],[3,2]], extra = [[4,1]], side = [], format = 'TCG', archetype = 'Sample', valid = true) => ({
  id, event: {date, format}, archetype, main: new Map(main), extra: new Map(extra), side: new Map(side), valid
});
const target = d(1, '2026-12-20', [[1,39],[2,1]], [], [[5,1]]);
const cohorts = [
  target,
  d(2, '2026-12-20'),
  d(3, '2026-12-19', [[1,37],[3,3]]),
  d(4, '2026-09-22', [[1,38],[3,2]], [], [[5,1]]), // 89 days before selected event
  d(5, '2026-09-21'), // outside 90-day inclusive window
  d(6, '2026-12-21'), // future
  d(7, '2026-12-20', [[1,38],[3,2]], [], [], 'OCG'),
  d(8, '2026-12-20', [[1,38],[3,2]], [], [], 'TCG', 'Other'),
  d(9, '2026-12-20', [[1,39]], [], []),
  d(10, '2026-12-20', [[1,38],[2,2]], [], [], 'TCG', 'Sample', false),
];
const e = x => x.event, verified = x => x.valid;
const result = compareDecks(target, cohorts, e, verified);
assert.equal(result.count, 3);
assert.equal(result.first, '2026-09-22');
assert.equal(result.last, '2026-12-20');
assert.deepEqual(result.missing, [
  {id:3, section:'main', lists:3, typical:2},
  {id:4, section:'extra', lists:2, typical:1},
]);
assert.deepEqual(result.uncommon, [{id:2, section:'main', lists:0, copies:1, typical:null}]);
assert.equal(compareDecks(target, cohorts.slice(0, 3), e, verified).count, 2);
assert.match(compareDecks(target, [target], e, verified).reason, /Fewer than 3/);
assert.match(compareDecks({...target, archetype:'Unknown'}, cohorts, e, verified).reason, /verified deck/);
assert.match(compareDecks({...target, valid:false}, cohorts, e, verified).reason, /verified deck/);
assert.match(compareDecks({...target, main:new Map()}, cohorts, e, verified).reason, /verified deck/);
const manyPeers = [
  target, ...Array.from({length:5}, (_,i) => d(i+20, '2026-12-20', [[1,38],[3,2]], Array.from({length:10}, (_,j)=>[j+50,1]), i===0 ? [[5,1]] : []))
];
const limited = compareDecks(target, manyPeers, e, verified);
assert.equal(limited.missing.length, 6);
assert.deepEqual(limited.uncommon.find(row=>row.id===5), {id:5, section:'side', lists:1, copies:1, typical:1});
const exactThreshold = compareDecks(target, [target, ...Array.from({length:5},(_,i)=>d(i+30,'2026-12-20',i<3?[[1,38],[3,2]]:[[1,40]], [], []))], e, verified);
assert.equal(exactThreshold.missing[0].lists,3);

const catalog = read('cards.json'), snapshot = read('decks.json');
const known = new Set(catalog.cards.map(c=>c[0])), names = new Map(catalog.cards.map(c=>[c[0],c[1]]));
const decks = snapshot.decks.map(([id, idx, , archetype, , , , , ...raw]) => {
  const maps = raw.map(a=>{
    const m=new Map();
    for(let i=0;i<a.length;i+=2){const cid=catalog.aliases[a[i]]??a[i];m.set(cid,(m.get(cid)||0)+a[i+1]);}
    return m;
  });
  return {id, archetype, event:{date:snapshot.events[idx][1],format:snapshot.events[idx][2]}, valid:!!formatYdk(raw, known,catalog.aliases).text,
    main:maps[0], extra:maps[1], side:maps[2]};
});
let found;
for(const deck of decks){
  const r=compareDecks(deck,decks,e,verified,id=>names.get(id));
  if(!r.reason && r.missing.length && r.uncommon.length){
    found={deck, r};break;
  }
}
assert.ok(found, 'A real example with both comparison groups exists');
for(const row of [...found.r.missing,...found.r.uncommon]){
  assert.ok(known.has(row.id));
  assert.ok(row.lists>=0 && row.lists<=found.r.count);
}
console.log(`Comparison fixtures + deck ${found.deck.id}: ${found.r.count} peers, ${found.r.missing.length} absent common and ${found.r.uncommon.length} uncommon rows.`);
