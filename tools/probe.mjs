// Untersucht die Struktur der bahnhof.de-Abfahrtstafel.
import { chromium } from 'playwright'
const b = await chromium.launch()
const ctx = await b.newContext({ locale: 'de-DE', timezoneId: 'Europe/Berlin' })
const p = await ctx.newPage()
const seen = []
p.on('response', async r => { const ct = r.headers()['content-type'] || ''; if (ct.includes('json') || r.url().includes('_rsc') || r.url().includes('/api/')) seen.push(`${r.status()} ${ct.slice(0,30)} ${r.url().slice(0,200)}`) })
for (const u of ['https://www.bahnhof.de/berlin-suedkreuz/abfahrt', 'https://www.bahnhof.de/frankfurt-main-hbf/abfahrt']) {
  const r = await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 45000 }); await p.waitForFunction(() => document.body.innerText.includes('Gleis'), null, { timeout: 30000 }).catch(() => console.log('kein Gleis-Text'))
  console.log('\n=== URL', u, r?.status(), p.url())
  const rows = await p.evaluate(() => {
    const cands = [...document.querySelectorAll('li, tr, [role=row], article')].filter(e => /Gleis/.test(e.innerText) && e.innerText.length < 600)
    return cands.slice(0, 2).map(e => ({ tag: e.tagName, cls: e.className, aria: e.getAttribute('aria-label'), html: e.outerHTML.slice(0, 2500) }))
  })
  console.log(JSON.stringify(rows, null, 1).slice(0, 5000))
  console.log('TEXT:', (await p.evaluate(() => document.body.innerText)).replace(/\s+/g,' ').slice(0, 600))
  const more = await p.evaluate(() => [...document.querySelectorAll('button, a')].map(e => e.innerText.trim()).filter(t => /später|mehr|früher|weitere/i.test(t)).slice(0, 5))
  console.log('Buttons:', more)
}
console.log('\n=== Netz:\n' + seen.slice(0, 30).join('\n'))
await b.close()
