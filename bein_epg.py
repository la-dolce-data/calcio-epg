#!/usr/bin/env python3
"""XMLTV guide for beIN SPORTS France channels, with match titles that TVLok's
Sports tab can pair with the game.

Why it exists (Dec 4, 2026): Montpellier vs Nantes (French Ligue 2) was live on
beIN SPORTS 1 in France, and the other five Friday games on beIN SPORTS MAX 4 to 8,
yet TVLok's Sports tab listed none of those channels. French guides title these
"Football : Ligue 2 BKT" and put the teams only in the sub-title.

What this builds
  * beIN SPORTS 1-3 and MAX 4-10 (France) from xmltvfr.fr, whose times are right.
  * A few other French channels copied as they are (EXTRA below), so a playlist that
    needs one of them doesn't have to load the whole 130 MB xmltvfr.fr file.
  * Match titles: a programme that is the live airing of a game ESPN lists
    (both teams named in it, starting 40 minutes before to 20 minutes after
    kickoff, at least 75 minutes long) is titled "<away> at <home>" with ESPN's
    team names, the same form as italy.xml. Every other programme keeps its own
    title, except that "Football : X" + "A / B" becomes "A vs B" so the teams are
    always in the title.

Guide ids look like beIN_SPORTS_1_FR.custom and beIN_SPORTS_MAX_5_FR.custom.

Ligue 1+ (added Dec 10, 2026): the LFP's own channel (Ligue1Plus_FR.custom) and its numbered match
channels 2 to 10 (Ligue1Plus_2_FR.custom ... Ligue1Plus_10_FR.custom), from xmltvfr.fr, which lists the
match each numbered channel carries (the same channel numbers the league publishes for each matchday).
xmltvfr titles them "Football : Ligue 1 McDonald's | Home / Away"; here the live match gets the same
"<away> at <home>" title as the beIN channels, so TVLok's Sports tab can pair the channel with the game.
On these channels the programme starts up to 75 minutes before kickoff (the Friday match block opens at
19:45 Paris time for a 20:45 kickoff). Between matches the numbered channels carry no programme; those hours
get a plain "No match on this channel" block, worded so it never names a competition.
Times in the file are UTC.

Standard library only (Python 3.9+). Writes nothing if a source fails or comes
back too thin, so a hosted copy is never replaced by a partial file.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import html
import re
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from xml.etree.ElementTree import iterparse
from xml.sax.saxutils import escape, quoteattr
from zoneinfo import ZoneInfo

UTC = timezone.utc
CT = ZoneInfo("America/Chicago")
UA = "calcio-epg-bein/1.0 (+https://github.com/la-dolce-data/calcio-epg)"

FR_URL = "https://xmltvfr.fr/xmltv/xmltv.xml.gz"
ESPN_DAY = "https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={d}&limit=500"

# No channel icons on purpose: TVLok copies a guide's icon onto the matched channel,
# and these channels already carry the provider's own beIN logos.
ICON = None

# Placeholder for category divider rows ("##### IT - ITALY #####", "#### GENERALE HEVC ####"). Providers often
# give those rows a real channel's guide id, so they show up as game channels in TVLok's Sports tab. Pointing a
# divider's guide id here gives it one neutral block per day that can never match a game.
DIVIDER_ID = "Divider.custom"
DIVIDER_NAMES = ["Category divider (not a channel)"]
DIVIDER_TITLE = "Category divider"
DIVIDER_DESC = "This row only separates channel groups in the list. It is not a channel and has no programmes."

# Channels with no listing anywhere, given a plain repeating block so the guide row isn't empty.
# (guide id, names, block hours, title, description, category). Kiss Kiss TV (Italian music videos)
# added Dec 5, 2026: no Italian Kiss Kiss listing exists in any guide source.
FILLERS = [
    ("KissKissTV.custom", ["IT| KISS KISS TV HD", "Kiss Kiss TV (Italy)"], 1, "Music Videos",
     "Italian and international music videos.", "Music"),
    # Italian music TV and radio-visual channels with no listing in any guide source (Dec 20, 2026; Matthew: same blocks as Kiss Kiss TV)
    ("RadioZeta.custom", ["IT| RADIO ZETA FHD", "Radio Zeta (Italy)"], 1, "Music Videos",
     "Italian and international music videos.", "Music"),
    ("DeejayTV.custom", ["IT| DEEJAY TV HD", "Deejay TV (Italy)"], 1, "Music Videos",
     "Italian and international music videos.", "Music"),
    ("RadioItaliaTV.custom", ["IT| RADIO ITALIA TV HD", "Radio Italia TV (Italy)"], 1, "Music Videos",
     "Italian and international music videos.", "Music"),
    ("RTL1025TV.custom", ["IT| RTL 102.5 TV HD", "RTL 102.5 (Italy)"], 1, "Music Videos",
     "Italian and international music videos.", "Music"),
    # Italian fashion channel with no listing in any guide source (Dec 21, 2026)
    ("ClassTVModa.custom", ["IT| CLASS TV MODA HD", "Class TV Moda (Italy)"], 1, "Fashion",
     "Fashion and style programming. No schedule is published for this channel.", "Other"),
    # DAZN's goals-show and showcase channels (Dec 13, 2026): no guide source lists them, so the row read
    # "No information" all day. Plain 6-hour blocks; the titles name no league and no team, so they can never
    # match a game.
    ("DAZNDirettaGolSerieA.custom", ["IT: DAZN DIRETTA GOL SERIE A 4K", "DAZN Diretta Gol Serie A (Italy)"], 6,
     "Diretta Gol", "DAZN's live goals show. On air only while several games are played at the same time; "
     "off air the rest of the time. No schedule is published for this channel.", "Other"),
    ("DAZNDirettaGolSerieB.custom", ["IT: DAZN DIRETTA GOL SERIE B 4K", "DAZN Diretta Gol Serie B (Italy)"], 6,
     "Diretta Gol", "DAZN's live goals show. On air only while several games are played at the same time; "
     "off air the rest of the time. No schedule is published for this channel.", "Other"),
    ("DAZNDirettaGolEuropaLeague.custom", ["IT: DAZN DIRETTA GOL EUROPA LEAGUE 4K",
                                           "DAZN Diretta Gol Europa League (Italy)"], 6,
     "Diretta Gol", "DAZN's live goals show. On air only while several games are played at the same time; "
     "off air the rest of the time. No schedule is published for this channel.", "Other"),
    ("VetrinaDAZN.custom", ["IT: VETRINA DAZN", "Vetrina DAZN (Italy)"], 6,
     "Vetrina DAZN", "DAZN's showcase channel. No schedule is published for this channel.", "Other"),
    # Italian channels with no listing in any public guide source (Dec 17, 2026): plain 6-hour blocks so the guide row
    # is not empty. Titles name the channel only, so they can never match a game.
    ("Rete7.custom", ["IT: RETE 7", "Rete 7 (Italy)"], 6, "Rete 7", "Italian regional channel. No schedule is published for this channel.", "General"),
    ("Byoblu.custom", ["IT - BYOBLU", "Byoblu (Italy)"], 6, "Byoblu", "Italian news and talk channel. No schedule is published for this channel.", "News"),
    ("Videolina.custom", ["IT| VIDEOLINA HD", "Videolina (Italy)"], 6, "Videolina", "Sardinian regional channel. No schedule is published for this channel.", "General"),
]

# Channels with a fixed weekly schedule (US Central clock) and a plain title between the live shows.
# (guide id, names, category, [(weekdays Mon=0, "HH:MM" start, "HH:MM" end, title, description)], (gap title, gap description)).
# The Alex Jones Network added Dec 6, 2026: no guide source lists it; the provider sends only a placeholder.
# Live hours from the show's own published schedule (weekdays 11 AM to 3 PM, Sundays 4 to 6 PM Central),
# which match the show's recorded episode lengths through Nov 2026 (about 4 hours on weekdays, 2 on Sundays).
WEEKLY = [
    ("AlexJonesNetwork.custom", ["The Alex Jones Network", "Alex Jones Network"], "News",
     [((0, 1, 2, 3, 4), "11:00", "15:00", "The Alex Jones Show", "Live, weekdays 11 AM to 3 PM Central."),
      ((6,), "16:00", "18:00", "The Alex Jones Show", "Live Sunday edition, 4 to 6 PM Central.")],
     ("The Alex Jones Network", "Rebroadcasts and news reports between the live shows.")),
    # Salem News Channel added Dec 7, 2026. The listings feeds (Pluto, Gracenote: what the playlists' guides and
    # TV listings sites carry) still show the pre-2026 radio grid (Dennis Prager 12 to 3 PM ET), which Salem
    # replaced on Jan 5, 2026. Weekday grid from Salem's own program guide (salemnewschannel.com/watch-live),
    # re-read Dec 11, 2026 from the page HTML, where each slot holds its own time and title. The page's ET times
    # are right: they match the hosts' own pages (Gallagher 9 AM, Hewitt 3 PM, Elder 6 PM ET). The Dec 7 grid had
    # paired each show with the next slot's time. Weekend grid not verified.
    ("SalemNewsChannel.custom", ["Salem News Channel", "US: Salem News Channel"], "News",
     [((1, 2, 3, 4, 5), "00:00", "03:00", "The Larry Elder Show", "Weekdays 5 to 8 PM Central; repeat."),
      ((1, 2, 3, 4, 5), "03:00", "04:00", "The Alex Marlow Show", "Weekdays 8 PM Central; repeat."),
      ((1, 2, 3, 4, 5), "04:00", "05:00", "The Scott Jennings Show", "Weekdays noon to 2 PM Central; repeat."),
      ((0, 1, 2, 3, 4), "05:00", "08:00", "O'Connor & Company", "Larry O'Connor, weekdays 5 to 8 AM Central."),
      ((0, 1, 2, 3, 4), "08:00", "11:00", "The Mike Gallagher Show", "Weekdays 8 to 11 AM Central."),
      ((0, 1, 2, 3, 4), "11:00", "12:00", "Sekulow", "Jay Sekulow, weekdays 11 AM Central."),
      ((0, 1, 2, 3, 4), "12:00", "14:00", "The Scott Jennings Show", "Weekdays noon to 2 PM Central."),
      ((0, 1, 2, 3, 4), "14:00", "17:00", "The Hugh Hewitt Show", "Weekdays 2 to 5 PM Central."),
      ((0, 1, 2, 3, 4), "17:00", "20:00", "The Larry Elder Show", "Weekdays 5 to 8 PM Central."),
      ((0, 1, 2, 3, 4), "20:00", "21:00", "The Alex Marlow Show", "Weekdays 8 PM Central."),
      ((0, 1, 2, 3, 4), "21:00", "21:30", "The Right View With Lara Trump", "Weekdays 9 PM Central."),
      ((0, 1, 2, 3, 4), "21:30", "22:00", "O'Connor Tonight", "Weekdays 9:30 PM Central."),
      ((0, 1, 2, 3, 4), "22:00", "24:00", "The Scott Jennings Show", "Weekdays noon to 2 PM Central; repeat.")],
     ("Salem News Channel", "Weekend and overnight programming.")),
]

# Channels copied as they are from a public guide whose own channel id collides (case-insensitively) with a
# thinner listing in a playlist's top guide source, so the playlist would take the thin one.
# (source url, [(source channel id, guide id, names, category, language)]). Nove added Dec 7, 2026: one
# premium guide lists nove.it with a 2 h 20 min hole at midday, and TVLok matched Nove.it to it. A custom id
# (Nove.custom) is in no premium guide, so the playlist takes it from this file whole.
COPIES = [
    ("https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
     [("Nove.it", "Nove.custom", ["Nove (Italy)", "IT| NOVE HD"], "Entertainment", "it"),
      # Rai Premium and Rai Storia added Dec 7, 2026: same problem (holes at midday and evening).
      ("RaiPremium.it", "RaiPremium.custom", ["Rai Premium (Italy)", "IT| RAI PREMIUM HD"], "Entertainment", "it"),
      ("RaiStoria.it", "RaiStoria.custom", ["Rai Storia (Italy)", "IT| RAI STORIA HD"], "Entertainment", "it"),
      # Sky TG24 and Class CNBC added Dec 7, 2026, under their own ids: no premium guide lists them, so this copy
      # sits above TVLok's own guides, and it tags them "News" (the source tags them in Italian, "Informazione",
      # which TVLok does not color).
      ("Sky.TG24.it", "Sky.TG24.it", ["Sky TG24 (Italy)", "IT| SKY TG 24 HD"], "News", "it"),
      ("Class.CNBC.it", "Class.CNBC.it", ["Class CNBC (Italy)", "Class CNBC"], "News", "it"),
      # Rai 2, Rai 5 and Rai Movie added Dec 8, 2026: same problem as Nove (holes at midday and evening).
      ("Rai2.it", "Rai2.custom", ["Rai 2 (Italy)", "IT| RAI 2 HD"], "Entertainment", "it"),
      ("Rai5.it", "Rai5.custom", ["Rai 5 (Italy)", "IT| RAI 5 HD"], "Entertainment", "it"),
      ("RaiMovie.it", "RaiMovie.custom", ["Rai Movie (Italy)", "IT| RAI MOVIE HD"], "Movie", "it"),
      # Sky Cinema Comedy added Dec 9, 2026: same problem (overnight hole in the premium listing).
      ("Sky.Cinema.Comedy.it", "SkyCinemaComedy.custom", ["Sky Cinema Comedy (Italy)", "IT| SKY CINEMA COMEDY HD"],
       "Movie", "it"),
      # Sky Cinema Collection added Dec 12, 2026: same problem (afternoon and overnight holes in the premium listing).
      ("Sky.Cinema.Collection.it", "SkyCinemaCollection.custom",
       ["Sky Cinema Collection (Italy)", "IT| SKY CINEMA COLLECTION HD"], "Movie", "it"),
      # Sky Sport Uno, Max and Arena added Dec 13, 2026: the premium listing for these three stops in the
      # afternoon US Central (no listings for the rest of the day); this source runs about 3 days ahead, gap-free.
      ("Sky.Sport.Uno.it", "SkySportUno.custom", ["Sky Sport Uno (Italy)", "IT: SKY SPORT UNO FHD"], "Sports", "it"),
      ("Sky.Sport.Max.it", "SkySportMax.custom", ["Sky Sport Max (Italy)", "IT: SKY SPORT MAX FHD"], "Sports", "it"),
      ("Sky.Sport.Arena.it", "SkySportArena.custom", ["Sky Sport Arena (Italy)", "IT: SKY SPORT ARENA FHD"], "Sports",
       "it"),
      # 20 Mediaset added Dec 14, 2026: the premium listing has an evening hole (8:15 to 9:19 PM US Central);
      # this source lists the same programmes gap-free about 3 days ahead.
      ("20.it", "Mediaset20.custom", ["20 Mediaset (Italy)", "IT| 20 MEDIASET HD"], "Entertainment", "it"),
      # Rai 1, Rai 4, Tgcom24 and TV8 added Dec 15, 2026: the premium listing has overnight and morning holes (35 min
      # to 2 h 40 min, US Central). Rai 1 uses this source's Sky listing: its Rai1.it leaves out the 1:30 and 8 PM news.
      ("Rai.1.HD..101.it", "Rai1.custom", ["Rai 1 (Italy)", "IT| RAI 1 HD"], "Entertainment", "it"),
      ("Rai4.it", "Rai4.custom", ["Rai 4 (Italy)", "IT| RAI 4 HD"], "Entertainment", "it"),
      ("TGCom.it", "Tgcom24.custom", ["Tgcom24 (Italy)", "IT| TGCOM24 HD"], "News", "it"),
      ("TV8.HD.it", "TV8Italy.custom", ["TV8 (Italy)", "IT| TV8 HD"], "Entertainment", "it"),
      # Iris added Dec 17, 2026: one premium listing runs about 20 minutes late (a film it ended at 7:26 PM US Central
      # rolled its credits at 7:07 PM); this source had the right time.
      ("Iris.it", "Iris.custom", ["Iris (Italy)", "IT: IRIS FHD"], "Movie", "it"),
      # Rai News 24 and Sky Sport Golf added Dec 15, 2026: the premium listings have early-morning holes (Rai News 24)
      # and 30-minute holes every day (Sky Sport Golf); this source lists both gap-free about 2 days ahead.
      ("Rai.News.24..508.it", "RaiNews24.custom", ["Rai News 24 (Italy)", "IT| RAI NEWS 24 HD"], "News", "it"),
      ("Sky.Sport.Golf.it", "SkySportGolf.custom", ["Sky Sport Golf (Italy)", "IT: SKY SPORT GOLF FHD"], "Sports",
       "it"),
      # Mediaset Italia EU and US added Dec 18, 2026. EU: the premium listings end the Eros Ramazzotti concert at
      # 4:23 PM US Central, but it was still on at 4:42 PM; this source lists it to 4:54 PM. US: this source has
      # the same times as the premium one, but the feed runs about 4.5 minutes behind them (Studio Aperto Mag
      # listed 5:06 PM, on air at 5:10:30; Dentro La Notizia listed 5:38, on air 5:43:08), so the 6th field shifts
      # it later by that many seconds (5 minutes).
      ("Mediaset.Italia.-.Europa.e.Africa.it", "MediasetItaliaEU.custom",
       ["Mediaset Italia EU (Italy)", "Mediaset Italia (Europe)"], "Entertainment", "it"),
      ("Mediaset.Italia.-.America.it", "MediasetItaliaUS.custom",
       ["Mediaset Italia US (Italy)", "Mediaset Italia (America)"], "Entertainment", "it", 300)]),
]

# Channels built from more than one public guide, in order of trust. The first source that lists a time wins; a
# later source only adds programmes for times the earlier ones leave empty, so one source going stale or short
# never empties the channel. Holes left between real programmes get a plain labelled block.
# (guide id, names, category, language, [(source url, source channel id)], (hole title, hole description)).
# Movieitaly Channel (a free Plex channel: Italian films, English titles), added Dec 11, 2026 from Matt Huisman's
# Plex guide alone. That file carries one day at a time and ends in the early afternoon US Central, so the TV
# went back to "No information" every afternoon (seen Dec 12). Since Dec 12, 2026 the first source is
# epgshare01's Plex file: the same Plex schedule, minute for minute, about 3 days ahead, with descriptions.
MERGED = [
    ("MovieItaly.custom", ["Movieitaly Channel", "Movieitaly Channel (Plex)"], "Movie", "it",
     [("https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz", "plex.tv.Movieitaly.Channel.plex"),
      ("https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/Plex/all.xml.gz",
       "5e20b730f2f8d5003d739db7-65d90ec99c7a6da8c3ce57eb")],
     ("Movieitaly Channel", "Italian film. The title for this time has not been published.")),
]

# Channels whose daily schedule is read from a public TV listings page (Italian TV day, Rome time).
# La7 Cinema added Dec 6, 2026 (replaced La7d on Oct 1, 2025): film and series titles with start times from
# MYmovies' La7 Cinema pages (yesterday, today, tomorrow, the day after); each programme runs to the next start.
# Only titles and times are used. If the pages can't be read, the channel gets plain "Film" blocks instead.
WEB = [
    ("La7Cinema.custom", ["La7 Cinema", "LA7 CINEMA HD"], "Movie",
     "https://www.mymovies.it/tv/la7cinema/{day}", ["ieri/", "", "domani/", "dopodomani/"]),
]

# Backup guide for a WEB channel: fills only the times the listings pages leave empty. Added Dec 14, 2026: MYmovies'
# La7 Cinema "domani" page came back with no schedule (Dec 13 and 14), leaving a 25-hour hole; epgshare01 IT1 lists
# La7 Cinema gap-free about 3 days ahead with the same films.
WEB_BACKUP = {
    "La7Cinema.custom": ("https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz", "LA7.CINEMA.it"),
}

# Schwab Network added Dec 12, 2026: no guide source lists it (epgshare01's Schwab.Network.distro has no programmes;
# TVLok's TDAmeritrade.us listing did not match what was on air). Today's lineup comes from the network's own schedule
# (schwabnetwork.com/api/schedule, which answers for the current Central day only, with show names from /api/show).
# Other days use the grids below: weekdays from the show pages' published times (live shows, 7 AM to 5 PM and The Wrap
# at 6 PM Central), weekends from the network's own Saturday schedule read Dec 12, 2026 (all replays). Hours the grid
# does not name get a plain "Schwab Network" block.
SCHWAB_ID = "SchwabNetwork.custom"
SCHWAB_NAMES = ["Schwab Network", "US: Schwab Network"]
SCHWAB_API = "https://schwabnetwork.com/api/"
SCHWAB_GAP = ("Schwab Network", "Replays of the network's market shows.")
SCHWAB_WEEKDAY = [
    ("07:00", "08:00", "Morning Movers", "live"), ("08:00", "09:00", "Opening Bell With Nicole Petallides", "live"),
    ("09:00", "10:00", "Morning Trade Live", "live"), ("10:00", "11:00", "Trading 360", "live"),
    ("11:00", "12:00", "Fast Market", "live"), ("12:00", "13:00", "Next Gen Investing", "live"),
    ("13:00", "14:00", "The Watch List", "live"), ("14:00", "15:30", "Market On Close", "live"),
    ("15:30", "16:00", "Market Overtime", "live"), ("16:00", "17:00", "Market Matters with Marley Kayden", "live"),
    ("18:00", "19:00", "The Wrap", "live"),
]
SCHWAB_WEEKEND = [
    ("00:00", "00:30", "Liz Ann Live", "replay"), ("00:30", "02:00", "Market On Close", "replay"),
    ("02:00", "03:00", "Market Matters with Marley Kayden", "replay"), ("03:00", "04:00", "Trading 360", "replay"),
    ("04:00", "05:00", "Fast Market", "replay"), ("05:00", "06:00", "Next Gen Investing", "replay"),
    ("06:00", "06:30", "Liz Ann Live", "replay"), ("06:30", "08:00", "The Wrap", "replay"),
    ("08:00", "09:00", "Market Matters with Marley Kayden", "replay"), ("09:00", "10:00", "Market Overtime", "replay"),
    ("10:00", "11:00", "Market Matters with Marley Kayden", "replay"), ("11:00", "12:00", "Market Overtime", "replay"),
    ("12:00", "13:00", "Trading 360", "replay"), ("13:00", "14:00", "Fast Market", "replay"),
    ("14:00", "15:00", "Next Gen Investing", "replay"), ("15:00", "16:30", "Market On Close", "replay"),
    ("16:30", "17:00", "Liz Ann Live", "replay"), ("17:00", "18:00", "Fast Market", "replay"),
    ("18:00", "19:30", "The Wrap", "replay"), ("19:30", "20:00", "Market Overtime", "replay"),
    ("20:00", "21:30", "Market On Close", "replay"), ("21:30", "22:00", "Market Overtime", "replay"),
    ("22:00", "23:00", "Trading 360", "replay"), ("23:00", "24:00", "Next Gen Investing", "replay"),
]
ROME = ZoneInfo("Europe/Rome")
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# France channels: xmltvfr id -> (guide id, names).
FRANCE = [
    ("beINSPORTS1.fr", "beIN_SPORTS_1_FR.custom", ["beIN SPORTS 1 (France)"]),
    ("beINSPORTS2.fr", "beIN_SPORTS_2_FR.custom", ["beIN SPORTS 2 (France)"]),
    ("beINSPORTS3.fr", "beIN_SPORTS_3_FR.custom", ["beIN SPORTS 3 (France)"]),
] + [(f"beINSPORTSMAX{n}.fr", f"beIN_SPORTS_MAX_{n}_FR.custom", [f"beIN SPORTS MAX {n} (France)"])
     for n in range(4, 11)]

# Ligue 1+ channels: xmltvfr id -> (guide id, names). Added Dec 10, 2026.
LIGUE1PLUS = [("Ligue1Plus.fr", "Ligue1Plus_FR.custom", ["Ligue 1+ (France)"])] + \
    [(f"Ligue1Plus{n}.fr", f"Ligue1Plus_{n}_FR.custom", [f"Ligue 1+ {n} (France)"]) for n in range(2, 11)]
L1P_IDLE_TITLE = "No match on this channel"
L1P_IDLE_DESC = "Event channel. A match is listed here when one is scheduled on it."

# Other French channels copied as they are (no match titles): xmltvfr id -> (guide id, names, category).
# The guide id is xmltvfr's own id, so guide ids already set in TVLok keep working. Added Dec 4, 2026.
EXTRA = [
    ("BSmartTV.fr", "BSmartTV.fr", ["B Smart (France)", "B SMART"], "News"),
    # franceinfo added Dec 14, 2026: a playlist's premium listing had a 6-hour afternoon hole (US Central) that
    # this source fills, same programmes minute for minute elsewhere. A custom id, so the playlist takes it whole.
    ("FranceInfo.fr", "FranceInfo.custom", ["franceinfo (France)", "FR: France Info FHD"], "News"),
    # Arte added Dec 15, 2026: the premium listing (and epgshare01 FR1, the same data) has evening holes a few times a
    # week; this source names the programme in them and otherwise lists the same schedule minute for minute.
    ("Arte.fr", "Arte.custom", ["Arte (France)", "FR: Arte FHD"], "Entertainment"),
]
# Plain blocks for times an EXTRA channel's source leaves empty (a 24-hour news channel is never off air).
EXTRA_HOLES = {"FranceInfo.custom": ("franceinfo", "Rolling news from franceinfo."),
               "Arte.custom": ("Arte", "Le titre de ce programme n'a pas encore été publié.")}
CATEGORY = {gid: cat for _, gid, _, cat in EXTRA}
CATEGORY.update({f[0]: f[5] for f in FILLERS})
CATEGORY.update({w[0]: w[2] for w in WEEKLY})
CATEGORY.update({w[0]: w[2] for w in WEB})
CATEGORY.update({"SkyCinemaStories.custom": "Movies", "TVAVicenza.custom": "General"})
CATEGORY.update({c[1]: c[3] for _, cl in COPIES for c in cl})
CATEGORY.update({m[0]: m[2] for m in MERGED})
CATEGORY[SCHWAB_ID] = "News"

# ESPN league ids -> names (the all-soccer scoreboard gives only an id and a season slug).
LEAGUES = {
    "700": "English Premier League", "3914": "English League Championship", "3915": "English League One",
    "3918": "English FA Cup", "3920": "English Carabao Cup", "740": "Spanish LALIGA", "3921": "Spanish LALIGA 2",
    "3951": "Spanish Copa del Rey", "720": "German Bundesliga", "3927": "German 2. Bundesliga", "3954": "German Cup",
    "730": "Italian Serie A", "3931": "Italian Serie B", "3956": "Coppa Italia", "710": "French Ligue 1",
    "3926": "French Ligue 2", "3952": "Coupe de France", "715": "Portuguese Primeira Liga", "725": "Dutch Eredivisie",
    "3933": "Dutch Keuken Kampioen Divisie", "3946": "Turkish Super Lig", "3901": "Belgian Pro League",
    "735": "Scottish Premiership", "3940": "Scottish Championship", "21231": "Saudi Pro League",
    "3937": "South African Premiership", "3902": "AFC Champions League Elite", "2466": "AFC Champions League Two",
    "2391": "CAF Champions League", "18000": "CAF Confederation Cup", "775": "UEFA Champions League",
    "776": "UEFA Europa League", "20296": "UEFA Conference League", "606": "FIFA World Cup", "5501": "FIFA Club World Cup",
    "770": "MLS", "760": "Liga MX", "3906": "A-League Men", "3939": "Russian Premier League", "3960": "Norwegian Eliteserien",
}

# Words that do not identify a club on their own.
STOP = set("""fc cf sc ac as afc ssc us ss club de del la le les the foot football calcio sk fk bk if cd ud sd rc rcd
sv vfb vfl tsg fsv sad spa jk sa ae aš as nk hnk gnk ofk pfk fcsb kv krc kaa rsc og ogc osc ss lr sco ea esc
city united real sporting athletic atletico olympique olympic stade stadium saint st sankt inter union dynamo
dinamo vs v and of 1 2 3 38 93 04 05 07 09 1899 1900 1904 1907 1909 1910 1913 1846""".split())
NOT_LIVE = re.compile(r"\b(avant|apres|après|pre[- ]?match|post[- ]?match|build[- ]?up|studio|magazine|resume|résumé|"
                      r"highlights|replay|rediffusion|multiplex|multiligue|goals?|buts|extended|review|preview|stories)\b", re.I)
SPLIT = re.compile(r"\s+(?:vs\.?|v\.?|x|×|-|–|/)\s+", re.I)


def get(url, timeout=120, ua=None):
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua or UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return raw
        except Exception as e:  # network hiccup: back off and retry
            last = e
            time.sleep(3 + attempt * 5)
    raise RuntimeError(f"fetch failed: {url}: {last}")


def xml_time(s):
    """XMLTV 'YYYYmmddHHMMSS +hhmm' -> aware UTC datetime."""
    s = s.strip()
    dt = datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    off = s[14:].strip() or "+0000"
    sign = -1 if off[0] == "-" else 1
    delta = timedelta(hours=int(off[1:3]), minutes=int(off[3:5]))
    return (dt - sign * delta).replace(tzinfo=UTC)


def xt(dt):
    return dt.astimezone(UTC).strftime("%Y%m%d%H%M%S +0000")


def parse_xmltv(raw, wanted):
    """Programmes for wanted channel ids: {id: [(start, stop, title, sub, desc)]} plus channel icons."""
    out, icons = {k: [] for k in wanted}, {}
    for _, el in iterparse(io.BytesIO(raw)):
        if el.tag == "channel":
            if el.get("id") in wanted:
                ic = el.find("icon")
                if ic is not None and ic.get("src"):
                    icons[el.get("id")] = ic.get("src")
            el.clear()
        elif el.tag == "programme":
            ch = el.get("channel")
            if ch in wanted:
                g = lambda t: (el.findtext(t) or "").strip()
                try:
                    out[ch].append((xml_time(el.get("start")), xml_time(el.get("stop")), g("title"), g("sub-title"), g("desc")))
                except (TypeError, ValueError):
                    pass
            el.clear()
    return out, icons


def norm_tokens(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return [t for t in s.split() if t not in STOP and len(t) > 1]


def espn_fixtures(day_from, day_to):
    """All soccer games ESPN lists between two dates (inclusive), keyed by event id."""
    fx = {}
    d = day_from
    while d <= day_to:
        data = json.loads(get(ESPN_DAY.format(d=d.strftime("%Y%m%d")), timeout=40))
        leagues = {str(l.get("id")): l.get("name") or l.get("abbreviation") or "" for l in data.get("leagues", [])}
        for ev in data.get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            teams = {c.get("homeAway"): c.get("team", {}) for c in comp.get("competitors", [])}
            if "home" not in teams or "away" not in teams:
                continue
            m = re.search(r"~l:(\d+)~", ev.get("uid", "") + "~")
            st = ev.get("status", {}).get("type", {})
            if st.get("name") in ("STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_ABANDONED"):
                continue
            lid = m.group(1) if m else ""
            slug_ = (ev.get("season", {}) or {}).get("slug", "") or ""
            pretty = re.sub(r"^\d{4}(-\d{2})?-", "", slug_).replace("-", " ").title() if re.match(r"^\d{4}(-\d{2})?-", slug_) else ""
            fx[ev["id"]] = {
                "kickoff": datetime.strptime(ev["date"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC),
                "league": LEAGUES.get(lid) or leagues.get(lid) or pretty,
                "home": teams["home"], "away": teams["away"], "venue": (comp.get("venue") or {}).get("fullName", ""),
            }
        d += timedelta(days=1)
    return fx


def team_keys(team):
    keys = set()
    for f in ("displayName", "shortDisplayName", "name", "location"):
        keys.update(norm_tokens(team.get(f) or ""))
    return keys


def side_score(text, team):
    """How well one side of a programme title names an ESPN team (0..1)."""
    toks = set(norm_tokens(text))
    if not toks:
        return 0.0
    keys = team_keys(team)
    if not keys:
        return 0.0
    hit = toks & keys
    if not hit:
        # truncated words like "Paris Saint" vs "Paris Saint-Germain", or prefixes
        hit = {t for t in toks for k in keys if len(t) >= 4 and (k.startswith(t) or t.startswith(k))}
    if not hit:
        return 0.0
    return max(len(hit) / len(toks), len(hit) / len(keys))


def split_sides(title, sub):
    for text in (sub, title):
        if not text:
            continue
        parts = SPLIT.split(text, maxsplit=1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            return parts[0].strip(), parts[1].strip()
    return None


def match_fixture(start, stop, title, sub, fixtures, lead_max=40):
    """ESPN fixture this programme is the live airing of, or None."""
    if (stop - start) < timedelta(minutes=75) or NOT_LIVE.search(title):
        return None
    sides = split_sides(title, sub)
    if not sides:
        return None
    best, best_score = None, 0.0
    for fx in fixtures:
        lead = (fx["kickoff"] - start).total_seconds() / 60
        if not (-20 <= lead <= lead_max):
            continue
        a = side_score(sides[0], fx["home"]) * side_score(sides[1], fx["away"])
        b = side_score(sides[0], fx["away"]) * side_score(sides[1], fx["home"])
        sc = max(a, b)
        if sc > best_score:
            best, best_score = fx, sc
    return best if best_score >= 0.25 else None


def fixtures_near(fixtures, start):
    return [f for f in fixtures if abs((f["kickoff"] - start).total_seconds()) <= 3 * 3600]


def ct_text(dt):
    c = dt.astimezone(CT)
    return c.strftime("%a %b ") + str(c.day) + ", " + c.strftime("%I:%M %p").lstrip("0") + " CT"


def build_channel(progs, feed_name, fixtures, keep_from, keep_to, lang, lead_max=40):
    """Rewrite one channel's programmes; returns list of (start, stop, title, sub, desc, is_game, lang) and match count."""
    progs = sorted(p for p in progs if p[1] > keep_from and p[0] < keep_to and p[1] > p[0])
    out, games, last_stop = [], 0, None
    for start, stop, title, sub, desc in progs:
        if last_stop and start < last_stop:          # overlapping rows in the source: keep the first
            continue
        fx = match_fixture(start, stop, title, sub, fixtures_near(fixtures, start), lead_max)
        if fx:
            home, away = fx["home"]["displayName"], fx["away"]["displayName"]
            new_title = f"{away} at {home}"
            new_sub = f"{fx['league']}, live on {feed_name}" if fx["league"] else f"Live on {feed_name}"
            bits = [f"{home} vs {away}.", f"Kickoff {ct_text(fx['kickoff'])}."]
            if fx["venue"]:
                bits.append(f"At {fx['venue']}.")
            orig = " / ".join(x for x in (title, sub) if x)
            if orig and orig != f"{home} vs {away}":
                bits.append(f"Listed as: {orig}.")
            if desc:
                bits.append(desc)
            out.append((start, stop, new_title, new_sub, " ".join(bits), True, "en"))
            games += 1
        else:
            m = re.match(r"^(Football|Soccer)\s*:\s*(.+)$", title, re.I)
            sides = split_sides("", sub) if m and sub else None
            if sides:
                out.append((start, stop, f"{sides[0]} vs {sides[1]}", m.group(2).strip(), desc, False, lang))
            else:
                out.append((start, stop, title or "beIN SPORTS", sub, desc, False, lang))
        last_stop = stop
    return out, games


