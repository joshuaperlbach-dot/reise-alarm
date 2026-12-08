// Kleiner Wrapper um db-vendo-client (Daten wie im DB Navigator, inkl. FlixTrain).
// node db.mjs locations "Berlin Südkreuz"
// node db.mjs departures|arrivals <stopId> <whenISO> <durationMin>
import { createClient } from 'db-vendo-client'
import { profile as dbnav } from 'db-vendo-client/p/dbnav/index.js'

const client = createClient(dbnav, 'reise-alarm (github.com/joshuaperlbach-dot/reise-alarm)')
const [cmd, a, b, c] = process.argv.slice(2)

let out
try {
if (cmd === 'locations') {
	out = await client.locations(a, { results: 3, addresses: false, poi: false })
} else if (cmd === 'departures' || cmd === 'arrivals') {
	const res = await client[cmd](a, { when: new Date(b), duration: Number(c || 40), remarks: true })
	out = res[cmd] || res
} else {
	throw new Error('unbekannter Befehl: ' + cmd)
}
} catch (e) {
	console.error(`${e.name}: ${e.message}${e.statusCode ? ' (HTTP ' + e.statusCode + ')' : ''}${e.code ? ' ' + e.code : ''}`)
	process.exit(1)
}
process.stdout.write(JSON.stringify(out))
