"""Zeigt Fahrten (Zeiten, Halte) einer Flix-Buchung, ohne persönliche Daten."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from check import get, FLIX
d = get(FLIX.format(os.environ["FLIX_ORDER"], ""))
for t in d.get("trips", []):
    for r in t.get("rides", []):
        print("RIDE", (r.get("line") or {}).get("code"), "status", (r.get("status") or {}).get("progress"))
        for c in r.get("calls", []):
            print("  CALL", (c.get("stop") or {}).get("name"), "ab", (c.get("departure") or {}).get("scheduled"), "an", (c.get("arrival") or {}).get("scheduled"))
