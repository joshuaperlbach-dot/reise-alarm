// Testet, ob bahn.de-Abfragen aus einem echten Browser auf dem Runner durchkommen.
import { chromium } from 'playwright'
const b = await chromium.launch()
const ctx = await b.newContext({ locale: 'de-DE', timezoneId: 'Europe/Berlin',
  userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36' })
const p = await ctx.newPage()
const r0 = await p.goto('https://www.bahn.de/', { waitUntil: 'domcontentloaded' })
console.log('bahn.de Startseite:', r0?.status())
const now = new Date(Date.now() + 3600e3).toISOString()
const [datum, zeit] = [now.slice(0, 10), now.slice(11, 16) + ':00']
for (const [name, url] of [
  ['abfahrten', `/web/api/reiseloesung/abfahrten?datum=${datum}&zeit=${zeit}&ortExtId=8011113&mitVias=true&maxVias=3`],
  ['ankuenfte', `/web/api/reiseloesung/ankuenfte?datum=${datum}&zeit=${zeit}&ortExtId=8000105&mitVias=true&maxVias=3`],
  ['orte', `/web/api/reiseloesung/orte?suchbegriff=Lang%20G%C3%B6ns&typ=ALL&limit=2`],
]) {
  const res = await p.evaluate(async u => { const r = await fetch(u, { headers: { Accept: 'application/json' } }); return { s: r.status, t: (await r.text()).slice(0, 1500) } }, url)
  console.log(`\n=== ${name}: HTTP ${res.s}\n${res.t}`)
}
// bahnhof.de als Alternative
const r2 = await p.evaluate(async () => { const r = await fetch('https://www.bahnhof.de/api/boards/departures?evaNumbers=8011113&duration=60&locale=de'); return { s: r.status, t: (await r.text()).slice(0, 800) } }).catch(e => ({ s: 'err', t: String(e) }))
console.log('\n=== bahnhof.de:', r2.s, r2.t)
await b.close()
