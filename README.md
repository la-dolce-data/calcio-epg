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

## beIN SPORTS France channels

`bein.xml` is a guide for the ten beIN SPORTS France channels (1, 2, 3 and MAX 4 to 10), which carry every French Ligue 2 game. It is built by `bein_epg.py` from xmltvfr.fr in the same scheduled run, and the same channels are also added to `italy.xml` (by `merge_guides.py`), so a player that already loads `italy.xml` needs no extra guide source. If the beIN build fails, `italy.xml` keeps the last published beIN data, or none; the Italian channels are never affected.

- Guide ids: `beIN_SPORTS_1_FR.custom` to `beIN_SPORTS_3_FR.custom`, `beIN_SPORTS_MAX_4_FR.custom` to `beIN_SPORTS_MAX_10_FR.custom`.
- Also copied as they are, so a player doesn't need the whole 130 MB xmltvfr.fr file for one channel: B Smart (business news), guide id `BSmartTV.fr` (xmltvfr's own id). Add more in `EXTRA` in `bein_epg.py`.
- French listings title these games "Football : Ligue 2 BKT" and put the teams in the sub-title. A programme that is the live airing of a game ESPN lists is retitled `<away> at <home>` with ESPN's team names (for example `Nantes at Montpellier`), the same form as `italy.xml`, so sports apps can pair the game with the channel. Other programmes keep their own titles.

Ligue 1+ (the league's own channel, which carries most French Ligue 1 games) is in the same file: the main channel `Ligue1Plus_FR.custom` and the numbered match channels `Ligue1Plus_2_FR.custom` to `Ligue1Plus_10_FR.custom`, from xmltvfr.fr, which lists the match each numbered channel carries. The live match gets the same `<away> at <home>` title (the block can open up to 75 minutes before kickoff). Hours with no match on a numbered channel show a plain "No match on this channel" block.

The same file has one more channel, `Divider.custom` ("Category divider"): a neutral block per day for the category divider rows that some channel lists contain (for example `##### IT - ITALY #####`). Pointing a divider row's guide id at it keeps it from borrowing a real channel's guide and showing up as a game channel.

Guide URLs:

- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/bein.xml
- https://raw.githubusercontent.com/la-dolce-data/calcio-epg/main/bein.xml.gz
