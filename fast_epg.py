#!/usr/bin/env python3
"""XMLTV guide for free streaming (FAST) channels whose own guide data is missing or wrong.

Each channel is built from one Gracenote station schedule (the public TV listings
grid behind tvlistings.gracenote.com), which returns about 14 days of airings with
descriptions. Pick the station whose airings match what the channel really shows.

Channels:
  * RiffTrax as carried on Amazon Prime Video. Gracenote station 185837
    ("RIFFT") matches Prime Video's own Live TV schedule minute for minute
    (checked Dec 4, 2026). Station 126941 ("RIFF") is the Samsung TV Plus feed,
    a different lineup, even though some listings attach it to Prime Video.

Standard library only (Python 3.9+). Exits non-zero and writes nothing if a
request fails or a channel comes back with too little schedule, so a hosted copy
is never replaced by a partial file.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape, quoteattr

UTC = timezone.utc
SSLGRID = "https://tvlistings.gracenote.com/api/sslgrid"
IMAGE = "https://dtil.tmsimg.com/assets/{thumb}.jpg?w=480&h=360"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36")
# Any valid lineup and postal code pair works; the station does not have to be in it.
ANCHOR = {"lineupId": "USA-NY31695-DEFAULT", "headendId": "NY31695", "postalCode": "13302"}
SPAN_HOURS = 336  # the grid accepts at most 14 days, starting on a UTC day boundary

CHANNELS = [
    {
        "id": "RiffTrax_PrimeVideo.custom",
        "station": "185837",
        "names": ["Amazon US: RiffTrax", "RiffTrax (Prime Video)"],
        "icon": "https://m.media-amazon.com/images/G/01/digital/video/Linear_Clean_Slate/rifftrax.png",
        "series": "RiffTrax",            # bare series title gets the episode title appended
        "categories": ["Comedy"],
        "min_hours_ahead": 72,            # refuse to publish less than 3 days ahead
    },
]


def nth_sunday(year, month, n):
    d = datetime(year, month, 1, tzinfo=UTC)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def fetch_station(station, day_start):
    y = day_start.year
    body = {
        **ANCHOR,
        "IsSSLinkNavigation": "true",
        "timespan": str(SPAN_HOURS),
        "timestamp": str(int(day_start.timestamp())),
        "prgsvcid": station,
        "countryCode": "USA",
        "device": "X",
        "userId": "-",
        "aid": "orbebb",
        "DSTUTCOffset": "-240",
        "STDUTCOffset": "-300",
        "DSTStart": nth_sunday(y, 3, 2).strftime("%Y-%m-%dT07:00Z"),
        "DSTEnd": nth_sunday(y, 11, 1).strftime("%Y-%m-%dT06:00Z"),
        "languagecode": "en-us",
    }
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(
                SSLGRID, data=json.dumps(body).encode(),
                headers={"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
                         "Referer": "https://tvlistings.gracenote.com/grid-affiliates.html?aid=orbebb"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read())
            if not isinstance(data, dict) or "error" in data:
                raise RuntimeError(f"unexpected reply: {str(data)[:120]}")
            return data
        except Exception as e:  # network hiccup or refusal: back off, then give up
            last = e
            time.sleep(3 + attempt * 5)
    raise RuntimeError(f"Gracenote fetch failed for station {station}: {last}")


def clean(text):
    return " ".join(str(text).split()) if text else ""


def airings(data, ch):
    out, seen = [], set()
    for items in data.values():
        for it in items or []:
            p = it.get("program") or {}
            try:
                s = datetime.fromtimestamp(int(it["startTime"]), UTC)
                t = datetime.fromtimestamp(int(it["endTime"]), UTC)
            except (KeyError, TypeError, ValueError):
                continue
            title = clean(p.get("title"))
            if not title or t <= s or s in seen:
                continue
            seen.add(s)
            ep = clean(p.get("episodeTitle"))
            if ep and title.lower() == ch["series"].lower():
                title = f"{title}: {ep}"
            tms = clean(p.get("tmsId") or p.get("id"))
            out.append({
                "start": s, "stop": t, "title": title,
                "desc": clean(p.get("shortDesc")),
                "year": clean(p.get("releaseYear")),
                "movie": tms.startswith("MV"),
                "thumb": clean(it.get("thumbnail")),
            })
    out.sort(key=lambda a: a["start"])
    # Trim overlaps so a player never sees two programmes at once.
    for a, b in zip(out, out[1:]):
        if a["stop"] > b["start"]:
            a["stop"] = b["start"]
    return [a for a in out if a["stop"] > a["start"]]


def xt(dt):
    return dt.strftime("%Y%m%d%H%M%S +0000")


def render(built, now):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<tv generator-info-name="fast-epg" source-info-name="Gracenote TV listings" date="{xt(now)}">']
    for ch, _ in built:
        out.append(f"  <channel id={quoteattr(ch['id'])}>")
        for n in ch["names"]:
            out.append(f'    <display-name lang="en">{escape(n)}</display-name>')
        out.append(f'    <icon src={quoteattr(ch["icon"])} />')
        out.append("  </channel>")
    for ch, progs in built:
        for a in progs:
            out.append(f'  <programme start="{xt(a["start"])}" stop="{xt(a["stop"])}" channel={quoteattr(ch["id"])}>')
            out.append(f'    <title lang="en">{escape(a["title"])}</title>')
            if a["desc"]:
                out.append(f'    <desc lang="en">{escape(a["desc"])}</desc>')
            if a["year"]:
                out.append(f'    <date>{escape(a["year"])}</date>')
            for c in ch["categories"] + (["Movie"] if a["movie"] else []):
                out.append(f'    <category lang="en">{escape(c)}</category>')
            if a["thumb"]:
                out.append(f'    <icon src={quoteattr(IMAGE.format(thumb=a["thumb"]))} />')
            out.append("  </programme>")
    out.append("</tv>")
    return ("\n".join(out) + "\n").encode("utf-8")


def body_hash(xml_bytes):
    """Hash of the guide without the <tv ... date=...> header line."""
    lines = xml_bytes.split(b"\n")
    return hashlib.sha256(b"\n".join(l for l in lines if not l.startswith(b"<tv "))).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="output path for the plain .xml; a .xml.gz is written next to it")
    ap.add_argument("--report", help="optional JSON status file")
    a = ap.parse_args()

    now = datetime.now(UTC)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    built, rows = [], []
    for ch in CHANNELS:
        progs = airings(fetch_station(ch["station"], day_start), ch)
        ahead = (progs[-1]["stop"] - now).total_seconds() / 3600 if progs else 0
        gaps = [f'{xt(x["stop"])} to {xt(y["start"])}' for x, y in zip(progs, progs[1:])
                if (y["start"] - x["stop"]) > timedelta(minutes=30)]
        if ahead < ch["min_hours_ahead"]:
            raise SystemExit(f"{ch['id']}: only {ahead:.0f} hours ahead; not writing")
        built.append((ch, progs))
        rows.append({"guide_id": ch["id"], "station": ch["station"], "programmes": len(progs),
                     "first_utc": progs[0]["start"].isoformat(), "last_utc": progs[-1]["stop"].isoformat(),
                     "hours_ahead": round(ahead), "gaps_over_30_min": gaps})

    data = render(built, now)
    tmp = a.out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, a.out)
    with open(tmp, "wb") as f:
        f.write(gzip.compress(data, mtime=0))
    os.replace(tmp, a.out + ".gz")

    report = {"built_utc": now.isoformat(timespec="seconds"), "bytes": len(data),
              "body_sha256": body_hash(data), "channels": rows}
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
    print(f"wrote {a.out}: {len(built)} channels, {sum(len(p) for _, p in built)} programmes, "
          f"{len(data)} bytes", file=sys.stderr)


if __name__ == "__main__":
    main()
