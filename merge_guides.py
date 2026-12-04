#!/usr/bin/env python3
"""Add the channels and programmes of one XMLTV file to another, in place.

Used by the scheduled build to carry the beIN SPORTS channels (bein.xml) inside
italy.xml, so players that already load italy.xml get them with no new guide
source. The Italian guide never depends on it: if the add-on file is missing or
broken, italy.xml is left exactly as italy_epg.py wrote it.

  python merge_guides.py --base build/italy.xml --add build/bein.xml --fallback bein.xml --report build/status.json

--fallback is the last published copy, used when this run's add-on build failed.
Channel ids already present in the base are never replaced. The report's
channels, programmes, bytes and body_sha256 are updated to match the merged file.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET


def body_hash(xml_bytes):
    """Hash of the guide without the <tv ... date=...> header line (same rule as italy_epg.py)."""
    lines = xml_bytes.split(b"\n")
    return hashlib.sha256(b"\n".join(l for l in lines if not l.startswith(b"<tv "))).hexdigest()


def blocks(xml_bytes):
    """Split a guide written one element per indented block into channel and programme blocks."""
    text = xml_bytes.decode("utf-8")
    chans, progs, cur, kind = [], [], [], None
    for line in text.split("\n"):
        if line.startswith("  <channel "):
            cur, kind = [line], "c"
        elif line.startswith("  <programme "):
            cur, kind = [line], "p"
        elif kind:
            cur.append(line)
            if line.startswith("  </channel>") or line.startswith("  </programme>"):
                (chans if kind == "c" else progs).append("\n".join(cur))
                cur, kind = [], None
    return chans, progs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--add", required=True)
    ap.add_argument("--fallback")
    ap.add_argument("--report")
    a = ap.parse_args()

    src = a.add if os.path.exists(a.add) else (a.fallback if a.fallback and os.path.exists(a.fallback) else None)
    if not src:
        print("merge: no add-on guide found; base left as is", file=sys.stderr)
        return
    base = open(a.base, "rb").read()
    add = open(src, "rb").read()
    ET.fromstring(add)  # refuses a broken add-on file before anything is written

    b_ch, b_pr = blocks(base)
    a_ch, a_pr = blocks(add)
    have = {ET.fromstring(c).get("id") for c in b_ch}
    a_ch = [c for c in a_ch if ET.fromstring(c).get("id") not in have]
    keep = {ET.fromstring(c).get("id") for c in a_ch}
    a_pr = [p for p in a_pr if ET.fromstring(p).get("channel") in keep]

    head = base.decode("utf-8").split("\n")[:2]          # <?xml ...?> and <tv ...>
    out = "\n".join(head + b_ch + a_ch + b_pr + a_pr + ["</tv>"]) + "\n"
    data = out.encode("utf-8")
    root = ET.fromstring(data)                          # the merged file must parse
    n_ch, n_pr = len(root.findall("channel")), len(root.findall("programme"))

    tmp = a.base + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, a.base)
    with open(tmp, "wb") as f:
        f.write(gzip.compress(data, mtime=0))
    os.replace(tmp, a.base + ".gz")

    if a.report and os.path.exists(a.report):
        rep = json.load(open(a.report, encoding="utf-8"))
        rep.update({"channels": n_ch, "programmes": n_pr, "bytes": len(data), "body_sha256": body_hash(data),
                    "included": {"file": os.path.basename(src), "from_this_run": src == a.add,
                                 "channels": len(a_ch), "programmes": len(a_pr)}})
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=1, ensure_ascii=False)
    print(f"merge: added {len(a_ch)} channels and {len(a_pr)} programmes from {src}; "
          f"{a.base} now {n_ch} channels, {n_pr} programmes, {len(data)} bytes", file=sys.stderr)


if __name__ == "__main__":
    main()
