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
// 1) Verbindungssuche (wie die Suche auf bahn.de)
const body = { abfahrtsHalt: ort.id, anfrageZeitpunkt: `${datum}T${zeit}`, ankunftsHalt: 'A=1@O=Frankfurt(Main)Hbf@X=8663785@Y=50107149@U=80@L=8000105@', ankunftSuche: 'ABFAHRT', klasse: 'KLASSE_2', produktgattungen: ['ICE','EC_IC','IR','REGIONAL','SBAHN','BUS','SCHIFF','UBAHN','TRAM','ANRUFPFLICHTIG'], reisende: [{ typ: 'ERWACHSENER', ermaessigungen: [{ art: 'KEINE_ERMAESSIGUNG', klasse: 'KLASSENLOS' }], alter: [], anzahl: 1 }], schnelleVerbindungen: true, sitzplatzOnly: false, bikeCarriage: false, reservierungsKontingenteVorhanden: false, nurDeutschlandTicketVerbindungen: false, deutschlandTicketVorhanden: false }
const res = await p.evaluate(async b => { const r = await fetch('/web/api/angebote/fahrplan', { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(b) }); return { s: r.status, t: (await r.text()).slice(0, 1500) } }, body)
console.log(`\n=== fahrplan: HTTP ${res.s}\n${res.t}`)
// 2) Abfahrtstafel-Seite auf bahnhof.de (HTML)
const q = await ctx.newPage()
for (const u of ['https://www.bahnhof.de/berlin-suedkreuz/abfahrt', 'https://www.bahnhof.de/berlin-suedkreuz/abfahrt?transport=FERNVERKEHR']) {
  const r3 = await q.goto(u, { waitUntil: 'networkidle' }).catch(e => null)
  const txt = await q.evaluate(() => document.body.innerText).catch(() => '')
  console.log('\n=== bahnhof.de Seite', u, r3?.status(), txt.replace(/\s+/g, ' ').slice(0, 1200))
  const api = []
}
await b.close()
