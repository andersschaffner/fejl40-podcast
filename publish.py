#!/usr/bin/env python3
"""Fejl 40-podcast: tilføj et afsnit og byg feed.xml og index.html.

Nyt afsnit:  python3 publish.py --mp3 fil.mp3 --title "..." --summary "..." --link URL --date 2026-12-15
             (--date er datoen, hvor blogindlægget blev udgivet)
Kun byg:     python3 publish.py
"""
import argparse, json, re, subprocess, sys
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text("utf-8"))
BASE = CFG["base_url"]
# Tæller downloads via OP3 (op3.dev). Tom "tracking_prefix" i config.json slår det fra.
PREFIX = CFG.get("tracking_prefix", "")
MEDIA = PREFIX + BASE.removeprefix("https://") if PREFIX else BASE


MONTHS = "januar februar marts april maj juni juli august september oktober november december".split()


def dansk_dato(iso):
    d = datetime.strptime(iso, "%Y-%m-%d")
    return f"{d.day}. {MONTHS[d.month - 1]} {d.year}"


def slugify(s):
    s = s.lower().replace("æ", "ae").replace("ø", "oe").replace("å", "aa").replace("ä", "ae").replace("ö", "oe")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60].strip("-")


def load():
    return [json.loads(p.read_text("utf-8")) for p in sorted((ROOT / "episodes").glob("*.json"))]


def add(a):
    try:
        dansk_dato(a.date)
    except ValueError:
        sys.exit("--date skal skrives som ÅÅÅÅ-MM-DD.")
    eps = load()
    slug = slugify(a.title)
    if any(e["link"] == a.link or e["slug"] == slug for e in eps):
        sys.exit("Afsnittet findes allerede. Intet er ændret.")
    n = max((e["number"] for e in eps), default=0) + 1
    name = f"{n:03d}-{slug}"
    out = ROOT / "audio" / f"{name}.mp3"
    out.parent.mkdir(exist_ok=True)
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a.mp3, "-vn", "-map_metadata", "-1",
                        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "1", "-b:a", "128k",
                        "-metadata", f"title={a.title}", "-metadata", f"artist={CFG['author']}",
                        "-metadata", f"album={CFG['title']}", str(out)], check=True)
        secs = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "csv=p=0", str(out)]))
    except subprocess.CalledProcessError:
        out.unlink(missing_ok=True)
        sys.exit("Lydfilen kunne ikke behandles. Intet er udgivet.")
    ep = {"number": n, "slug": slug, "title": a.title, "summary": a.summary, "link": a.link, "post_date": a.date,
          "file": f"audio/{out.name}", "bytes": out.stat().st_size, "seconds": round(secs),
          "guid": f"fejl40-{name}", "published": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (ROOT / "episodes" / f"{name}.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"Afsnit {n}: {a.title} ({ep['seconds'] // 60}:{ep['seconds'] % 60:02d})")


def notes(e):
    return (f"<p>{escape(e['summary'])}</p>"
            f"<p>Læs indlægget: <a href=\"{escape(e['link'])}\">{escape(e['link'])}</a></p>"
            f"<p>Oprindeligt udgivet {dansk_dato(e['post_date'])}.</p>"
            f"<p>Få Fejl 40 gratis i din indbakke: <a href=\"{CFG['blog_url']}\">{CFG['blog_url']}</a></p>"
            f"<p>Skrevet af {escape(CFG['author'])}. Oplæsningen er AI-genereret.</p>")


def build():
    eps = sorted(load(), key=lambda e: e["number"], reverse=True)
    x = escape
    items = "".join(f"""
    <item>
      <title>{x(e['title'])}</title>
      <link>{x(e['link'])}</link>
      <guid isPermaLink="false">{e['guid']}</guid>
      <pubDate>{format_datetime(datetime.fromisoformat(e['published']))}</pubDate>
      <description>{x(notes(e))}</description>
      <enclosure url="{MEDIA}{e['file']}" length="{e['bytes']}" type="audio/mpeg"/>
      <itunes:duration>{e['seconds']}</itunes:duration>
      <itunes:episode>{e['number']}</itunes:episode>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:explicit>false</itunes:explicit>
    </item>""" for e in eps)
    cats = "".join(f'\n    <itunes:category text="{x(c)}"/>' if not s else
                   f'\n    <itunes:category text="{x(c)}"><itunes:category text="{x(s)}"/></itunes:category>'
                   for c, s in CFG["categories"])
    owner = (f"\n    <itunes:owner><itunes:name>{x(CFG['author'])}</itunes:name>"
             f"<itunes:email>{x(CFG['owner_email'])}</itunes:email></itunes:owner>") if CFG["owner_email"] else ""
    (ROOT / "feed.xml").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{x(CFG['title'])}</title>
    <link>{BASE}</link>
    <atom:link href="{BASE}feed.xml" rel="self" type="application/rss+xml"/>
    <language>{CFG['language']}</language>
    <description>{x(CFG['description'])}</description>
    <itunes:author>{x(CFG['author'])}</itunes:author>{owner}
    <itunes:image href="{BASE}fejl40-logo.jpg"/>
    <itunes:type>episodic</itunes:type>
    <itunes:explicit>false</itunes:explicit>{cats}{items}
  </channel>
</rss>
""", "utf-8")
    lst = "".join(f"<article><h2>{x(e['title'])}</h2><p>{x(e['summary'])}</p>"
                  f"<p><small>Oprindeligt udgivet {dansk_dato(e['post_date'])}</small></p>"
                  f"<audio controls preload=\"none\" src=\"{e['file']}\"></audio>"
                  f"<p><a href=\"{x(e['link'])}\">Læs indlægget</a></p></article>" for e in eps) \
        or "<p>Første afsnit er på vej.</p>"
    (ROOT / "index.html").write_text(f"""<!doctype html>
<html lang="da"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{x(CFG['title'])} som podcast</title><link rel="icon" href="favicon.png"><link rel="alternate" type="application/rss+xml" href="feed.xml">
<style>body{{margin:0;background:#FDFDE4;color:#0B1440;font:18px/1.6 system-ui,sans-serif}}
main{{max-width:640px;margin:auto;padding:40px 20px}}a{{color:#0B5FC4}}h1{{position:absolute;clip-path:inset(50%)}}
h2{{font-size:22px;margin:0}}img{{width:320px;max-width:80%;display:block;margin:-24px auto 0}}audio{{width:100%}}
article{{margin-top:32px;padding-top:24px;border-top:2px solid #1E8FF0}}</style></head>
<body><main><img src="fejl40-logo.jpg" alt=""><h1>{x(CFG['title'])}</h1>
<p>{x(CFG['description'])}</p><p><a href="{CFG['blog_url']}">Bloggen</a> · <a href="feed.xml">RSS-feed</a></p>{lst}</main></body></html>
""", "utf-8")
    print(f"Feed bygget med {len(eps)} afsnit.")


p = argparse.ArgumentParser()
for f in ("mp3", "title", "summary", "link", "date"):
    p.add_argument("--" + f)
a = p.parse_args()
given = [a.mp3, a.title, a.summary, a.link, a.date]
if any(given):
    if not all(given):
        sys.exit("Et nyt afsnit kræver --mp3, --title, --summary, --link og --date.")
    add(a)
build()
