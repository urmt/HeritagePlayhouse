#!/usr/bin/env python3
"""
Fetch the Substack RSS feed, tag each episode to a theater and inject the
resulting cards into the static pages between the EPISODES markers.

    python3 build.py [--feed PATH] [--limit N]

Runs in GitHub Actions on a ~6h schedule (the feed cannot be read from the
browser because of CORS). It is idempotent: re-running replaces whatever is
currently between the markers.

Requires only the Python standard library.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
FEED_URL = "https://heritageplayhouse.substack.com/feed"
CACHE = ROOT / "data" / "feed-cache.xml"
TAGS = ROOT / "data" / "theater-tags.json"

ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"

THEATERS = {
    "mystery": "Mystery Theater",
    "family": "Family Theater",
    "wisdom": "Wisdom Theater",
    "adventure": "Adventure Theater",
    "scifi": "SciFi Theater",
    "historical": "Historical Theater",
}

SPOTIFY = "https://open.spotify.com/show/2A19HsAGsNovNyLHvmzpLG"
SUBSTACK = "https://heritageplayhouse.substack.com/"

LANDING_LIMIT = 6
THEATER_LIMIT = 12


# --------------------------------------------------------------------- feed
def load_feed(path: Path | None) -> bytes:
    """Return feed bytes, preferring --feed, then a fresh fetch, then the cache."""
    if path is not None:
        return path.read_bytes()

    try:
        req = urllib.request.Request(
            FEED_URL,
            headers={
                # Substack intermittently 403s default library agents from
                # cloud IPs; a browser-like header keeps the cron build alive.
                "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                               "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 "
                               "HeritagePlayhouseBuild/1.0"),
                "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
            })
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        CACHE.write_bytes(data)
        return data
    except Exception as exc:                      # noqa: BLE001 - report and fall back
        if CACHE.exists():
            print(f"warning: feed fetch failed ({exc}); using cached {CACHE.name}",
                  file=sys.stderr)
            return CACHE.read_bytes()
        raise SystemExit(f"error: could not fetch {FEED_URL} and no cache exists: {exc}")


def strip_tags(text: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def clean_title(raw: str) -> str:
    """'The Empty House | Sherlock Holmes | Full Cast Audio Play' -> 'The Empty House'.

    Some feed items are raw upload filenames; turn those into readable titles.
    """
    title = raw.split("|")[0].strip()
    if re.search(r"\.(mp3|mp4|m4a|wav)$", title, re.I) or "_" in title:
        stem = re.sub(r"\.(mp3|mp4|m4a|wav)$", "", title, flags=re.I)
        stem = re.sub(r"^SH[-_]?\d+[-_]", "", stem, flags=re.I)
        stem = re.sub(r"[-_]KARAOKE$", "", stem, flags=re.I)
        title = re.sub(r"[-_]+", " ", stem).strip()
    return re.sub(r"\s{2,}", " ", title)


def parse_feed(data: bytes, tags: dict) -> list[dict]:
    root = ET.fromstring(data)
    rules = [(re.compile(r["pattern"], re.I), r["theater"]) for r in tags.get("rules", [])]
    overrides = {k.lower(): v for k, v in tags.get("overrides", {}).items()}
    default = tags.get("default_theater")

    episodes, seen, unmatched = [], set(), []
    for item in root.findall("./channel/item"):
        raw_title = (item.findtext("title") or "").strip()
        if not raw_title:
            continue
        link = (item.findtext("link") or "").strip()
        if not link or link in seen:
            continue
        seen.add(link)

        title = clean_title(raw_title)
        haystack = f"{title} {raw_title}".lower()

        theater = overrides.get(title.lower())
        if theater is None:
            for pattern, key in rules:
                if pattern.search(haystack):
                    theater = key
                    break
        if theater is None:
            theater = default
        if theater is None:
            unmatched.append(title)

        desc = strip_tags(item.findtext("description") or "")
        if len(desc) > 190:
            desc = desc[:187].rsplit(" ", 1)[0] + "…"
        # the feed repeats a brand tagline under most items — not worth a line
        if re.search(r"heritage playhouse", desc, re.I):
            desc = ""

        when = None
        raw_date = item.findtext("pubDate") or ""
        try:
            when = parsedate_to_datetime(raw_date)
        except (TypeError, ValueError):
            pass

        episodes.append({
            "title": title,
            "link": link,
            "theater": theater,
            "date": when,
            "date_label": when.strftime("%b %-d, %Y") if when else "",
            "desc": desc,
        })

    if unmatched:
        print("warning: no theater rule matched:", ", ".join(unmatched), file=sys.stderr)
    return episodes


# ---------------------------------------------------------------- rendering
def scene(theater: str, square: bool = False) -> str:
    par = ' preserveAspectRatio="xMidYMax meet"' if square else ""
    return (
        f'<div class="scene scene--{theater}" aria-hidden="true">'
        f'<span class="stars"></span>'
        f'<svg class="motif" viewBox="0 0 400 300"{par}>'
        f'<use href="#mot-{theater}"/></svg></div>'
    )


def card(ep: dict) -> str:
    title = html.escape(ep["title"])
    link = html.escape(ep["link"], quote=True)
    desc = html.escape(ep["desc"])
    theater = ep["theater"]
    meta = " · ".join(x for x in (ep["date_label"],
                                  THEATERS.get(theater, "")) if x)
    meta_html = f'<p class="meta">{html.escape(meta)}</p>' if meta else ""
    desc_html = f"\n          <p>{desc}</p>" if desc else ""

    return f"""      <article class="episode">
        <div class="art">{scene(theater, square=True)}</div>
        <div class="body">
          {meta_html}
          <h3><a href="{link}" target="_blank" rel="noopener">{title}</a></h3>{desc_html}
          <div class="links">
            <a href="{link}" target="_blank" rel="noopener">Open episode</a>
            <a href="{SPOTIFY}" target="_blank" rel="noopener">Spotify</a>
          </div>
        </div>
      </article>"""


def more_link(label: str) -> str:
    return (f'      <p class="episode-more" style="grid-column:1/-1;text-align:center">'
            f'<a class="btn ghost" href="{SUBSTACK}" target="_blank" rel="noopener">'
            f'{label}</a></p>')


def catalogue(key: str, name: str, episodes: list[dict]) -> str:
    """The whole theater section: a real episode list, or the Opening Soon panel."""
    if not episodes:
        return f"""  <section class="section">
    <div class="coming-soon">
      <span class="stamp">Opening Soon</span>
      <h2>The curtain is rising</h2>
      <p>The {name} is being cast, recorded and illustrated right now. Subscribe and you will be
        told the moment the first production opens.</p>
      <div class="btn-row" style="justify-content:center">
        <a class="btn solid" href="{SUBSTACK}" target="_blank" rel="noopener">Subscribe for the premiere</a>
      </div>
    </div>
  </section>"""

    return f"""  <section class="section" aria-labelledby="cat-h">
    <div class="section-head">
      <h2 id="cat-h">Now Playing</h2>
      <p>Productions currently on stage in the {name}.</p>
    </div>
    <div class="episode-grid">
{block(episodes, THEATER_LIMIT, "All episodes on Substack")}
    </div>
  </section>"""


def block(episodes: list[dict], limit: int, more: str) -> str:
    if not episodes:
        return ('      <p style="grid-column:1/-1;text-align:center;'
                'color:var(--cream-dim)">New productions appear here automatically.</p>')
    shown = episodes[:limit]
    lines = [card(e) for e in shown]
    if len(episodes) > limit:
        lines.append(more_link(more))
    return "\n".join(lines)


def inject(page: Path, prefix: str, key: str, content: str) -> bool:
    """Replace the inner HTML of <!-- prefix:key --> ... <!-- /prefix:key -->."""
    text = page.read_text(encoding="utf-8")
    open_m, close_m = f"<!-- {prefix}:{key} -->", f"<!-- /{prefix}:{key} -->"
    if open_m not in text or close_m not in text:
        return False
    head, rest = text.split(open_m, 1)
    _, tail = rest.split(close_m, 1)
    page.write_text(head + open_m + "\n" + content + "\n" + close_m + tail,
                    encoding="utf-8")
    return True


# ----------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--feed", type=Path, help="read a local feed file instead of fetching")
    ap.add_argument("--limit", type=int, help="override the landing page card limit")
    args = ap.parse_args()

    tags = json.loads(TAGS.read_text(encoding="utf-8"))
    episodes = parse_feed(load_feed(args.feed), tags)
    if not episodes:
        raise SystemExit("error: feed parsed but contained no episodes")

    by_theater: dict[str, list[dict]] = {}
    for ep in episodes:
        by_theater.setdefault(ep["theater"], []).append(ep)

    landing_limit = args.limit or LANDING_LIMIT
    jobs = [("index.html", "EPISODES", "landing",
             block(episodes, landing_limit, "Full episode archive on Substack"))]
    for key, name in THEATERS.items():
        jobs.append((f"{key}-theater.html", "CATALOGUE", key,
                     catalogue(key, name, by_theater.get(key, []))))

    ok = True
    for filename, prefix, key, content in jobs:
        page = ROOT / filename
        if not page.exists():
            print(f"skip {filename} (missing)", file=sys.stderr)
            ok = False
            continue
        if inject(page, prefix, key, content):
            n = len(episodes) if key == "landing" else len(by_theater.get(key, []))
            print(f"{filename}: {n} episode(s)")
        else:
            print(f"error: {filename} has no {prefix}:{key} marker",
                  file=sys.stderr)
            ok = False

    print(f"total episodes: {len(episodes)}")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
