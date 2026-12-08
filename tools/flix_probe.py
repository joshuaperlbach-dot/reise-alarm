"""Zeigt die Struktur der Flix-Fahrtdaten (ohne persönliche Daten, das Log ist öffentlich)."""
import json, os, urllib.request
KEY = "7781b8fa-07cf-4ab7-8b62-1f3178523ba0"
OID = os.environ["FLIX_ORDER"]
SAFE = {"code", "direction", "progress", "deviation_seconds", "deviation_class", "deviation_type", "platform", "name", "city_name",
        "scheduled_timestamp", "departure", "arrival", "timestamp", "sequence", "type", "is_round_trip", "brand", "status", "updated_at",
        "deviation_timestamp", "from_city_name", "to_city_name", "segment_sequence", "has_arrived_at_next_stop", "next_stop_sequence", "lat", "lon", "uuid", "id"}
def show(o, path="", depth=0):
    if depth > 9: return
    if isinstance(o, dict):
        for k, v in o.items():
            p = f"{path}.{k}"
            if isinstance(v, (dict, list)): show(v, p, depth + 1)
            else: print(p, "=", (repr(v)[:80] if k in SAFE else f"<{type(v).__name__}>"))
    elif isinstance(o, list):
        print(path, f"[{len(o)}]")
        for i, v in enumerate(o[:3]): show(v, f"{path}[{i}]", depth + 1)
for suffix in ("", "/route"):
    req = urllib.request.Request(f"https://global.api.flixbus.com/gis/v3/order/{OID}{suffix}?apiKey={KEY}", headers={"User-Agent": "Mozilla/5.0"})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    print(f"\n===== order{suffix}")
    if suffix: print("Anzahl Rides:", len(d), "Segmente:", [len(r.get("segments", [])) for r in d]); show(d[0]["segments"][0] if d and d[0].get("segments") else {}, "seg0")
    else: show(d)
