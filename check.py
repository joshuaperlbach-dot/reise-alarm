#!/usr/bin/env python3
"""Reise-Alarm: holt Echtzeit der FlixTrain-Fahrt (Flix-Fahrtverfolgung), schreibt sie in
docs/status.json für die Reise-Seite und schickt bei Verspätung/Gleiswechsel ntfy-Pushes.

DB-Züge sind von GitHub aus nicht abfragbar (DB blockt Server- und VPN-Adressen);
für sie gelten die Planzeiten, der Anschluss wird mit der echten Flix-Ankunft gerechnet.

  python check.py           normaler Lauf (vom Zeitplan)
  python check.py --test    Test-Push mit dem aktuellen Stand
  python check.py --route   Flix-Streckenverlauf für die Karte speichern
"""
import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")
ROOT = os.path.dirname(os.path.abspath(__file__))
TRIPS_FILE = os.path.join(ROOT, "docs", "trips.json")
STATUS_FILE = os.path.join(ROOT, "docs", "status.json")
STATE_FILE = os.path.join(ROOT, "state.json")
FLIX = "https://global.api.flixbus.com/gis/v3/order/{}{}?apiKey=7781b8fa-07cf-4ab7-8b62-1f3178523ba0"

DELAY_MIN = 5        # ab so vielen Minuten Verspätung melden
DELAY_STEP = 5       # erneut melden, wenn sich die Verspätung um so viel ändert
SUMMARY_HOUR = 18    # Übersicht am Vortag ab dieser Uhrzeit
WINDOW_BEFORE = 180  # am Reisetag ab so vielen Min. vor der ersten Fahrt aktualisieren
WINDOW_AFTER = 45


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (reise-alarm)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def at(d, hm):
    return datetime.combine(d, datetime.strptime(hm.replace("≈", "").strip(), "%H:%M").time(), TZ)


