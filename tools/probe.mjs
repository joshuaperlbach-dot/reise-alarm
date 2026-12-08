// Testet, ob die Flix-Fahrtverfolgung vom Runner aus erreichbar ist, und zeigt die JSON-Antworten.
import { chromium } from 'playwright'
const ORDER = process.env.FLIX_ORDER || '3403676701'
const b = await chromium.launch()
const ctx = await b.newContext({ locale: 'de-DE', timezoneId: 'Europe/Berlin' })
const p = await ctx.newPage()
const seen = []
p.on('response', async r => {
  const ct = r.headers()['content-type'] || ''
  if (ct.includes('json')) { let t = ''; try { t = (await r.text()).slice(0, 700) } catch {} seen.push(`${r.status()} ${r.url().slice(0, 160)}\n   ${t.replace(/\s+/g, ' ')}`) }
})
const r = await p.goto(`https://www.flixbus.de/track/order/${ORDER}`, { waitUntil: 'domcontentloaded', timeout: 45000 }).catch(e => (console.log('goto', e.message), null))
console.log('Seite:', r?.status(), p.url())
await p.waitForTimeout(12000)
console.log('TEXT:', (await p.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ').slice(0, 900))
console.log('\n=== JSON-Antworten:\n' + seen.slice(0, 15).join('\n'))
await b.close()