def l1p_prep(progs, chan_name):
    """xmltvfr's Ligue 1+ rows: "Football : Ligue 1 McDonald's | Home / Away" (or " - Home / Away") -> title "Football : Ligue 1
    McDonald's", sub "Home / Away" (any old sub, such as "Ligue 3", goes in front of the description), and the
    numbered channels' idle rows (titled with the channel's own name) -> a plain block that names no competition."""
    out = []
    for start, stop, title, sub, desc in progs:
        m = (re.match(r"^((?:Football|Soccer)\s*:\s*[^|]+?)\s*\|\s*(.+)$", title or "", re.I)
             or re.match(r"^((?:Football|Soccer)\s*:\s*.+?)\s+[-–]\s+(.+?\s/\s.+)$", title or "", re.I))
        if m:
            if sub:
                desc = f"{sub}. {desc}" if desc else sub
            title, sub = m.group(1).strip(), m.group(2).strip()
        elif chan_name and (title or "").strip().lower() == chan_name.lower():
            title, sub, desc = L1P_IDLE_TITLE, None, L1P_IDLE_DESC
        out.append((start, stop, title, sub, desc))
    return out


def fill_gaps(built, keep_from, keep_to, title, desc, lang="en"):
    """Add plain blocks where a channel has no programme (whole hours, at most 6 hours each)."""
    out, cur = [], keep_from
    for p in sorted(built) + [(keep_to, keep_to, None, None, None, False, lang)]:
        while p[0] - cur >= timedelta(minutes=30):
            nxt = min(p[0], cur + timedelta(hours=6))
            out.append((cur, nxt, title, None, desc, False, lang))
            cur = nxt
        if p[2] is not None:
            out.append(p)
            cur = max(cur, p[1])
    return out


