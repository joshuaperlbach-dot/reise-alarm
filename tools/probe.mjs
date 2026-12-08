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
const ort = JSON.parse(await p.evaluate(async () => (await fetch('/web/api/reiseloesung/orte?suchbegriff=Berlin%20S%C3%BCdkreuz&typ=ALL&limit=1')).text()))[0]
console.log('ortId', ort.id)
const vm = ['ICE','EC_IC','IR','REGIONAL','SBAHN','BUS','SCHIFF','UBAHN','TRAM','ANRUFPFLICHTIG'].map(v => 'verkehrsmittel[]=' + v).join('&')
const variants = {
  'mit ortId': `/web/api/reiseloesung/abfahrten?datum=${datum}&zeit=${zeit}&ortExtId=${ort.extId}&ortId=${encodeURIComponent(ort.id)}&mitVias=true&maxVias=8&${vm}`,
  'ohne vias': `/web/api/reiseloesung/abfahrten?datum=${datum}&zeit=${zeit}&ortExtId=${ort.extId}&ortId=${encodeURIComponent(ort.id)}&${vm}`,
}
for (const [name, url] of Object.entries(variants)) {
  const res = await p.evaluate(async u => { const r = await fetch(u, { headers: { Accept: 'application/json' } }); return { s: r.status, t: (await r.text()).slice(0, 1200) } }, url)
  console.log(`\n=== ${name}: HTTP ${res.s}\n${res.t}`)
}
const q = await ctx.newPage()
const r3 = await q.goto('https://www.bahnhof.de/api/boards/departures?evaNumbers=8011113&duration=60&locale=de').catch(e => null)
console.log('\n=== bahnhof.de:', r3?.status(), (await r3?.text().catch(() => ''))?.slice(0, 1200))
await b.close()
