// Tournament kinds come from recorded names only: every kind, look-alikes and the recorded events.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { EVENT_KINDS, eventKind } = require('../engine.js');
for (const [kind, names] of Object.entries({
  ycs: ['YCS Bologna', 'Genesys YCS Orlando', 'YCSJ Tokyo', 'Team YCS Las Vegas', 'Genesys Proto-YCS Sydney', 'North and Latin America Remote Duel YCS'],
  regional: ['Tirana WCQ Regional', 'Olathe Genesys Regional', 'WCQ2026 China Mainland Qualifying Regional - Beijing Station'],
  championship: ['European WCQ 2026', 'France National Championship 2026', 'Victoria State Championships 2026', 'Yu-Gi-Oh! Japan Championship 2026', 'WCQ2026 Asia Finals'],
  other: ['Genesys Weekly #43', 'UK Open London 2027', 'Goddess Cup', 'Genesys Mega Challenge - Italy Nationals 2026', 'YCSomething', '']
})) for (const name of names) assert.equal(eventKind(name), kind, name);

const { events } = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json'))), found = new Map(EVENT_KINDS.map(([k]) => [k, 0]));
for (const [name] of events) found.set(eventKind(name), found.get(eventKind(name)) + 1);
assert.equal(found.size, EVENT_KINDS.length); for (const [kind, n] of found) assert.ok(n, kind);
console.log('event kinds passed', Object.fromEntries(found));
