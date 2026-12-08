#!/usr/bin/env python3
"""Holt OSM-Gebäude, Gleise und Straßen rund um jede Station aus docs/trips.json
und speichert sie vereinfacht als docs/geo/<id>.json (lokale Meter, Norden oben)."""
import json, math, os, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = int(os.environ.get("RADIUS", "260"))
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]


def query(lat, lon):
    q = f"""[out:json][timeout:90];
(way["building"](around:{R+60},{lat},{lon});
 way["railway"~"^(rail|light_rail|subway|platform)$"](around:{R+60},{lat},{lon});
 way["public_transport"="platform"](around:{R+60},{lat},{lon});
 way["highway"~"^(primary|secondary|tertiary|residential|unclassified|pedestrian|living_street)$"](around:{R+60},{lat},{lon});
 way["leisure"="park"](around:{R+60},{lat},{lon});
 way["landuse"~"^(grass|forest|meadow)$"](around:{R+60},{lat},{lon}););
out geom;"""
    data = urllib.parse.urlencode({"data": q}).encode()
    for url in OVERPASS * 2:
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "reise-alarm (github.com/joshuaperlbach-dot/reise-alarm)"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            print("Overpass-Fehler", url, e); time.sleep(5)
    raise RuntimeError("Overpass nicht erreichbar")


def main():
    trips = json.load(open(os.path.join(ROOT, "docs", "trips.json"), encoding="utf-8"))
    for trip in trips:
        for pl in trip.get("places", []):
            if "lat" not in pl:
                continue
            out = os.path.join(ROOT, "docs", "geo", f"{pl['id']}.json")
            if os.path.exists(out) and "--force" not in sys.argv:
                continue
            lat, lon = pl["lat"], pl["lon"]
            kx, ky = 111320 * math.cos(math.radians(lat)), 110540
            P = lambda g: [round((g["lon"] - lon) * kx), round(-(g["lat"] - lat) * ky)]
            res = query(lat, lon)
            b, rails, roads, plat, green = [], [], [], [], []
            for el in res.get("elements", []):
                pts = [P(g) for g in el.get("geometry", [])]
                if len(pts) < 2 or all(abs(x) > R or abs(y) > R for x, y in pts):
                    continue
                # Punkte, die sich nicht bewegen, rauswerfen
                pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
                t = el.get("tags", {})
                if "building" in t:
                    lv = t.get("building:levels")
                    try:
                        h = min(12, max(1, int(float(lv))))
                    except (TypeError, ValueError):
                        h = 3 if t.get("building") not in ("garage", "shed", "roof") else 1
                    b.append({"p": pts, "h": h})
                elif t.get("railway") == "platform" or t.get("public_transport") == "platform":
                    plat.append(pts)
                elif "railway" in t:
                    rails.append(pts)
                elif "highway" in t:
                    roads.append({"p": pts, "w": 2 if t["highway"] in ("primary", "secondary") else 1})
                else:
                    green.append(pts)
            json.dump({"r": R, "buildings": b, "rails": rails, "platforms": plat, "roads": roads, "green": green},
                      open(out, "w", encoding="utf-8"), separators=(",", ":"))
            print(f"{pl['id']}: {len(b)} Gebäude, {len(rails)} Gleise, {len(roads)} Straßen -> {os.path.getsize(out)//1024} KB")
            time.sleep(3)


if __name__ == "__main__":
    main()
