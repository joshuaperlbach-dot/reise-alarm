// Kleiner Wrapper um db-vendo-client (Daten wie im DB Navigator / bahn.de, inkl. FlixTrain).
// Probiert mehrere DB-Schnittstellen nacheinander, falls eine blockt.
// node db.mjs locations "Berlin Südkreuz"
// node db.mjs departures|arrivals <stopId> <whenISO> <durationMin>
import { createClient } from 'db-vendo-client'

const UA = 'reise-alarm (github.com/joshuaperlbach-dot/reise-alarm)'
const PROFILES = (process.env.DB_PROFILES || 'dbnav,dbweb,db,dbbahnhof').split(',')
const [cmd, a, b, c] = process.argv.slice(2)

const errors = []
for (const name of PROFILES) {
	try {
		const { profile } = await import(`db-vendo-client/p/${name}/index.js`)
		const client = createClient(profile, UA)
		let out
		if (cmd === 'locations') {
			out = await client.locations(a, { results: 3, addresses: false, poi: false })
		} else if (cmd === 'departures' || cmd === 'arrivals') {
			const res = await client[cmd](a, { when: new Date(b), duration: Number(c || 40), remarks: true })
			out = res[cmd] || res
		} else {
			throw new Error('unbekannter Befehl: ' + cmd)
		}
		console.error(`[db.mjs] ${cmd} über ${name} ok`)
		process.stdout.write(JSON.stringify(out))
		process.exit(0)
	} catch (e) {
		errors.push(`${name}: ${e.message}${e.statusCode ? ' (HTTP ' + e.statusCode + ')' : ''}`)
	}
}
console.error(errors.join(' | '))
process.exit(1)
