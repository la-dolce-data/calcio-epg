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
]

# France channels: xmltvfr id -> (guide id, names).
FRANCE = [
    ("beINSPORTS1.fr", "beIN_SPORTS_1_FR.custom", ["beIN SPORTS 1 (France)"]),
    ("beINSPORTS2.fr", "beIN_SPORTS_2_FR.custom", ["beIN SPORTS 2 (France)"]),
    ("beINSPORTS3.fr", "beIN_SPORTS_3_FR.custom", ["beIN SPORTS 3 (France)"]),
] + [(f"beINSPORTSMAX{n}.fr", f"beIN_SPORTS_MAX_{n}_FR.custom", [f"beIN SPORTS MAX {n} (France)"])
     for n in range(4, 11)]

# Other French channels copied as they are (no match titles): xmltvfr id -> (guide id, names, category).
# The guide id is xmltvfr's own id, so guide ids already set in TVLok keep working. Added Dec 4, 2026.
EXTRA = [
    ("BSmartTV.fr", "BSmartTV.fr", ["B Smart (France)", "B SMART"], "News"),
]
CATEGORY = {gid: cat for _, gid, _, cat in EXTRA}
CATEGORY.update({f[0]: f[5] for f in FILLERS})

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


def get(url, timeout=120):
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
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


def match_fixture(start, stop, title, sub, fixtures):
    """ESPN fixture this programme is the live airing of, or None."""
    if (stop - start) < timedelta(minutes=75) or NOT_LIVE.search(title):
        return None
    sides = split_sides(title, sub)
    if not sides:
        return None
    best, best_score = None, 0.0
    for fx in fixtures:
        lead = (fx["kickoff"] - start).total_seconds() / 60
        if not (-20 <= lead <= 40):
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


def build_channel(progs, feed_name, fixtures, keep_from, keep_to, lang):
    """Rewrite one channel's programmes; returns list of (start, stop, title, sub, desc, is_game, lang) and match count."""
    progs = sorted(p for p in progs if p[1] > keep_from and p[0] < keep_to and p[1] > p[0])
    out, games, last_stop = [], 0, None
    for start, stop, title, sub, desc in progs:
        if last_stop and start < last_stop:          # overlapping rows in the source: keep the first
            continue
        fx = match_fixture(start, stop, title, sub, fixtures_near(fixtures, start))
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


def copy_channel(progs, name, keep_from, keep_to):
    """Copy one channel's programmes as they are, trimmed to the window, overlaps dropped, in French."""
    out, last_stop = [], None
    for start, stop, title, sub, desc in sorted(p for p in progs if p[1] > keep_from and p[0] < keep_to and p[1] > p[0]):
        if last_stop and start < last_stop:
            continue
        out.append((start, stop, title or name, sub, desc, False, "fr"))
        last_stop = stop
    return out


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
    fprogs, ficons = parse_xmltv(fr_raw, {src for src, _, _ in FRANCE} | {src for src, _, _, _ in EXTRA})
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

    # Other French channels, copied as they are. A missing one is left out; it never stops the build.
    for src, gid, names, cat in EXTRA:
        built = copy_channel(fprogs.get(src, []), names[0], keep_from, keep_to)
        if not built:
            print(f"note: no programmes for {src}; left out", file=sys.stderr)
            continue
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

    if not allprogs:
        raise SystemExit("no programmes; not writing")
    data = render(chans, allprogs, now, "xmltvfr.fr (beIN SPORTS France), ESPN fixtures")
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
              "channels_detail": rows}
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
    print(f"wrote {a.out}: {len(chans)} channels, {len(allprogs)} programmes, {len(data)} bytes; "
          f"live games titled {report['live_games_titled']}", file=sys.stderr)


if __name__ == "__main__":
    main()