def copy_channel(progs, name, keep_from, keep_to, lang="fr"):
    """Copy one channel's programmes as they are, trimmed to the window, overlaps dropped (French by default)."""
    out, last_stop = [], None
    for start, stop, title, sub, desc in sorted(p for p in progs if p[1] > keep_from and p[0] < keep_to and p[1] > p[0]):
        if last_stop and start < last_stop:
            continue
        out.append((start, stop, title or name, sub, desc, False, lang))
        last_stop = stop
    return out


def merge_sources(lists):
    """Programmes from several sources, most trusted first: a later source only fills times nobody has yet.
    Sources round times differently, so overlaps of up to 2 minutes are trimmed, not treated as a clash."""
    tol, out = timedelta(minutes=2), []
    for progs in lists:
        have = list(out)
        for p in sorted(progs):
            if p[1] <= p[0] or any(p[0] < q[1] - tol and p[1] > q[0] + tol for q in have):
                continue
            out.append(p)
    out.sort()
    fixed = []
    for p in out:
        if fixed and p[0] < fixed[-1][1]:
            fixed[-1] = (fixed[-1][0], p[0]) + tuple(fixed[-1][2:])
        fixed.append(p)
    return fixed


# Channels read from the channel's own public schedule (Dec 17, 2026). Sky Cinema Stories: Sky Italia's public guide
# (apid.sky.it, the same data as guidatv.sky.it; channel 9034, Sky channel 302), 7-day windows. TVA Vicenza: the
# channel's own palinsesto pages (guida-tv-11a1-ita.php?gg=1..7, Rome time, today first).
SKY_API = "https://apid.sky.it/gtv/v1/events?from={a}&to={b}&pageSize=100&pageNum=0&env=DTH&channels={ch}"
SKYGUIDE = [("SkyCinemaStories.custom", ["IT: Sky Cinema Stories", "Sky Cinema Stories (Italy)"], "Movie", 9034)]
TVA_URL = "https://tvavicenza.gruppovideomedia.it/it/guida-tv/guida-tv-11a1-ita.php?gg={n}"
TVA = ("TVAVicenza.custom", ["IT: TVA (VICENZA) HD", "TVA Vicenza (Italy)"], "General")


