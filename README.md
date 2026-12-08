# Reise-Alarm

Prüft am Tag vor der Reise und am Reisetag Verspätungen, Ausfälle und Gleisänderungen
(DB und FlixTrain), schickt Pushes per [ntfy](https://ntfy.sh) und zeigt die Echtzeit auf
der Reise-Seite: **https://joshuaperlbach-dot.github.io/reise-alarm/**

## Was wann passiert

- **Vortag ab 18 Uhr:** eine Übersicht, ob alles nach Plan ist oder es Hinweise/Ausfälle gibt.
- **Reisetag:** ab 2,5 Std. vor der ersten Fahrt alle 10 Min. Push bei
  - Verspätung ab 5 Min. (und wenn sie sich um weitere 5 Min. ändert),
  - jedem Gleiswechsel,
  - Ausfall (Priorität hoch),
  - einem Anschluss, der nicht mehr klappt (Priorität hoch).
- Die Seite `docs/` liest `status.json` und zeigt neue Zeiten und Gleise direkt in den Fahrt-Karten.

## Einrichtung (einmalig)

1. **Secret anlegen:** Settings → Secrets and variables → Actions → *New repository secret*
   `NTFY_TOPIC` = dein ntfy-Thema. Weil das Repo öffentlich ist, gehört das Thema nur ins Secret, nicht in den Code.
2. **Seite einschalten:** Settings → Pages → *Deploy from a branch* → `main` / `docs`.
3. **Testen:** Actions → Reise-Alarm → *Run workflow*. Es kommt ein Test-Push, der zeigt, was die API gerade zu den Fahrten findet.

## Neue Reise eintragen

In `docs/trips.json` eine Reise ergänzen. Schritte mit `"watch"` werden überwacht:
`dep`/`arr` ist die EVA-Nummer des Bahnhofs (z. B. `8011113` = Berlin Südkreuz, steht u. a. bei OpenStreetMap als `uic_ref`) und `line` die Linie (`FLX10`, `RB37`, `ICE 597` …).
`transfers` verbindet eine Ankunft (`"3-arr"` = Schritt 3, Ankunft) mit einer Abfahrt und warnt,
wenn weniger als `min` Minuten bleiben. Oder einfach Claude die Screenshots schicken.

Datenquelle: [db-vendo-client](https://github.com/public-transport/db-vendo-client), dieselben Daten wie im DB Navigator (inoffiziell, kostenlos). Wenn sie ausfällt, kommt einmal ein Hinweis-Push.
