#!/usr/bin/env python3
"""Italian football team-channel XMLTV guide (Serie A and Serie B).

One guide channel per team. Each channel shows:
  * a 2-hour game block at kickoff for every league match of that team, and
  * "Next game: ..." filler between games, with date and time in US Central.

Data source: ESPN's public soccer feed. The team list for each league is read
from ESPN on every run, so promotion and relegation are picked up on their own:
a team's guide id stays the same when it changes league.

Standard library only (Python 3.9+). Exits non-zero and writes nothing if any
request fails, so a hosted copy is never replaced by a partial file.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape, quoteattr
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")
IT = ZoneInfo("Europe/Rome")
UTC = timezone.utc
BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}"
LEAGUES = {"ita.1": "Serie A", "ita.2": "Serie B"}
BROADCAST = {"ita.1": "live on DAZN", "ita.2": "live on DAZN"}
GAME_LEN = timedelta(hours=2)
LOGO = "https://a.espncdn.com/i/teamlogos/soccer/500/{tid}.png"
# Teams whose ESPN dark-mode crest reads better on a dark TV guide (checked Dec 2, 2026).
LOGO_DARK = "https://a.espncdn.com/i/teamlogos/soccer/500-dark/{tid}.png"
DARK = {"103", "104", "105", "107", "110", "111", "112", "113", "118", "119", "2734", "3952", "3997"}

# ESPN team id -> short name used in the guide id and the channel's English
# display-name. NOT used in programme titles (see nm() below).
# Guide id is "Calcio_<Name>.custom" (one dot on purpose); never change a team's
# entry, because TVLok channels are mapped to these ids. Teams not listed here
# still get a channel, named from ESPN's short name.
NAMES = {
    # Serie A 2026-27
    "103": "Milan", "104": "Roma", "105": "Atalanta", "107": "Bologna",
    "2925": "Cagliari", "2572": "Como", "109": "Fiorentina", "4057": "Frosinone",
    "3263": "Genoa", "110": "Inter", "111": "Juventus", "112": "Lazio",
    "113": "Lecce", "4007": "Monza", "114": "Napoli", "115": "Parma",
    "3997": "Sassuolo", "239": "Torino", "118": "Udinese", "17530": "Venezia",
    # Serie B 2026-27
    "3346": "Ascoli", "4055": "Avellino", "3988": "Carrarese", "3257": "Catanzaro",
    "3337": "Cesena", "120": "Vicenza", "11137": "Virtus Entella", "3956": "Pisa",
    "119": "Hellas Verona", "3975": "Juve Stabia", "3991": "Mantova", "2573": "Modena",
    "2923": "Palermo", "2574": "Empoli", "3345": "Arezzo", "3952": "Padova",
    "2734": "Sampdoria", "4050": "Cremonese", "4059": "Benevento", "11139": "Südtirol",
}
# Exact IPTV channel names for each team, written as extra display-names so a
# player can match the guide channel to the stream channel by name.
# Dec 2026: the SERIE A| <TEAM> names were removed. That team category was a
# stale 2023-24 lineup whose streams carried other events, and it is no longer used.
PROVIDER_NAMES = {
    "111": ["IT| DAZN : SERIE A 1 Juventus"],
    "110": ["IT| DAZN : SERIE A 2 INTER"],
    "103": ["IT| DAZN : SERIE A 3 Milan"],
    "114": ["IT| DAZN : SERIE A 4 Napoli"],
    "104": ["IT| DAZN : SERIE A 5 Roma"],
    "112": ["IT| DAZN : SERIE A 6 Lazio"],
    "2572": ["IT| DAZN : SERIE A 7 COMO"],
    "105": ["IT| DAZN : SERIE A 8 Atalanta"],
    "107": ["IT| DAZN : SERIE A 9 Bologna"],
    "3263": ["IT| DAZN : SERIE A 10 Genoa"],
    "109": ["IT| DAZN : SERIE A 11 Fiorentina"],
    "3997": ["IT| DAZN : SERIE A 12 SASSUOLO"],
    "4007": ["IT| DAZN : SERIE A 13 MONZA"],
    "118": ["IT| DAZN : SERIE A 14 Udinese"],
    "4057": ["IT| DAZN : SERIE A 15 FROSINONE"],
    "239": ["IT| DAZN : SERIE A 16 Torino"],
    "17530": ["IT| DAZN : SERIE A 17 VENEZIA"],
    "113": ["IT| DAZN : SERIE A 18 Lecce"],
    "2925": ["IT| DAZN : SERIE A 19 Cagliari"],
    "115": ["IT| DAZN : SERIE A 20 PARMA"],
    "3346": ["IT| DAZN : SERIE B 1 Ascoli"],
    "4055": ["IT| DAZN : SERIE B 2 Avellino"],
    "3988": ["IT| DAZN : SERIE B 3 Carrarese"],
    "3257": ["IT| DAZN : SERIE B 4 CATANZARO"],
    "3337": ["IT| DAZN : SERIE B 5 Cesena"],
    "120": ["IT| DAZN : SERIE B 6 L.R. Vicenza"],
    "11137": ["IT| DAZN : SERIE B 7 Virtus Entella"],
    "3956": ["IT| DAZN : SERIE B 8 PISA"],
    "119": ["IT| DAZN : SERIE B 9 VERONA"],
    "3975": ["IT| DAZN : SERIE B 10 Juve Stabia"],
    "3991": ["IT| DAZN : SERIE B 11 Mantova"],
    "2573": ["IT| DAZN : SERIE B 12 Modena"],
    "2923": ["IT| DAZN : SERIE B 13 Palermo"],
    "2574": ["IT| DAZN : SERIE B 14 Empoli"],
    "3345": ["IT| DAZN : SERIE B 15 Arezzo"],
    "3952": ["IT| DAZN : SERIE B 16 Padova"],
    "2734": ["IT| DAZN : SERIE B 17 Sampdoria"],
    "4050": ["IT| DAZN : SERIE B 18 CREMONESE"],
    "4059": ["IT| DAZN : SERIE B 19 Benevento"],
    "11139": ["IT| DAZN : SERIE B 20 Südtirol"],
}
# Short names for the guide id and channel display-name of teams not in NAMES.
# Not used in programme titles.
NAME_FIX = {"US Avellino": "Avellino", "Sudtirol": "Südtirol", "Inter Milan": "Inter",
            "Internazionale": "Inter", "AC Milan": "Milan", "AS Roma": "Roma", "Verona": "Hellas Verona"}


def fetch(url):
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "italy-epg/2.0", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw)
        except Exception as e:  # network hiccup: back off and retry
            last = e
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"ESPN fetch failed: {url}: {last}")


def league_teams(league):
    d = fetch(BASE.format(league=league) + "/teams")
    teams = [t["team"] for t in d["sports"][0]["leagues"][0]["teams"]]
    if len(teams) < 10:
        raise RuntimeError(f"{league}: only {len(teams)} teams listed, refusing to build")
    return {t["id"]: t for t in teams}


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]", "", s)


def guide_id(tid, espn_team):
    return f"Calcio_{slug(short_name(tid, espn_team))}.custom"


def short_name(tid, espn_team=None):
    if tid in NAMES:
        return NAMES[tid]
    t = espn_team or {}
    n = t.get("shortDisplayName") or t.get("displayName") or tid
    return NAME_FIX.get(n, n)


def nm(team):
    """Team name for programme titles and descriptions: ESPN's displayName, unchanged.

    TVLok's Sports tab names teams exactly as ESPN's displayName ("AS Roma",
    "Internazionale", "AC Milan", "US Avellino", "Sudtirol") and matches a
    channel's guide listing to a game by those names ("In your guide now").
    On Dec 4, 2026 "Sampdoria at Pisa" matched Pisa vs Sampdoria, but
    "Roma at Bologna" did not match Bologna vs AS Roma. Do not shorten or
    restyle these names.
    """
    return team.get("displayName") or team.get("shortDisplayName") or "?"


def score_of(c):
    s = c.get("score")
    if isinstance(s, dict):
        return s.get("displayValue") or (str(int(s["value"])) if s.get("value") is not None else None)
    return s


def parse_events(data):
    out = []
    for e in data.get("events", []):
        comp = e["competitions"][0]
        st = (comp.get("status") or e.get("status") or {}).get("type", {})
        home = next(c for c in comp["competitors"] if c["homeAway"] == "home")
        away = next(c for c in comp["competitors"] if c["homeAway"] == "away")
        out.append({
            "id": e["id"],
            "start": datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(UTC),
            "time_ok": bool(comp.get("timeValid", True)),
            "home": nm(home["team"]), "away": nm(away["team"]),
            "hs": score_of(home), "as": score_of(away),
            "status": st.get("name", ""),
            "completed": bool(st.get("completed")),
            "venue": (comp.get("venue") or {}).get("fullName", ""),
            "city": ((comp.get("venue") or {}).get("address") or {}).get("city", ""),
        })
    return out


def hm(d):
    return f"{d.hour % 12 or 12}:{d:%M} {'AM' if d.hour < 12 else 'PM'}"


def ct_str(dt):
    d = dt.astimezone(CT)
    return f"{d:%a} {d.month}/{d.day} {hm(d)}"


def long_date(d):
    return f"{d:%A}, {d:%B} {d.day}, {d.year}"


def xt(dt):
    return dt.astimezone(UTC).strftime("%Y%m%d%H%M%S +0000")


def matchup(ev):
    return f"{ev['away']} at {ev['home']}"


def when_text(ev):
    if not ev["time_ok"]:
        d = ev["start"].astimezone(IT)
        return f"{d:%a} {d.month}/{d.day} (time TBA)"
    return ct_str(ev["start"]) + " CT"


def long_when(ev):
    d = ev["start"]
    if not ev["time_ok"]:
        return long_date(d.astimezone(IT)) + ", kickoff time not announced yet"
    c = d.astimezone(CT)
    return f"{long_date(c)} at {hm(c)} CT ({d.astimezone(IT):%H:%M} in Italy)"


def result_text(ev):
    if ev["hs"] is None or ev["as"] is None:
        return None
    d = ev["start"].astimezone(CT)
    return f"{ev['home']} {ev['hs']}-{ev['as']} {ev['away']} ({d:%b} {d.day})"


def place(ev):
    return ", ".join(x for x in (ev["venue"], ev["city"]) if x)


def build_team(events, league, win_start, win_end, block_h, now):
    lname = LEAGUES[league]
    events = sorted({e["id"]: e for e in events}.values(), key=lambda e: e["start"])
    live = [e for e in events if "POSTPONED" not in e["status"] and "CANCEL" not in e["status"]]
    progs = []
    timed = [e for e in live if e["time_ok"]]
    for e in timed:  # game blocks
        s, t = e["start"], e["start"] + GAME_LEN
        if t <= win_start or s >= win_end:
            continue
        desc = f"{lname}. {matchup(e)}. {place(e)}. Kickoff {hm(s.astimezone(CT))} CT ({s.astimezone(IT):%H:%M} in Italy)."
        if e["completed"] and result_text(e):
            desc += f" Final: {result_text(e)}."
        progs.append((s, t, matchup(e), f"{lname}, {BROADCAST[league]}", desc, True))
    busy = sorted((e["start"], e["start"] + GAME_LEN) for e in timed)
    c0 = win_start.astimezone(CT)
    cur = c0.replace(hour=(c0.hour // block_h) * block_h, minute=0, second=0, microsecond=0).astimezone(UTC)
    while cur < win_end:  # filler blocks on the CT clock, cut around games
        nxt_boundary = (cur.astimezone(CT) + timedelta(hours=block_h)).astimezone(UTC)
        seg_start, seg_end = cur, nxt_boundary
        for (gs, ge) in busy:
            if gs < seg_end and ge > seg_start:
                if gs > seg_start:
                    seg_end = gs
                else:
                    seg_start = ge
        if seg_start < seg_end:
            upcoming = [e for e in live if e["start"] >= seg_start - timedelta(minutes=1)]
            upcoming = [e for e in upcoming if not e["completed"]] or upcoming
            prior = [e for e in timed if e["start"] + GAME_LEN <= seg_start]
            past = prior[-1:] if prior and prior[-1]["completed"] else []
            if not prior:
                past = [e for e in live if e["completed"]][-1:]
            if upcoming:
                n = upcoming[0]
                title = f"Next game: {matchup(n)}, {when_text(n)}"
                desc = f"Next {lname} game: {matchup(n)} on {long_when(n)}. {place(n)}."
            else:
                title = f"No upcoming {lname} game scheduled"
                desc = f"No upcoming {lname} game is on the schedule."
            if past and result_text(past[-1]) and past[-1]["start"] < now:
                desc += f" Last game: {result_text(past[-1])}."
            progs.append((seg_start, seg_end, title, None, desc, False))
        cur = seg_end if seg_end < nxt_boundary else nxt_boundary
    progs.sort(key=lambda p: p[0])
    return progs


def render(chans, allprogs, now):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<tv generator-info-name="italy-epg" source-info-name="ESPN ita.1 ita.2" date="{now.strftime("%Y%m%d%H%M%S +0000")}">']
    for gid, short, lname, tid in chans:
        out.append(f"  <channel id={quoteattr(gid)}>")
        for pn in PROVIDER_NAMES.get(tid, []):
            out.append(f'    <display-name lang="it">{escape(pn)}</display-name>')
        out.append(f'    <display-name lang="en">{escape(short)} ({lname})</display-name>')
        out.append(f'    <icon src="{(LOGO_DARK if tid in DARK else LOGO).format(tid=tid)}" />')
        out.append("  </channel>")
    for gid, s, t, title, sub, desc, is_game in allprogs:
        out.append(f'  <programme start="{xt(s)}" stop="{xt(t)}" channel={quoteattr(gid)}>')
        out.append(f'    <title lang="en">{escape(title)}</title>')
        if sub:
            out.append(f'    <sub-title lang="en">{escape(sub)}</sub-title>')
        out.append(f'    <desc lang="en">{escape(desc)}</desc>')
        # Dec 19, 2026: only a game block is Sports (green in the guide). "Next game" filler is Other, the default
        # color, so the live game stands out when scrolling the list.
        out.append('    <category lang="en">%s</category>' % ("Sports" if is_game else "Other"))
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
    ap.add_argument("--days-ahead", type=int, default=10)
    ap.add_argument("--days-back", type=int, default=1)
    ap.add_argument("--block-hours", type=int, default=6)
    ap.add_argument("--out", required=True, help="output path for the plain .xml; a .xml.gz is written next to it")
    ap.add_argument("--report", help="optional JSON status file")
    a = ap.parse_args()

    now = datetime.now(UTC)
    day0 = now.astimezone(CT).replace(hour=0, minute=0, second=0, microsecond=0)
    win_start = (day0 - timedelta(days=a.days_back)).astimezone(UTC)
    win_end = (day0 + timedelta(days=a.days_ahead + 1)).astimezone(UTC)

    rows, chans, allprogs, seen = [], [], [], set()
    for league, lname in LEAGUES.items():
        teams = league_teams(league)
        for tid in sorted(teams, key=lambda x: short_name(x, teams[x])):
            if tid in seen:
                continue
            seen.add(tid)
            url = BASE.format(league=league) + f"/teams/{tid}/schedule"
            evs = parse_events(fetch(url + "?fixture=true")) + parse_events(fetch(url))
            gid = guide_id(tid, teams[tid])
            progs = build_team(evs, league, win_start, win_end, a.block_hours, now)
            games = sum(1 for p in progs if p[5])
            upcoming = sum(1 for e in evs if e["start"] > now and not e["completed"])
            chans.append((gid, short_name(tid, teams[tid]), lname, tid))
            allprogs += [(gid,) + p for p in progs]
            rows.append({"espn_id": tid, "guide_id": gid, "league": league, "name": short_name(tid, teams[tid]),
                         "known": tid in NAMES, "games_in_window": games, "upcoming_in_season": upcoming})

    ids = [c[0] for c in chans]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate guide ids; not writing")
    if not allprogs:
        raise SystemExit("no programmes; not writing")

    data = render(chans, allprogs, now)
    tmp = a.out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, a.out)
    with open(tmp, "wb") as f:
        f.write(gzip.compress(data, mtime=0))
    os.replace(tmp, a.out + ".gz")

    report = {"built_utc": now.isoformat(timespec="seconds"), "channels": len(chans), "programmes": len(allprogs),
              "bytes": len(data), "body_sha256": body_hash(data),
              "unknown_teams": [r for r in rows if not r["known"]],
              "missing_known_teams": sorted(set(NAMES) - seen),
              "teams_with_no_upcoming": [r["name"] for r in rows if r["upcoming_in_season"] == 0],
              "teams": rows}
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
    print(f"wrote {a.out}: {len(chans)} channels, {len(allprogs)} programmes, {len(data)} bytes; "
          f"unknown={len(report['unknown_teams'])} missing={len(report['missing_known_teams'])} "
          f"no_upcoming={len(report['teams_with_no_upcoming'])}", file=sys.stderr)


if __name__ == "__main__":
    main()
