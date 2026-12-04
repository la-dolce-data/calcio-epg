#!/usr/bin/env python3
"""XMLTV guide for beIN SPORTS channels, with correct times and match titles
that TVLok's Sports tab can pair with the game.

Why it exists (Dec 4, 2026): Montpellier vs Nantes (French Ligue 2) was live on
beIN SPORTS 5 (Middle East and North Africa feed), yet TVLok's Sports tab listed
no channel for it. The public beIN MENA guide writes Doha local time (UTC+3)
but labels it +0100, so every programme shows two hours late: at kickoff the
guide still had an Asian replay on. French guides have their own problem: the
title is only "Football : Ligue 2 BKT" and the teams sit in the sub-title.

What this builds
  * MENA feed: beIN SPORTS 1-9, MAX 1-6, XTRA 1-2, 1/2 ENGLISH, 1/2 FRENCH, 4K,
    NEWS and the free channel, from epgshare01's beIN file. Its Arabic-labelled
    channel set is used: the English-labelled copies repeat day one and drift
    a day late after it. The time error is measured on every run against ESPN
    kickoffs and removed (it was exactly two hours on Dec 4, 2026).
  * France feed: beIN SPORTS 1-3 and MAX 4-10 from xmltvfr.fr (times correct).
  * Match titles: a programme that is the live airing of a game ESPN lists
    (both teams named in it, starting 40 minutes before to 20 minutes after
    kickoff, at least 75 minutes long) is titled "<away> at <home>" with ESPN's
    team names, the same form as italy.xml. Every other programme keeps its own
    title, except that a French "Football : X" + "A / B" becomes "A vs B" so
    the teams are always in the title.

Guide ids look like beIN_SPORTS_5_MENA.custom and beIN_SPORTS_MAX_5_FR.custom.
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

MENA_URL = "https://epgshare01.online/epgshare01/epg_ripper_BEIN1.xml.gz"
FR_URL = "https://xmltvfr.fr/xmltv/xmltv.xml.gz"
ESPN_DAY = "https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={d}&limit=500"

# No channel icons on purpose: TVLok copies a guide's icon onto the matched channel,
# and these channels already carry the provider's own beIN logos.
ICON = None

# MENA channels: source channel id stem (before _AR.bein / _EN.bein) -> (guide id, names).
# Names are what IPTV lists tend to call them; the first is the main name.
MENA = [
    ("beIN_SPORTS1_DIGITAL_Mono", "beIN_SPORTS_1_MENA.custom", ["beIN SPORTS 1 HD (MENA)", "beIN SPORTS 1 HD AR"]),
    ("beIN_SPORTS2_DIGITAL_Mono", "beIN_SPORTS_2_MENA.custom", ["beIN SPORTS 2 HD (MENA)", "beIN SPORTS 2 HD AR"]),
    ("beIN_SPORTS3_DIGITAL_Mono", "beIN_SPORTS_3_MENA.custom", ["beIN SPORTS 3 HD (MENA)", "beIN SPORTS 3 HD AR"]),
    ("beIN_SPORTS4_DIGITAL_Mono", "beIN_SPORTS_4_MENA.custom", ["beIN SPORTS 4 HD (MENA)", "beIN SPORTS 4 HD AR"]),
    ("beIN_SPORTS5_DIGITAL_Mono", "beIN_SPORTS_5_MENA.custom", ["beIN SPORTS 5 HD (MENA)", "beIN SPORTS 5 HD AR"]),
    ("beIN_SPORTS6_DIGITAL_Mono-d-1", "beIN_SPORTS_6_MENA.custom", ["beIN SPORTS 6 HD (MENA)", "beIN SPORTS 6 HD AR"]),
    ("beIN_SPORTS7_DIGITAL_Mono", "beIN_SPORTS_7_MENA.custom", ["beIN SPORTS 7 HD (MENA)", "beIN SPORTS 7 HD AR"]),
    ("logos-_beINSPORTS8", "beIN_SPORTS_8_MENA.custom", ["beIN SPORTS 8 HD (MENA)", "beIN SPORTS 8 HD AR"]),
    ("logos-_beINSPORTS9", "beIN_SPORTS_9_MENA.custom", ["beIN SPORTS 9 HD (MENA)", "beIN SPORTS 9 HD AR"]),
    ("beIN_SPORTS_MAX1_DIGITAL_Mono", "beIN_SPORTS_MAX_1_MENA.custom", ["beIN SPORTS MAX 1 (MENA)"]),
    ("beIN_SPORTS_MAX2_DIGITAL_Mono", "beIN_SPORTS_MAX_2_MENA.custom", ["beIN SPORTS MAX 2 (MENA)"]),
    ("beIN_SPORTS_MAX3_DIGITAL_Mono", "beIN_SPORTS_MAX_3_MENA.custom", ["beIN SPORTS MAX 3 (MENA)"]),
    ("beIN_SPORTS_MAX4_DIGITAL_Mono", "beIN_SPORTS_MAX_4_MENA.custom", ["beIN SPORTS MAX 4 (MENA)"]),
    ("NEW_beIN-SPORTS-MAX-05", "beIN_SPORTS_MAX_5_MENA.custom", ["beIN SPORTS MAX 5 (MENA)"]),
    ("NEW_beIN-SPORTS-MAX-06", "beIN_SPORTS_MAX_6_MENA.custom", ["beIN SPORTS MAX 6 (MENA)"]),
    ("beIN_SPORTS_XTRA1_Digital_Mono", "beIN_SPORTS_XTRA_1_MENA.custom", ["beIN SPORTS XTRA 1 (MENA)"]),
    ("beIN_SPORTS_XTRA2_Digital_Mono", "beIN_SPORTS_XTRA_2_MENA.custom", ["beIN SPORTS XTRA 2 (MENA)"]),
    ("beIN_SPORTS1_ENGLISH_Digital_Mono", "beIN_SPORTS_1_ENGLISH_MENA.custom", ["beIN SPORTS 1 ENGLISH (MENA)"]),
    ("beIN_SPORTS2_ENGLISH_Digital_Mono", "beIN_SPORTS_2_ENGLISH_MENA.custom", ["beIN SPORTS 2 ENGLISH (MENA)"]),
    ("beIN_SPORTS1_FRENCH_Digital_Mono", "beIN_SPORTS_1_FRENCH_MENA.custom", ["beIN SPORTS 1 FRENCH (MENA)"]),
    ("beIN_SPORTS2_FRENCH_Digital_Mono", "beIN_SPORTS_2_FRENCH_MENA.custom", ["beIN SPORTS 2 FRENCH (MENA)"]),
    ("4k_DIGITAL_Mono", "beIN_SPORTS_4K_MENA.custom", ["beIN SPORTS 4K (MENA)"]),
    ("NEWS_DIGITAL_Mono", "beIN_SPORTS_NEWS_MENA.custom", ["beIN SPORTS NEWS (MENA)"]),
    ("bein_SPORTS_FTA_DIGITAL_Mono", "beIN_SPORTS_FTA_MENA.custom", ["beIN SPORTS (free to air, MENA)"]),
]
# Fallback stems when a channel has no Arabic-labelled copy in the source.
MENA_ALT = {"beIN_SPORTS6_DIGITAL_Mono-d-1": ["beIN_SPORTS66_DIGITAL_Mono-01"]}

# France channels: xmltvfr id -> (guide id, names).
FRANCE = [
    ("beINSPORTS1.fr", "beIN_SPORTS_1_FR.custom", ["beIN SPORTS 1 (France)"]),
    ("beINSPORTS2.fr", "beIN_SPORTS_2_FR.custom", ["beIN SPORTS 2 (France)"]),
    ("beINSPORTS3.fr", "beIN_SPORTS_3_FR.custom", ["beIN SPORTS 3 (France)"]),
] + [(f"beINSPORTSMAX{n}.fr", f"beIN_SPORTS_MAX_{n}_FR.custom", [f"beIN SPORTS MAX {n} (France)"])
     for n in range(4, 11)]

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
ARABIC = re.compile(r"[؀-ۿ]")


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


def measure_mena_shift(raw_progs, fixtures):
    """Whole-hour correction that lines the MENA listings up with ESPN kickoffs."""
    votes = {}
    for h in range(-4, 5):
        shift = timedelta(hours=h)
        n = 0
        for progs in raw_progs.values():
            for start, stop, title, sub, _ in progs:
                s = start + shift
                if match_fixture(s, stop + shift, title, sub, fixtures_near(fixtures, s)):
                    n += 1
        votes[h] = n
    best = max(votes, key=lambda h: (votes[h], -abs(h + 2)))
    return best, votes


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
        out.append('    <category lang="en">Sports</category>')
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
    ap.add_argument("--mena-file", help="local copy of the MENA source (testing)")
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

    # MENA
    mena_raw = open(a.mena_file, "rb").read() if a.mena_file else get(MENA_URL)
    if mena_raw[:2] == b"\x1f\x8b":
        mena_raw = gzip.decompress(mena_raw)
    stems = {}
    for stem, gid, names in MENA:
        stems[stem + "_AR.bein"] = stem
        for alt in MENA_ALT.get(stem, []):
            stems[alt + "_AR.bein"] = stem
            stems[alt + "_EN.bein"] = stem
        stems[stem + "_EN.bein"] = stem
    mprogs, _ = parse_xmltv(mena_raw, set(stems))
    by_stem = {}
    for src_id, progs in mprogs.items():
        stem = stems[src_id]
        # Arabic-labelled copy first; English-labelled only when the Arabic one is missing.
        if src_id.endswith("_AR.bein") and progs:
            by_stem[stem] = progs
        else:
            by_stem.setdefault(stem + "#fallback", []).extend(progs)
    for stem, _, _ in MENA:
        if stem not in by_stem and by_stem.get(stem + "#fallback"):
            by_stem[stem] = by_stem[stem + "#fallback"]
    by_stem = {k: v for k, v in by_stem.items() if not k.endswith("#fallback")}
    # English title for rows whose Arabic-labelled title is in Arabic script (same start, day one only).
    en_titles = {}
    for src_id, progs in mprogs.items():
        if src_id.endswith("_EN.bein"):
            for s, _, t, _, _ in progs:
                en_titles[(stems[src_id], s)] = t
    for stem, progs in by_stem.items():
        by_stem[stem] = [(s, e, en_titles.get((stem, s), t) if ARABIC.search(t) and not ARABIC.search(en_titles.get((stem, s), "x")) else t, sub, d)
                         for s, e, t, sub, d in progs]
    shift_h, votes = measure_mena_shift(by_stem, fixtures)
    if max(votes.values()) < 3:
        shift_h = -2  # no games to measure against (quiet week): use the error seen on Dec 4, 2026
    shift = timedelta(hours=shift_h)
    mena_count = sum(len(v) for v in by_stem.values())
    if mena_count < 300:
        raise SystemExit(f"MENA source has only {mena_count} programmes for the mapped channels; not writing")

    # France
    fr_raw = open(a.fr_file, "rb").read() if a.fr_file else get(FR_URL, timeout=300)
    if fr_raw[:2] == b"\x1f\x8b":
        fr_raw = gzip.decompress(fr_raw)
    fprogs, ficons = parse_xmltv(fr_raw, {src for src, _, _ in FRANCE})
    fr_count = sum(len(v) for v in fprogs.values())
    if fr_count < 300:
        raise SystemExit(f"France source has only {fr_count} programmes for beIN; not writing")

    chans, allprogs, rows = [], [], []
    for stem, gid, names in MENA:
        progs = [(s + shift, e + shift, t, sub, d) for s, e, t, sub, d in by_stem.get(stem, [])]
        built, games = build_channel(progs, names[0].replace(" (MENA)", ""), fixtures, keep_from, keep_to, "en")
        chans.append((gid, names, ICON))
        allprogs += [(gid,) + p for p in built]
        rows.append({"guide_id": gid, "feed": "MENA", "programmes": len(built), "live_games": games,
                     "last_stop": xt(max(p[1] for p in built)) if built else None})
    for src, gid, names in FRANCE:
        built, games = build_channel(fprogs.get(src, []), names[0].replace(" (France)", ""), fixtures, keep_from, keep_to, "fr")
        chans.append((gid, names, ICON))
        allprogs += [(gid,) + p for p in built]
        rows.append({"guide_id": gid, "feed": "France", "programmes": len(built), "live_games": games,
                     "last_stop": xt(max(p[1] for p in built)) if built else None})

    if not allprogs:
        raise SystemExit("no programmes; not writing")
    data = render(chans, allprogs, now, "epgshare01 beIN (MENA, times corrected), xmltvfr.fr (France), ESPN fixtures")
    tmp = a.out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, a.out)
    with open(tmp, "wb") as f:
        f.write(gzip.compress(data, mtime=0))
    os.replace(tmp, a.out + ".gz")

    report = {"built_utc": now.isoformat(timespec="seconds"), "channels": len(chans), "programmes": len(allprogs),
              "bytes": len(data), "body_sha256": body_hash(data), "espn_games": len(fixtures),
              "mena_shift_hours": shift_h, "mena_shift_votes": votes,
              "live_games_titled": sum(r["live_games"] for r in rows), "channels_detail": rows}
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
    print(f"wrote {a.out}: {len(chans)} channels, {len(allprogs)} programmes, {len(data)} bytes; "
          f"MENA shift {shift_h:+d} h (votes {votes}); live games titled {report['live_games_titled']}", file=sys.stderr)


if __name__ == "__main__":
    main()