def push(title, message, priority=3, tags=None):
    topic = os.environ.get("NTFY_TOPIC")
    print(f"\n>>> PUSH [{priority}] {title}\n{message}\n")
    if not topic:
        print("(kein NTFY_TOPIC gesetzt, Push nur im Log)")
        return
    payload = {"topic": topic, "title": title, "message": message, "priority": priority, "tags": tags or []}
    if os.environ.get("PAGE_URL"):
        payload["click"] = os.environ["PAGE_URL"]
    req = urllib.request.Request("https://ntfy.sh", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


# ---------- Flix ----------

def dev_seconds(dev):
    if dev is None:
        return None
    if isinstance(dev, (int, float)):
        return dev
    for k in ("deviation_seconds", "seconds", "value"):
        if isinstance(dev.get(k), (int, float)):
            return dev[k]
    return None


def flix_ride(order, line):
    d = get(FLIX.format(order, ""))
    for trip in d.get("trips", []):
        for ride in trip.get("rides", []):
            if (ride.get("line") or {}).get("code", "").replace(" ", "").lower() == line.replace(" ", "").lower():
                return ride
    raise RuntimeError(f"Fahrt {line} nicht in Buchung {order} gefunden")


def call_info(call, kind, ride_dev):
    ev = call.get(kind) or {}
    sched = datetime.fromisoformat(ev["scheduled"].replace("Z", "+00:00")).astimezone(TZ)
    sec = dev_seconds(ev.get("deviation"))
    if sec is None:
        sec = ride_dev  # Abweichung der ganzen Fahrt, falls am Halt noch keine steht
    real = sched + timedelta(seconds=sec or 0)
    pl = ev.get("platform") or {}
    return {"planned": sched.isoformat(), "real": real.isoformat(), "time": real.strftime("%H:%M"),
            "delay": None if sec is None else round(sec / 60), "cancelled": False,
            "plannedPlatform": pl.get("planned"), "platform": pl.get("actual") or pl.get("planned"), "remarks": []}


def match(call, name):
    n = (call.get("stop") or {}).get("name", "").lower()
    return any(all(w in n for w in alt.lower().replace("(", " ").replace(")", " ").split()) for alt in name.split("|"))


def flix_live(step):
    """Echtzeit für einen Flix-Schritt: Abfahrt, Ankunft, Zwischenhalte, Zugposition."""
    f = step["flix"]
    ride = flix_ride(f["order"], step["line"])
    st = ride.get("status") or {}
    ride_dev = dev_seconds(st.get("deviation"))
    calls = ride.get("calls") or []
    dep = next((c for c in calls if match(c, f["from"])), calls[0] if calls else None)
    arr = next((c for c in calls if match(c, f["to"])), calls[-1] if calls else None)
    out = {"progress": st.get("progress"), "stops": [], "location": None}
    if dep:
        out["dep"] = call_info(dep, "departure", ride_dev)
    if arr:
        out["arr"] = call_info(arr, "arrival", ride_dev)
    for c in calls:
        s = c.get("stop") or {}
        loc = s.get("location") or {}
        ev = c.get("arrival") or c.get("departure") or {}
        info = call_info(c, "arrival" if c.get("arrival") else "departure", ride_dev) if ev.get("scheduled") else {}
        out["stops"].append({"name": s.get("name", "").replace(" (FlixTrain)", "").replace(" Central Station", " Hbf"),
                             "lat": loc.get("latitude"), "lon": loc.get("longitude"), "time": info.get("time"), "delay": info.get("delay")})
    loc = ride.get("location")
    if isinstance(loc, dict):
        lat = loc.get("latitude") or (loc.get("coordinates") or {}).get("latitude")
        lon = loc.get("longitude") or (loc.get("coordinates") or {}).get("longitude")
        if lat and lon:
            out["location"] = {"lat": lat, "lon": lon}
    return out


def decode_polyline(s, prec=5):
    pts, i, lat, lng, f = [], 0, 0, 0, 10 ** prec
    while i < len(s):
        for which in (0, 1):
            shift = res = 0
            while True:
                b = ord(s[i]) - 63
                i += 1
                res |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            v = ~(res >> 1) if res & 1 else res >> 1
            if which == 0:
                lat += v
            else:
                lng += v
        pts.append([round(lng / f, 4), round(lat / f, 4)])
    return pts


def save_route(trip):
    for i, s in enumerate(trip["steps"]):
        if not s.get("flix"):
            continue
        ride_id = flix_ride(s["flix"]["order"], s["line"])["id"]
        data = get(FLIX.format(s["flix"]["order"], "/route"))
        pts = []
        for r in data:
            if r.get("ride_uuid") != ride_id:
                continue
            for seg in sorted(r.get("segments", []), key=lambda x: x.get("segment_sequence", 0)):
                pts += decode_polyline(seg.get("polyline", ""))
        thin = [p for k, p in enumerate(pts) if k % max(1, len(pts) // 400) == 0] + pts[-1:]
        out = os.path.join(ROOT, "docs", "geo", f"route-{trip['id']}-{i}.json")
        json.dump(thin, open(out, "w"), separators=(",", ":"))
        print(f"Strecke Schritt {i}: {len(pts)} Punkte -> {len(thin)}")


# ---------- Auswertung ----------

def run_trip(trip, state, status, now, summary_only=False):
    d = date.fromisoformat(trip["date"])
    st = state.setdefault(trip["id"], {"legs": {}, "transfers": {}, "summary": False})
    live = status.setdefault(trip["id"], {"legs": {}, "transfers": {}, "flix": {}})
    steps = trip["steps"]

    for i, s in enumerate(steps):
        if not s.get("flix"):
            continue
        fl = flix_live(s)
        live["flix"][str(i)] = {k: fl[k] for k in ("progress", "stops", "location")}
        for kind in ("dep", "arr"):
            info = fl.get(kind)
            if not info:
                continue
            key = f"{i}-{kind}"
            live["legs"][key] = info
            if summary_only:
                continue
            old = st["legs"].get(key, {})
            label = f"{s['line']} {'ab' if kind == 'dep' else 'an'} {s['from'] if kind == 'dep' else s['to']}"
            plan = s["dep"] if kind == "dep" else s["arr"]
            msgs, prio = [], 3
            delay, rep = info["delay"] or 0, old.get("delay", 0)
            if delay >= DELAY_MIN and abs(delay - rep) >= DELAY_STEP:
                msgs.append(f"+{delay} Min.: jetzt {info['time']} statt {plan}")
                prio, rep = (4 if delay >= 20 else 3), delay
            elif delay < DELAY_MIN and rep >= DELAY_MIN:
                msgs.append(f"Wieder fast pünktlich: {info['time']}")
                rep = delay
            plat, oldplat = info["platform"], old.get("platform")
            if plat and oldplat and plat != oldplat:
                msgs.append(f"Gleiswechsel: jetzt Gleis {plat} (vorher {oldplat})")
                prio = max(prio, 4)
            elif plat and not oldplat:
                msgs.append(f"Gleis {plat}")
            if msgs and not (kind == "arr" and old.get("done")):
                push(label, "\n".join(msgs), priority=prio, tags=["train"])
            st["legs"][key] = {"delay": rep, "platform": plat or oldplat,
                               "done": datetime.fromisoformat(info["real"]) < now - timedelta(minutes=5)}

    # Anschlüsse: echte Ankunft gegen echte oder geplante Abfahrt
    for t in trip.get("transfers", []):
        a = live["legs"].get(t["from"])
        if not a:
            continue
        bi, bk = t["to"].split("-")
        b = live["legs"].get(t["to"]) or {"real": at(d, steps[int(bi)][bk]).isoformat(), "cancelled": False}
        slack = round((datetime.fromisoformat(b["real"]) - datetime.fromisoformat(a["real"])).total_seconds() / 60)
        ok = slack >= t["min"]
        tk = f"{t['from']}>{t['to']}"
        was_ok = st["transfers"].get(tk, {}).get("ok", True)
        live["transfers"][tk] = {"slack": slack, "ok": ok, "min": t["min"]}
        if summary_only:
            continue
        if not ok and was_ok:
            push(f"Anschluss wackelt: {t['label']}",
                 f"Nur noch {slack} Min. zum Umsteigen (nötig ca. {t['min']}).\n\n{t.get('fallback', '')}",
                 priority=5, tags=["rotating_light"])
        elif ok and not was_ok:
            push(f"Anschluss klappt wieder: {t['label']}", f"{slack} Min. zum Umsteigen.", tags=["white_check_mark"])
        st["transfers"][tk] = {"ok": ok}


def summary_text(trip, status):
    live = status.get(trip["id"], {})
    lines = []
    for i, s in enumerate(trip["steps"]):
        if not s.get("k"):
            continue
        dep = (live.get("legs") or {}).get(f"{i}-dep")
        t = dep["time"] + (f" (+{dep['delay']})" if dep.get("delay") else "") if dep else s["dep"]
        lines.append(f"{t}  {s['line']} ab {s['from']}" + (f", Gl. {dep['platform']}" if dep and dep.get("platform") else ""))
    for tk, tr in (live.get("transfers") or {}).items():
        if not tr["ok"]:
            lines.append(f"⚠ Anschluss knapp: {tr['slack']} Min.")
    return "\n".join(lines)


def main():
    now = datetime.now(TZ)
    trips = load(TRIPS_FILE, [])
    state = load(STATE_FILE, {})
    status = load(STATUS_FILE, {})

    if "--active" in sys.argv:
        for trip in trips:
            d = date.fromisoformat(trip["date"])
            steps = [s for s in trip["steps"] if s.get("k")]
            if d == now.date() and at(d, steps[0]["dep"]) - timedelta(minutes=WINDOW_BEFORE) <= now <= at(d, steps[-1]["arr"]) + timedelta(minutes=WINDOW_AFTER):
                sys.exit(0)
        sys.exit(1)

    if "--route" in sys.argv:
        for trip in trips:
            if date.fromisoformat(trip["date"]) >= now.date():
                save_route(trip)
        return

    if "--test" in sys.argv:
        for trip in trips:
            if date.fromisoformat(trip["date"]) < now.date():
                continue
            run_trip(trip, state, status, now, summary_only=True)
            push("Reise-Alarm Test", "Push kommt an ✓\n\n" + trip["title"] + "\n" + summary_text(trip, status), tags=["white_check_mark"])
        status["_updated"] = now.isoformat(timespec="seconds")
        save(STATUS_FILE, status)
        return

    touched = False
    for trip in trips:
        d = date.fromisoformat(trip["date"])
        steps = [s for s in trip["steps"] if s.get("k")]
        first, last = at(d, steps[0]["dep"]), at(d, steps[-1]["arr"])
        st = state.setdefault(trip["id"], {"legs": {}, "transfers": {}, "summary": False})
        try:
            if now.date() == d - timedelta(days=1) and now.hour >= SUMMARY_HOUR and not st.get("summary"):
                run_trip(trip, state, status, now, summary_only=True)
                push(f"Morgen: {trip['title']}", summary_text(trip, status), tags=["train"])
                st["summary"] = touched = True
            elif now.date() == d and first - timedelta(minutes=WINDOW_BEFORE) <= now <= last + timedelta(minutes=WINDOW_AFTER):
                run_trip(trip, state, status, now)
                touched = True
        except Exception as e:  # noqa: BLE001
            print(f"Fehler bei {trip['id']}: {e}")
            if not st.get("error_sent"):
                push("Reise-Alarm: Abfrage klappt gerade nicht", f"{e}\nBitte selbst in der Flix-App schauen.")
                st["error_sent"] = True
                touched = True
    if not touched:
        print("Gerade keine Reise im Prüffenster.")
        return
    status["_updated"] = now.isoformat(timespec="seconds")
    save(STATE_FILE, state)
    save(STATUS_FILE, status)


if __name__ == "__main__":
    main()
