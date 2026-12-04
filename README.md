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

## FAST channels

`fast.xml` covers free streaming channels whose usual guide data is missing or wrong. It is built by `fast_epg.py` from Gracenote's public TV listings (about 14 days ahead, with descriptions), in the same scheduled run.

- `RiffTrax_PrimeVideo.custom`: RiffTrax as carried on Amazon Prime Video (Gracenote station 185837, which matches Prime Video's own Live TV schedule).

Guide URLs:

- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/fast.xml
- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/fast.xml.gz

## beIN SPORTS channels

`bein.xml` is a guide for beIN SPORTS channels whose usual guide data is late or hard to match. It is built by `bein_epg.py` in the same scheduled run, and the same channels are also added to `italy.xml` (by `merge_guides.py`), so a player that already loads `italy.xml` needs no extra guide source. If the beIN build fails, `italy.xml` keeps the last published beIN data, or none; the Italian channels are never affected.

- Middle East and North Africa feed (`beIN_SPORTS_1_MENA.custom` to `beIN_SPORTS_9_MENA.custom`, MAX 1-6, XTRA 1-2, 1/2 ENGLISH, 1/2 FRENCH, 4K, NEWS, free-to-air), from epgshare01's beIN file. That file writes Doha local time but labels it +0100, so every programme sits two hours late; the script measures the error against ESPN kickoffs on every run and removes it.
- France feed (`beIN_SPORTS_1_FR.custom` to `beIN_SPORTS_3_FR.custom`, `beIN_SPORTS_MAX_4_FR.custom` to `beIN_SPORTS_MAX_10_FR.custom`), from xmltvfr.fr.
- A programme that is the live airing of a game ESPN lists is titled `<away> at <home>` with ESPN's team names (for example `Nantes at Montpellier`), the same form as `italy.xml`, so sports apps can pair the game with the channel. Other programmes keep their own titles.

Guide URLs:

- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/bein.xml
- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/bein.xml.gz
