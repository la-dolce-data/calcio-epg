# calcio-epg

XMLTV guide for Italian Serie A and Serie B team channels, built from ESPN's public schedules.

- One guide channel per team, id `Calcio_<Team>.custom` (for example `Calcio_Juventus.custom`).
- Each game is a 2-hour block at kickoff. Between games, filler shows the next game with date and time in US Central.
- Times in the file are UTC; players convert to local time.
- Rebuilt every 3 hours by GitHub Actions. The files change only when the schedule, results or the date window change.

Guide URLs:

- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/italy.xml
- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/italy.xml.gz

Unofficial. Schedule data comes from ESPN and can change without notice.
