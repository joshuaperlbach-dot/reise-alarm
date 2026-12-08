#!/usr/bin/env python3
"""Reise-Alarm: prüft Verspätungen, Ausfälle und Gleisänderungen,
schickt ntfy-Pushes und schreibt die Echtzeit in docs/status.json für die Reise-Seite.

Daten: db-vendo-client (DB-Navigator-Daten), enthält DB-Züge und FlixTrains.
Nur Standardbibliothek.

  python check.py           normaler Lauf (vom Zeitplan)
  python check.py --test    Test-Push + was die API gerade zu den Fahrten liefert
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")
ROOT = os.path.dirname(os.path.abspath(__file__))
TRIPS_FILE = os.path.join(ROOT, "docs", "trips.json")
STATUS_FILE = os.path.join(ROOT, "docs", "status.json")
STATE_FILE = os.path.join(ROOT, "state.json")

DELAY_MIN = 5        # ab so vielen Minuten Verspätung melden
DELAY_STEP = 5       # erneut melden, wenn sich die Verspätung um so viel ändert
SUMMARY_HOUR = 18    # Übersicht am Vortag ab dieser Uhrzeit
WINDOW_BEFORE = 150  # am Reisetag ab so vielen Min. vor der ersten Fahrt prüfen
WINDOW_AFTER = 30    # bis so viele Min. nach der letzten Ankunft


# ---------- Hilfsfunktionen ----------

def get(path, **params):
    """Fragt die DB-Daten über db.mjs (db-vendo-client) ab. path wie bei db-rest."""
    parts = path.strip("/").split("/")
    if parts[0] == "locations":
        args = ["locations", params["query"]]
    else:  # stops/<id>/departures|arrivals
        args = [parts[2], parts[1], params["when"], str(params.get("duration", 40))]
    for attempt in range(2):
        r = subprocess.run(["node", os.path.join(ROOT, "db.mjs"), *args],
                           capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            print(r.stderr.strip())
            data = json.loads(r.stdout)
            return {parts[2]: data} if parts[0] == "stops" else data
        err = r.stderr.strip().splitlines()[-1:] or ["unbekannter Fehler"]
    raise RuntimeError(f"DB-Abfrage fehlgeschlagen: {err[0][:400]}")


def norm(s):
    return (s or "").replace(" ", "").lower()


def parse(ts):
    return datetime.fromisoformat(ts) if ts else None


def hhmm(dt):
    return dt.astimezone(TZ).strftime("%H:%M") if dt else "?"


def at(d, hm):
    return datetime.combine(d, datetime.strptime(hm, "%H:%M").time(), TZ)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def push(title, message, priority=3, tags=None, click=None):
    topic = os.environ.get("NTFY_TOPIC")
    print(f"\n>>> PUSH [{priority}] {title}\n{message}\n")
    if not topic:
        print("(kein NTFY_TOPIC gesetzt, Push nur im Log)")
        return
    payload = {"topic": topic, "title": title, "message": message,
               "priority": priority, "tags": tags or []}
    if click or os.environ.get("PAGE_URL"):
        payload["click"] = click or os.environ["PAGE_URL"]
    req = urllib.request.Request(os.environ.get("NTFY_SERVER", "https://ntfy.sh"),
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


# ---------- Fahrten aus dem Reiseplan ableiten ----------

def checks_of(trip):
    """Aus den Schritten mit "watch" werden die Prüfpunkte (Abfahrt/Ankunft)."""
    out = []
    for i, s in enumerate(trip["steps"]):
        w = s.get("watch")
        if not w:
            continue
        line = w.get("line", s["line"])
        if w.get("dep"):
            out.append({"key": f"{i}-dep", "type": "dep", "stop": w["dep"], "line": line,
                        "time": s["dep"], "label": f"{s['line']} ab {s['from']}"})
        if w.get("arr"):
            out.append({"key": f"{i}-arr", "type": "arr", "stop": w["arr"], "line": line,
                        "time": s["arr"], "label": f"{s['line']} an {s['to']}"})
    return out


_stops = {}


def stop_id(q):
    if q.isdigit():
        return q
    if q not in _stops:
        res = get("/locations", query=q, results=1, stops="true", addresses="false", poi="false")
        if not res:
            raise RuntimeError(f"Halt nicht gefunden: {q}")
        _stops[q] = res[0]["id"]
        print(f"Halt '{q}' -> {res[0].get('name')} ({res[0]['id']})")
    return _stops[q]


def lookup(d, c):
    planned = at(d, c["time"])
    kind = "departures" if c["type"] == "dep" else "arrivals"
    data = get(f"/stops/{stop_id(c['stop'])}/{kind}",
               when=(planned - timedelta(minutes=10)).isoformat(), duration=40,
               results=80, remarks="true", linesOfStops="false")
    items = data.get(kind, []) if isinstance(data, dict) else data
    want = norm(c["line"])
    for it in items:
        line = it.get("line") or {}
        names = [norm(line.get(k)) for k in ("name", "fahrtNr", "id")]
        if not any(want in n for n in names if n):
            continue
        pw = parse(it.get("plannedWhen"))
        if not pw or abs((pw - planned).total_seconds()) > 180:
            continue
        rw = parse(it.get("when"))
        delay = it.get("delay")
        remarks = [r.get("text") or r.get("summary") for r in (it.get("remarks") or [])
                   if r.get("type") in ("warning", "status") and (r.get("text") or r.get("summary"))]
        return {"planned": pw.isoformat(), "real": (rw or pw).isoformat(),
                "time": hhmm(rw or pw),
                "delay": None if delay is None else round(delay / 60),
                "cancelled": bool(it.get("cancelled")),
                "plannedPlatform": it.get("plannedPlatform"),
                "platform": it.get("platform") or it.get("plannedPlatform"),
                "remarks": remarks[:3]}
    return None


def describe(c, info):
    if info is None:
        return f"{c['label']} {c['time']}: nicht gefunden"
    s = f"{c['label']} {c['time']}"
    if info["cancelled"]:
        return s + ": FÄLLT AUS"
    if info["delay"]:
        s += f" → {info['time']} (+{info['delay']})"
    elif info["delay"] == 0:
        s += " pünktlich"
    if info["platform"]:
        s += f", Gl. {info['platform']}"
        if info["plannedPlatform"] and info["platform"] != info["plannedPlatform"]:
            s += f" (statt {info['plannedPlatform']})"
    return s


# ---------- Auswertung ----------

def run_trip(trip, state, status, now):
    d = date.fromisoformat(trip["date"])
    checks = checks_of(trip)
    st = state.setdefault(trip["id"], {"legs": {}, "transfers": {}, "summary": False})
    live = status.setdefault(trip["id"], {"legs": {}, "transfers": {}})

    # Übersicht am Vortag
    if now.date() == d - timedelta(days=1) and now.hour >= SUMMARY_HOUR and not st["summary"]:
        lines, warn = [], False
        for c in checks:
            info = lookup(d, c)
            if info:
                live["legs"][c["key"]] = info
            lines.append(describe(c, info))
            if info and (info["cancelled"] or info["remarks"]):
                warn = True
                lines += [f"  ⚠ {r}" for r in info["remarks"]]
        push(f"Morgen: {trip['title']}",
             "\n".join(lines) + ("\n\nBitte Hinweise in der DB-App prüfen." if warn else "\n\nAlles nach Plan."),
             priority=4 if warn else 3, tags=["warning" if warn else "train"])
        st["summary"] = True
        return True

    if not checks:
        return False
    first, last = at(d, checks[0]["time"]), at(d, checks[-1]["time"])
    if not (now.date() == d and first - timedelta(minutes=WINDOW_BEFORE) <= now <= last + timedelta(minutes=WINDOW_AFTER)):
        return False

    for c in checks:
        old = st["legs"].get(c["key"], {})
        if old.get("done"):
            continue
        info = lookup(d, c)
        if info is None:
            continue
        live["legs"][c["key"]] = info
        real = parse(info["real"])
        msgs, prio = [], 3
        if info["cancelled"] and not old.get("cancelled"):
            msgs.append("Fällt aus! Alternative in der DB-App suchen.")
            prio = 5
        delay, rep = info["delay"] or 0, old.get("delay", 0)
        if delay >= DELAY_MIN and abs(delay - rep) >= DELAY_STEP:
            msgs.append(f"+{delay} Min.: jetzt {info['time']} statt {c['time']}")
            prio, rep = max(prio, 4 if delay >= 20 else 3), delay
        elif delay < DELAY_MIN and rep >= DELAY_MIN:
            msgs.append(f"Wieder fast pünktlich: {info['time']}")
            rep = delay
        plat, oldplat = info["platform"], old.get("platform")
        if plat and oldplat and plat != oldplat:
            msgs.append(f"Gleiswechsel: jetzt Gleis {plat} (vorher {oldplat})")
            prio = max(prio, 4)
        elif plat and not oldplat and info["plannedPlatform"] and plat != info["plannedPlatform"]:
            msgs.append(f"Gleis {plat} statt {info['plannedPlatform']}")
            prio = max(prio, 4)
        for r in info["remarks"]:
            if r not in old.get("remarks", []):
                msgs.append(f"Hinweis: {r}")
        if msgs:
            push(c["label"], "\n".join(msgs), priority=prio,
                 tags=["rotating_light" if prio >= 5 else "train"])
        st["legs"][c["key"]] = {"delay": rep, "platform": plat or oldplat, "cancelled": info["cancelled"],
                                "remarks": sorted(set(old.get("remarks", []) + info["remarks"])),
                                "done": real < now - timedelta(minutes=5)}

    for t in trip.get("transfers", []):
        a, b = live["legs"].get(t["from"]), live["legs"].get(t["to"])
        if not a or not b:
            continue
        slack = round((parse(b["real"]) - parse(a["real"])).total_seconds() / 60)
        ok = slack >= t["min"] and not b["cancelled"]
        tk = f"{t['from']}>{t['to']}"
        was_ok = st["transfers"].get(tk, {}).get("ok", True)
        live["transfers"][tk] = {"slack": slack, "ok": ok, "min": t["min"]}
        if not ok and was_ok:
            push(f"Anschluss wackelt: {t['label']}",
                 f"Nur noch {slack} Min. zum Umsteigen (nötig ca. {t['min']}).\n\n{t.get('fallback', 'Alternative in der DB-App suchen.')}",
                 priority=5, tags=["rotating_light"])
        elif ok and not was_ok:
            push(f"Anschluss klappt wieder: {t['label']}", f"{slack} Min. zum Umsteigen.", tags=["white_check_mark"])
        st["transfers"][tk] = {"ok": ok}
    return True


def main():
    now = datetime.now(TZ)
    trips = load(TRIPS_FILE, [])
    state = load(STATE_FILE, {})
    status = load(STATUS_FILE, {})

    if "--test" in sys.argv:
        lines = []
        try:
            probe = get("/stops/8011113/departures", when=now.isoformat(), duration=20)["departures"]
            lines.append(f"API ok: {len(probe)} Abfahrten jetzt in Südkreuz, z. B. "
                         + ", ".join(sorted({(p.get('line') or {}).get('name', '?') for p in probe})[:6]))
        except Exception as e:  # noqa: BLE001
            lines.append(f"API-Test jetzt: Fehler {e}")
        for trip in trips:
            d = date.fromisoformat(trip["date"])
            for c in checks_of(trip):
                try:
                    lines.append(describe(c, lookup(d, c)))
                except Exception as e:  # noqa: BLE001
                    lines.append(f"{c['label']}: Fehler {e}")
        push("Reise-Alarm Test", "Push kommt an ✓\n\n" + ("\n".join(lines) or "Keine Reisen eingetragen."),
             tags=["white_check_mark"])
        return

    touched = False
    for trip in trips:
        d = date.fromisoformat(trip["date"])
        if d not in (now.date(), now.date() + timedelta(days=1)):
            continue
        try:
            touched |= run_trip(trip, state, status, now)
        except Exception as e:  # noqa: BLE001
            print(f"Fehler bei {trip['id']}: {e}")
            st = state.setdefault(trip["id"], {})
            if not st.get("error_sent"):
                push("Reise-Alarm: Abfrage klappt gerade nicht", f"{e}\nBitte selbst in der DB-App schauen.")
                st["error_sent"] = True
    if not touched:
        print("Gerade keine Reise im Prüffenster.")
        return
    status["_updated"] = now.isoformat(timespec="seconds")
    save(STATE_FILE, state)
    save(STATUS_FILE, status)


if __name__ == "__main__":
    main()