def sky_channel(gid, ch, now):
    """[(gid, start UTC, stop UTC, title, None, synopsis, False, "it")] from Sky's public guide, or []."""
    d0 = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    fmt = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
    seen, out = set(), []
    for a, b in ((d0, d0 + timedelta(days=7)), (d0 + timedelta(days=7), d0 + timedelta(days=9))):
        try:
            j = json.loads(get(SKY_API.format(a=fmt(a), b=fmt(b), ch=ch), timeout=60, ua=BROWSER_UA))
        except Exception as e:
            print(f"WARN {gid}: Sky guide {fmt(a)}: {e}", file=sys.stderr)
            continue
        for e in j.get("events", []):
            try:
                st = datetime.strptime(e["starttime"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
                en = datetime.strptime(e["endtime"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
            except Exception:
                continue
            if st in seen or en <= st:
                continue
            seen.add(st)
            out.append((gid, st, en, e.get("eventTitle") or "Film", None, e.get("eventSynopsis"), False, "it"))
    return sorted(out, key=lambda x: x[1])


def tva_channel(gid, now):
    """TVA Vicenza from its own palinsesto pages; each programme runs to the next start. [] if unreadable."""
    today = now.astimezone(ROME).date()
    starts = []
    for n in range(1, 8):
        try:
            t = get(TVA_URL.format(n=n), timeout=60, ua=BROWSER_UA).decode("cp1252", "ignore")
        except Exception as e:
            print(f"WARN {gid}: day {n}: {e}", file=sys.stderr)
            continue
        body = t.split("Palinsesto TVA", 1)[-1] if "Palinsesto TVA" in t else t
        body = body.split("GRUPPO VIDEOMEDIA", 1)[0]
        lines = [html.unescape(re.sub(r"<[^>]+>", "\n", body)).strip()]
        lines = [x.strip() for x in lines[0].split("\n") if x.strip()]
        day, prev, cur = today + timedelta(days=n - 1), None, None
        for ln in lines:
            m = re.match(r"^(\d{1,2}):(\d{2})\s*-\s*(.+)$", ln)
            if m:
                hh, mm = int(m.group(1)), int(m.group(2))
                if prev is not None and (hh, mm) < prev:
                    day = day + timedelta(days=1)
                prev = (hh, mm)
                cur = [datetime(day.year, day.month, day.day, hh, mm, tzinfo=ROME).astimezone(UTC), m.group(3).strip()]
                starts.append(cur)
            elif cur is not None and len(ln) < 80 and not ln.startswith("Palinsesto") and cur[1] in ("Film", "Telefilm", "Serie tv"):
                cur[1] = cur[1] + ": " + nice_title(ln)
    uniq = {}
    for st, title in starts:
        uniq.setdefault(st, title)
    seq = sorted(uniq.items())
    progs = []
    for i, (st, title) in enumerate(seq):
        nxt = seq[i + 1][0] if i + 1 < len(seq) else st + timedelta(hours=1)
        if timedelta(minutes=1) <= nxt - st <= timedelta(hours=8):
            progs.append((gid, st, nxt, title, None, None, False, "it"))
    return progs


RDS_URL = "https://www.rds.it/palinsesto"
RDS = ("RDSSocialTV.custom", ["IT| RDS SOCIAL TV HD", "RDS Social TV (Italy)"], "Music")


def rds_today(now):
    """[(start Rome datetime, title)] for today from RDS's own palinsesto page (the radio shows RDS Social TV films)."""
    try:
        t = get(RDS_URL, timeout=60, ua=BROWSER_UA).decode("utf-8", "ignore")
    except Exception as e:
        print(f"WARN RDS: {e}", file=sys.stderr)
        return []
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    lines = [x.strip() for x in html.unescape(re.sub(r"<[^>]+>", "\n", t)).split("\n") if x.strip()]
    day = now.astimezone(ROME).date()
    out, prev = [], None
    for i, ln in enumerate(lines):
        m = re.match(r"^(\d{1,2}):(\d{2})$", ln)
        if m and i + 1 < len(lines) and not re.match(r"^\d", lines[i + 1]):
            hh, mm = int(m.group(1)), int(m.group(2))
            if prev is not None and (hh, mm) < prev:
                day = day + timedelta(days=1)
            prev = (hh, mm)
            out.append((datetime(day.year, day.month, day.day, hh, mm, tzinfo=ROME), lines[i + 1]))
    return out if len(out) >= 5 else []


def rds_channel(gid, now, keep_from, keep_to):
    """Today's schedule from RDS, repeated on every other day of the same kind (Mon-Fri or Sat-Sun); other days get
    plain "RDS Social TV" blocks until a build runs on that kind of day."""
    today = rds_today(now)
    progs = []
    if today:
        base = today[0][0].date()
        weekend = base.weekday() >= 5
        end0 = today[0][0] + timedelta(days=1)
        d = keep_from.astimezone(ROME).date() - timedelta(days=1)
        last = keep_to.astimezone(ROME).date() + timedelta(days=1)
        while d <= last:
            shift = (d - base).days
            if (d.weekday() >= 5) == weekend:
                seq = [(st.replace(tzinfo=None) + timedelta(days=shift), ti) for st, ti in today]
                seq = [(datetime(x.year, x.month, x.day, x.hour, x.minute, tzinfo=ROME).astimezone(UTC), ti) for x, ti in seq]
                for i, (st, ti) in enumerate(seq):
                    nxt = seq[i + 1][0] if i + 1 < len(seq) else seq[0][0] + timedelta(days=1)
                    if st < keep_to and nxt > keep_from:
                        progs.append((gid, st, nxt, ti, None, None, False, "it"))
            d += timedelta(days=1)
    return progs


def title_blocks(gid, title, d, end, covered=()):
    """Plain 6-hour blocks named for the channel over every stretch the schedule does not cover."""
    out = []
    while d < end:
        nxt = d + timedelta(hours=6)
        if not any(a0 < nxt and b0 > d for a0, b0 in covered):
            out.append((gid, d, nxt, title, None, None, False, "it"))
        d = nxt
    return out


def nice_title(t):
    """MYmovies titles are upper case: "L'OMBRA DEL DIAVOLO" -> "L'Ombra Del Diavolo"."""
    t = re.sub(r"\s+", " ", t).strip()
    roman = {"II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII", "XIII"}
    word = lambda m: m.group(0) if m.group(0) in roman else m.group(0)[0].upper() + m.group(0)[1:].lower()
    return re.sub(r"[^\W\d_]+(?:'[^\W\d_]+)?", word, t) if t.isupper() else t


def mymovies_day(raw, day):
    """[(start Rome datetime, title)] from one MYmovies channel-day page; times after midnight roll to the next day."""
    t = raw.decode("utf-8", "ignore")
    out, prev = [], None
    d = day
    for blk in t.split('class="schedine-titolo">')[1:]:
        title = html.unescape(re.sub(r"<[^>]+>", "", blk.split("</div>", 1)[0]))
        det = blk.split("orari-dettaglio", 1)[1] if "orari-dettaglio" in blk else ""
        det = det.split("LA7CINEMA", 1)[0] if "LA7CINEMA" in det else det.split('class="clear10"', 1)[0]
        for hm in re.findall(r">\s*(\d{1,2}):(\d{2})\s*<", det):
            hh, mm = int(hm[0]), int(hm[1])
            if prev is not None and (hh, mm) < prev:
                d = d + timedelta(days=1)
            prev = (hh, mm)
            out.append((datetime(d.year, d.month, d.day, hh, mm, tzinfo=ROME), nice_title(title)))
    return out


def web_channel(gid, url, days, now):
    """Programmes for a WEB channel: [(gid, start UTC, stop UTC, title, None, None, False, "it")], or [] if unreadable."""
    today = now.astimezone(ROME).date()
    starts = {}
    for k, day in zip(range(-1, len(days) - 1), days):
        try:
            items = mymovies_day(get(url.format(day=day), timeout=60, ua=BROWSER_UA), today + timedelta(days=k))
        except Exception as e:
            print(f"WARN {gid}: {url.format(day=day)}: {e}")
            continue
        for st, title in items:
            starts.setdefault(st.astimezone(UTC), title)
    seq = sorted(starts.items())
    progs = []
    for i, (st, title) in enumerate(seq):
        nxt = seq[i + 1][0] if i + 1 < len(seq) else st + timedelta(hours=2)
        if timedelta(minutes=1) <= nxt - st <= timedelta(hours=6):
            progs.append((gid, st, nxt, title, None, None, False, "it"))
    return progs


def schwab_today():
    """[(start "hh:mm AM", end, title, type)] for the current Central day from the network's own schedule, or []."""
    try:
        sched = json.loads(get(SCHWAB_API + "schedule", timeout=60, ua=BROWSER_UA))
        names = {x["id"]: x["name"] for x in json.loads(get(SCHWAB_API + "show", timeout=60, ua=BROWSER_UA))}
    except Exception as e:
        print(f"WARN {SCHWAB_ID}: schedule unreadable ({e}); weekly grid used", file=sys.stderr)
        return []
    out = []
    for x in sched:
        t = lambda v: datetime.strptime(v.replace(" America/Chicago", ""), "%I:%M %p").strftime("%H:%M")
        try:
            a, b = t(x["startTime"]), t(x["endTime"])
        except Exception:
            continue
        b = "24:00" if b in ("23:59", "00:00") else b
        if x.get("showId") in names and a < b:
            out.append((a, b, names[x["showId"]], x.get("type") or "replay"))
    return out if len(out) >= 5 else []


def schwab_channel(day_from, day_to):
    """Programmes for Schwab Network across the window (Central days), today from the live schedule when readable."""
    today = datetime.now(CT).date()
    live_today = schwab_today()
    progs, d = [], day_from
    while d < day_to:
        nxt = (d + timedelta(days=1, hours=2)).replace(hour=0)       # next CT midnight, safe across DST
        grid = live_today if (d.date() == today and live_today) else (SCHWAB_WEEKEND if d.weekday() >= 5 else SCHWAB_WEEKDAY)
        at = lambda hm: nxt if hm == "24:00" else d.replace(hour=int(hm[:2]), minute=int(hm[3:]))
        cur = d
        for a, b, title, kind in sorted(grid):
            b0, b1 = at(a), at(b)
            if b0 < cur:
                continue
            if b0 > cur:
                progs.append((SCHWAB_ID, cur.astimezone(UTC), b0.astimezone(UTC), SCHWAB_GAP[0], None, SCHWAB_GAP[1], False, "en"))
            progs.append((SCHWAB_ID, b0.astimezone(UTC), b1.astimezone(UTC), title, None,
                          "Live." if kind == "live" else "Replay.", False, "en"))
            cur = b1
        if cur < nxt:
            progs.append((SCHWAB_ID, cur.astimezone(UTC), nxt.astimezone(UTC), SCHWAB_GAP[0], None, SCHWAB_GAP[1], False, "en"))
        d = nxt
    return progs, bool(live_today)


SPORT_PREFIX = re.compile(r"^(football|foot |basket|handball|rugby|hockey|volley|tennis|golf|boxe|cyclisme|futsal|baseball)[^:|]*\s:\s", re.I)


def sports_block(title, sub, is_game):
    """Dec 19, 2026: True when a French sports-channel block is a game or live event (green in the guide); False for idle
    filler, studio shows, magazines, pre-match and post-match blocks, which get the default color so a live game stands out."""
    if is_game:
        return True
    t = (title or "").strip()
    low = t.lower()
    if low.startswith("esport") or re.search(r"(avant|apr[eè]s)-match", low):
        return False
    if re.search(r"\svs\s", t):                       # "Home vs Away"
        return True
    if " : " not in t and " / " in t:                   # "Home / Away"
        return True
    return bool(SPORT_PREFIX.match(t))                  # "Football : League | Home / Away", "Basket-ball : NBA"


def render(chans, allprogs, now, source_info):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<tv generator-info-name="bein-epg" source-info-name={quoteattr(source_info)} '
           f'date="{now.strftime("%Y%m%d%H%M%S +0000")}">']
    for gid, names, icon in chans:
        out.append(f"  <channel id={quoteattr(gid)}>")
        for n in names:
            out.append(f'    <display-name lang="en">{escape(n)}</display-name>')
        if icon:
            out.append(f"    <icon src={quoteattr(icon)} />")
        out.append("  </channel>")
    for gid, s, t, title, sub, desc, is_game, lang in allprogs:
        out.append(f'  <programme start="{xt(s)}" stop="{xt(t)}" channel={quoteattr(gid)}>')
        out.append(f'    <title lang="{lang}">{escape(title)}</title>')
        if sub:
            out.append(f'    <sub-title lang="{lang}">{escape(sub)}</sub-title>')
        if desc:
            out.append(f'    <desc lang="{lang}">{escape(desc)}</desc>')
        cat = "Other" if gid == DIVIDER_ID else CATEGORY.get(gid, "Sports")
        if gid not in CATEGORY and not sports_block(title, sub, is_game):
            cat = "Other"
        out.append(f'    <category lang="en">{cat}</category>')
        if is_game:
            out.append('    <category lang="en">Soccer</category>')
        out.append("  </programme>")
    out.append("</tv>")
    return ("\n".join(out) + "\n").encode("utf-8")


def body_hash(xml_bytes):
    """Hash of the guide without the <tv ... date=...> header line."""
    lines = xml_bytes.split(b"\n")
    return hashlib.sha256(b"\n".join(l for l in lines if not l.startswith(b"<tv "))).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days-ahead", type=int, default=7)
    ap.add_argument("--days-back", type=int, default=1)
    ap.add_argument("--out", required=True, help="output path for the plain .xml; a .xml.gz is written next to it")
    ap.add_argument("--report", help="optional JSON status file")
    ap.add_argument("--fr-file", help="local copy of the France source (testing)")
    a = ap.parse_args()

    now = datetime.now(UTC)
    day0 = now.astimezone(CT).replace(hour=0, minute=0, second=0, microsecond=0)
    keep_from = (day0 - timedelta(days=a.days_back)).astimezone(UTC)
    keep_to = (day0 + timedelta(days=a.days_ahead + 1)).astimezone(UTC)

    fx_map = espn_fixtures((day0 - timedelta(days=a.days_back + 1)).date(), (day0 + timedelta(days=a.days_ahead + 1)).date())
    fixtures = list(fx_map.values())
    if len(fixtures) < 20:
        raise SystemExit(f"ESPN returned only {len(fixtures)} soccer games; not writing")

    # France
    fr_raw = open(a.fr_file, "rb").read() if a.fr_file else get(FR_URL, timeout=300)
    if fr_raw[:2] == b"\x1f\x8b":
        fr_raw = gzip.decompress(fr_raw)
    fprogs, ficons = parse_xmltv(fr_raw, {src for src, _, _ in FRANCE + LIGUE1PLUS} | {src for src, _, _, _ in EXTRA})
    fr_count = sum(len(fprogs.get(src, [])) for src, _, _ in FRANCE)
    if fr_count < 300:
        raise SystemExit(f"France source has only {fr_count} programmes for beIN; not writing")

    chans, allprogs, rows = [], [], []
    for src, gid, names in FRANCE:
        built, games = build_channel(fprogs.get(src, []), names[0].replace(" (France)", ""), fixtures, keep_from, keep_to, "fr")
        chans.append((gid, names, ICON))
        allprogs += [(gid,) + p for p in built]
        rows.append({"guide_id": gid, "feed": "France", "programmes": len(built), "live_games": games,
                     "last_stop": xt(max(p[1] for p in built)) if built else None})

    # Ligue 1+. A missing or empty channel is left out; it never stops the build.
    for src, gid, names in LIGUE1PLUS:
        feed = names[0].replace(" (France)", "")
        progs = l1p_prep(fprogs.get(src, []), feed if src != "Ligue1Plus.fr" else None)
        if not progs:
            print(f"note: no programmes for {src}; left out", file=sys.stderr)
            continue
        built, games = build_channel(progs, feed, fixtures, keep_from, keep_to, "fr", lead_max=75)
        if src != "Ligue1Plus.fr":
            built = fill_gaps(built, keep_from, keep_to, L1P_IDLE_TITLE, L1P_IDLE_DESC)
        built = [p[:6] + ("en",) if p[2] == L1P_IDLE_TITLE else p for p in built]
        chans.append((gid, names, ICON))
        allprogs += [(gid,) + p for p in built]
        rows.append({"guide_id": gid, "feed": "France (Ligue 1+)", "programmes": len(built), "live_games": games,
                     "last_stop": xt(max(p[1] for p in built)) if built else None})

    # Other French channels, copied as they are. A missing one is left out; it never stops the build.
    for src, gid, names, cat in EXTRA:
        built = copy_channel(fprogs.get(src, []), names[0], keep_from, keep_to)
        if not built:
            print(f"note: no programmes for {src}; left out", file=sys.stderr)
            continue
        if gid in EXTRA_HOLES:
            built = fill_gaps(built, built[0][0], built[-1][1], *EXTRA_HOLES[gid], "fr")
        chans.append((gid, names, None))
        allprogs += [(gid,) + p for p in built]
        rows.append({"guide_id": gid, "feed": "France", "programmes": len(built), "live_games": 0,
                     "last_stop": xt(max(p[1] for p in built))})

    # Divider placeholder: one block per US Central day across the window.
    chans.append((DIVIDER_ID, DIVIDER_NAMES, None))
    d = day0 - timedelta(days=a.days_back)
    while d < day0 + timedelta(days=a.days_ahead + 1):
        nxt = (d + timedelta(days=1, hours=2)).replace(hour=0)   # next CT midnight, safe across DST changes
        allprogs.append((DIVIDER_ID, d.astimezone(UTC), nxt.astimezone(UTC), DIVIDER_TITLE, None, DIVIDER_DESC, False, "en"))
        d = nxt

    # Filler channels: fixed blocks on the US Central clock across the window.
    for gid, names, hours, title, desc, _ in FILLERS:
        chans.append((gid, names, None))
        d = day0 - timedelta(days=a.days_back)
        end = day0 + timedelta(days=a.days_ahead + 1)
        while d < end:
            nxt = (d.astimezone(UTC) + timedelta(hours=hours)).astimezone(CT)   # real hours, safe across DST
            allprogs.append((gid, d.astimezone(UTC), nxt.astimezone(UTC), title, None, desc, False, "en"))
            d = nxt

    # Weekly-schedule channels: live shows at fixed Central times, a plain title in between.
    for gid, names, _, shows, (gap_title, gap_desc) in WEEKLY:
        chans.append((gid, names, None))
        d = day0 - timedelta(days=a.days_back)
        end = day0 + timedelta(days=a.days_ahead + 1)
        while d < end:
            nxt_day = (d + timedelta(days=1, hours=2)).replace(hour=0)     # next CT midnight, safe across DST
            blocks = []
            for wd, s0, s1, title, desc in shows:
                if d.weekday() in wd:
                    h0, m0 = map(int, s0.split(":")); h1, m1 = map(int, s1.split(":"))
                    b1 = nxt_day if (h1, m1) == (24, 0) else d.replace(hour=h1, minute=m1)   # "24:00" = midnight
                    blocks.append((d.replace(hour=h0, minute=m0), b1, title, desc))
            cur = d
            for b0, b1, title, desc in sorted(blocks):
                if b0 > cur:
                    allprogs.append((gid, cur.astimezone(UTC), b0.astimezone(UTC), gap_title, None, gap_desc, False, "en"))
                allprogs.append((gid, b0.astimezone(UTC), b1.astimezone(UTC), title, None, desc, False, "en"))
                cur = b1
            if cur < nxt_day:
                allprogs.append((gid, cur.astimezone(UTC), nxt_day.astimezone(UTC), gap_title, None, gap_desc, False, "en"))
            d = nxt_day

    # Copied channels from other public guides. A source that fails or lacks a channel never stops the build.
    copy_counts = {}
    for url, clist in COPIES:
        try:
            raw = get(url, timeout=120)
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            cprogs, _ = parse_xmltv(raw, {c[0] for c in clist})
        except Exception as e:
            print(f"note: {url} unreadable ({e}); its channels left out", file=sys.stderr)
            cprogs = {}
        for src, gid, names, _, lang, *extra in clist:
            built = copy_channel(cprogs.get(src, []), names[0], keep_from, keep_to, lang)
            if extra:  # optional shift in seconds (feed runs behind its guide)
                sh = timedelta(seconds=extra[0])
                built = [(p[0] + sh, p[1] + sh) + tuple(p[2:]) for p in built]
            copy_counts[gid] = len(built)
            if not built:
                print(f"note: no programmes for {src}; left out", file=sys.stderr)
                continue
            chans.append((gid, names, None))
            allprogs += [(gid,) + p for p in built]

    # Channels merged from several guides (see MERGED). A source that fails is skipped; the others still count.
    merged_report, src_cache = {}, {}
    for gid, names, _, lang, sources, (hole_title, hole_desc) in MERGED:
        lists, per_source = [], []
        for url, src in sources:
            try:
                if url not in src_cache:
                    src_cache[url] = get(url, timeout=120)
                got = parse_xmltv(src_cache[url], {src})[0].get(src, [])
            except Exception as e:
                print(f"note: {url} unreadable ({e}); skipped for {gid}", file=sys.stderr)
                got = []
            lists.append(got)
            per_source.append(len(got))
        built = copy_channel(merge_sources(lists), names[0], keep_from, keep_to, lang)
        real = len(built)
        if built:
            built = fill_gaps(built, built[0][0], built[-1][1], hole_title, hole_desc, lang)
        ahead = round((built[-1][1] - now).total_seconds() / 3600, 1) if built else 0
        merged_report[gid] = {"programmes": real, "hole_blocks": len(built) - real, "hours_ahead": ahead,
                              "from_each_source": per_source}
        if not built:
            print(f"note: no programmes for {gid} from any source; left out", file=sys.stderr)
            continue
        chans.append((gid, names, None))
        allprogs += [(gid,) + p for p in built]

    # Web-listing channels (Italian TV day from a public listings page); plain "Film" blocks if unreadable.
    web_counts = {}
    for gid, names, _, url, days in WEB:
        chans.append((gid, names, None))
        progs = [p for p in web_channel(gid, url, days, now) if p[2] > keep_from and p[1] < keep_to]
        web_counts[gid] = len(progs)
        if gid in WEB_BACKUP:
            burl, bsrc = WEB_BACKUP[gid]
            try:
                if burl not in src_cache:
                    src_cache[burl] = get(burl, timeout=120)
                got = parse_xmltv(src_cache[burl], {bsrc})[0].get(bsrc, [])
            except Exception as e:
                print(f"note: {burl} unreadable ({e}); no backup for {gid}", file=sys.stderr)
                got = []
            if got:
                mine = [(p[1], p[2], p[3], None, None) for p in progs]
                built = copy_channel(merge_sources([mine, got]), names[0], keep_from, keep_to, "it")
                web_counts[gid + " (with backup)"] = len(built)
                progs = [(gid,) + p for p in built]
        if not progs:
            d = day0 - timedelta(days=a.days_back)
            while d < keep_to:
                nxt = (d.astimezone(UTC) + timedelta(hours=2)).astimezone(CT)
                progs.append((gid, d.astimezone(UTC), nxt.astimezone(UTC), "Film", None, None, False, "it"))
                d = nxt
        allprogs.extend(progs)

    # Schwab Network (business news; network's own schedule for today, weekly grid for other days).
    chans.append((SCHWAB_ID, SCHWAB_NAMES, None))
    sprogs, schwab_live = schwab_channel(day0 - timedelta(days=a.days_back), day0 + timedelta(days=min(a.days_ahead, 3) + 1))
    allprogs.extend(sprogs)

    # Channels read from their own public schedule; 6-hour title blocks where the source has nothing.
    api_counts, start0 = {}, (day0 - timedelta(days=a.days_back)).astimezone(UTC)
    for gid, names, title, progs in (
            (SKYGUIDE[0][0], SKYGUIDE[0][1], "Sky Cinema Stories", sky_channel(SKYGUIDE[0][0], SKYGUIDE[0][3], now)),
            (RDS[0], RDS[1], "RDS Social TV", rds_channel(RDS[0], now, keep_from, keep_to)),
            (TVA[0], TVA[1], "TVA Vicenza", tva_channel(TVA[0], now))):
        chans.append((gid, names, None))
        progs = [p for p in progs if p[2] > keep_from and p[1] < keep_to]
        api_counts[gid] = len(progs)
        allprogs.extend(progs + title_blocks(gid, title, start0, keep_to, [(p[1], p[2]) for p in progs]))
    print("API channels:", api_counts)

    if not allprogs:
        raise SystemExit("no programmes; not writing")
    data = render(chans, allprogs, now, "xmltvfr.fr (beIN SPORTS France, Ligue 1+, Arte, franceinfo), ESPN fixtures, MYmovies (La7 Cinema), epgshare01 (Nove, Rai Premium, Rai Storia, Rai 2, Rai 5, Rai Movie, Sky TG24, Class CNBC, Rai News 24, Sky Sport Golf), Plex via epgshare01 and i.mjh.nz (Movieitaly Channel), Salem News Channel program guide, Schwab Network schedule")
    tmp = a.out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, a.out)
    with open(tmp, "wb") as f:
        f.write(gzip.compress(data, mtime=0))
    os.replace(tmp, a.out + ".gz")

    report = {"built_utc": now.isoformat(timespec="seconds"), "channels": len(chans), "programmes": len(allprogs),
              "bytes": len(data), "body_sha256": body_hash(data), "espn_games": len(fixtures),
              "live_games_titled": sum(r["live_games"] for r in rows), "divider_channel": DIVIDER_ID, "filler_channels": [f[0] for f in FILLERS],
              "weekly_channels": [w[0] for w in WEEKLY], "schwab": {"programmes": len(sprogs), "today_from_schedule": schwab_live}, "web_channels": web_counts, "copied_channels": copy_counts, "merged_channels": merged_report,
              "channels_detail": rows}
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
    print(f"wrote {a.out}: {len(chans)} channels, {len(allprogs)} programmes, {len(data)} bytes; "
          f"live games titled {report['live_games_titled']}", file=sys.stderr)


if __name__ == "__main__":
    main()
