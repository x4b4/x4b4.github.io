// Offline trend arithmetic, date boundaries, sample thresholds and public data.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {deckTrends} = require('../engine.js');
const latest = '2026-12-20';
const rows = (name, count, date, format = 'TCG') => Array.from({length:count}, () => ({archetype:name,event:{date,format}}));
const decks = [
  ...rows('A',2,'2026-10-22'), ...rows('B',5,'2026-11-20'), ...rows('Unknown',3,'2026-11-20'),
  ...rows('A',3,'2026-11-21'), ...rows('B',2,'2026-12-20'), ...rows('C',6,'2026-12-20'),
  ...rows('Unknown',8,'2026-12-20'), ...rows('Tiny',1,'2026-12-20'),
  ...rows('Outdated',20,'2026-10-21'), ...rows('Future',20,'2026-12-21'),
  ...rows('Mixed',30,'2026-12-20','OCG'), ...rows('Mixed',30,'2026-12-20','Genesys')
];
const e = d => d.event;
const result = deckTrends(decks,e,latest,'TCG');
assert.deepEqual(result.prior,{start:'2026-10-22',end:'2026-11-20',total:10});
assert.deepEqual(result.recent,{start:'2026-11-21',end:'2026-12-20',total:20});
assert.deepEqual(result.rising,[{archetype:'C',before:0,after:6,beforeShare:0,afterShare:30,change:30}]);
assert.deepEqual(result.falling,[
  {archetype:'B',before:5,after:2,beforeShare:50,afterShare:10,change:-40},
  {archetype:'A',before:2,after:3,beforeShare:20,afterShare:15,change:-5}
]); // raw counts can increase while share falls
assert.match(deckTrends(decks,e,latest,'All').reason,/one format/);
assert.match(deckTrends(decks,e,latest,'OCG').reason,/10 recorded/);
assert.match(deckTrends(decks,e,'invalid','TCG').reason,/No recorded/);
assert.match(deckTrends([],e,latest,'TCG').reason,/10 recorded/);
const balanced = deckTrends([...rows('A',10,'2026-10-22'), ...rows('A',20,'2026-12-20')],e,latest,'TCG');
assert.deepEqual(balanced.rising,[]); assert.deepEqual(balanced.falling,[]);
const many = deckTrends([...Array.from({length:7},(_,i)=>rows('Old'+i,3,'2026-11-20')).flat(),
                          ...Array.from({length:7},(_,i)=>rows('New'+i,3,'2026-12-20')).flat()],e,latest,'TCG');
assert.equal(many.rising.length,5); assert.equal(many.falling.length,5);
assert.equal(many.rising[0].archetype,'New0');
assert.equal(many.falling[0].archetype,'Old0');
const every = deckTrends(decks.concat(rows('Low',3,'2026-11-20')),e,latest,'TCG',1);
assert.equal(every.falling.length,1);
const seven = deckTrends([...Array.from({length:7},(_,i)=>rows('Old'+i,3,'2026-11-20')).flat(),
                           ...Array.from({length:7},(_,i)=>rows('New'+i,3,'2026-12-20')).flat()],e,latest,'TCG',Infinity);
assert.equal(seven.rising.length,7); assert.equal(seven.falling.length,7);

const data = JSON.parse(fs.readFileSync(path.join(__dirname,'../data/decks.json'),'utf8'));
const realLatest = data.events.map(x=>x[1]).sort().at(-1);
const real = data.decks.map(d=>({archetype:d[3],event:{date:data.events[d[1]][1],format:data.events[d[1]][2]}}));
let verified=0;
for(const fmt of ['TCG','OCG','Genesys']) {
  const r = deckTrends(real,e,realLatest,fmt);
  const prior = real.filter(d=>d.event.format===fmt && d.event.date>=r.prior.start && d.event.date<=r.prior.end);
  const recent = real.filter(d=>d.event.format===fmt && d.event.date>=r.recent.start && d.event.date<=r.recent.end);
  assert.equal(r.prior.total,prior.length);
  assert.equal(r.recent.total,recent.length);
  if(r.reason) {assert.ok(prior.length<10 || recent.length<10);continue;}
  verified++;
  const check = (group, sign) => {
    assert.ok(group.length<=5);
    for(const row of group) {
      assert.equal(row.before,prior.filter(d=>d.archetype===row.archetype).length);
      assert.equal(row.after,recent.filter(d=>d.archetype===row.archetype).length);
      assert.ok(row.before+row.after>=3);
      assert.equal(row.change,row.afterShare-row.beforeShare);
      assert.equal(Math.sign(row.change),sign);
    }
  };
  check(r.rising,1);check(r.falling,-1);
  console.log(fmt+': '+prior.length+' prior, '+recent.length+' recent, '+r.rising.length+' up and '+r.falling.length+' down.');
}
assert.ok(verified>0,'At least one public format has a substantial trend sample');
