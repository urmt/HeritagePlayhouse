#!/usr/bin/env python3
"""
Fetch the Substack RSS feed, tag each episode to a theater and inject the
resulting cards into the static pages between the EPISODES markers.

Also pulls the Substack archive API (every post, not just the 20 the feed
shows) to

  * download 640px episode cover art into assets/covers/ so cards show the
    real painted artwork instead of the SVG scene (SVG is the fallback when
    a cover cannot be downloaded), and
  * inject each theater's full long-form programme between the LIST markers
    (raw upload filenames and duplicate posts are excluded).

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
import urllib.parse
import urllib.request
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
FEED_URL = "https://heritageplayhouse.substack.com/feed"
ARCHIVE_URL = "https://heritageplayhouse.substack.com/api/v1/archive"
CACHE = ROOT / "data" / "feed-cache.xml"
ARCHIVE_CACHE = ROOT / "data" / "archive-cache.json"
TAGS = ROOT / "data" / "theater-tags.json"
COVERS = ROOT / "assets" / "covers"

ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"

# Substack intermittently 403s default library agents from cloud IPs; a
# browser-like header keeps the cron build alive.
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 "
              "HeritagePlayhouseBuild/1.0")

# Only the fields the site actually uses are cached, so data/archive-cache.json
# stays small (the raw API responses include full post bodies).
ARCHIVE_FIELDS = ("id", "title", "canonical_url", "cover_image",
                  "podcast_duration", "post_date", "slug")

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
def http_get(url: str, timeout: int = 45, accept: str = "*/*") -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_feed(path: Path | None) -> bytes:
    """Return feed bytes, preferring --feed, then a fresh fetch, then the cache."""
    if path is not None:
        return path.read_bytes()

    try:
        data = http_get(
            FEED_URL,
            accept="application/rss+xml, application/xml;q=0.9, */*;q=0.8")
        CACHE.write_bytes(data)
        return data
    except Exception as exc:                      # noqa: BLE001 - report and fall back
        if CACHE.exists():
            print(f"warning: feed fetch failed ({exc}); using cached {CACHE.name}",
                  file=sys.stderr)
            return CACHE.read_bytes()
        raise SystemExit(f"error: could not fetch {FEED_URL} and no cache exists: {exc}")


def load_archive() -> list[dict]:
    """Every post in the Substack archive (paginated), slimmed to site fields.

    Falls back to the committed cache when the API is unreachable so the build
    never fails on a network hiccup; returns [] when there is no cache at all.
    """
    posts: list[dict] = []
    cursor = ""
    try:
        for _ in range(10):                       # 50 posts == 3 pages today
            url = f"{ARCHIVE_URL}?sort=new&limit=20"
            if cursor:
                url += f"&cursor={urllib.parse.quote(cursor, safe='')}"
            payload = json.loads(http_get(url, timeout=45))
            batch = payload.get("posts") or []
            posts.extend(batch)
            cursor = payload.get("nextCursor") or ""
            if not cursor or not batch:
                break
        if not posts:
            raise RuntimeError("archive returned no posts")
        slim = [{k: p.get(k) for k in ARCHIVE_FIELDS} for p in posts]
        ARCHIVE_CACHE.write_text(json.dumps(slim, indent=1), encoding="utf-8")
        return slim
    except Exception as exc:                      # noqa: BLE001 - report and fall back
        if ARCHIVE_CACHE.exists():
            print(f"warning: archive fetch failed ({exc}); using cached "
                  f"{ARCHIVE_CACHE.name}", file=sys.stderr)
            return json.loads(ARCHIVE_CACHE.read_text(encoding="utf-8"))
        print(f"warning: archive fetch failed ({exc}); covers and the full "
              f"programme lists are skipped this run", file=sys.stderr)
        return []


def is_raw_upload(title: str) -> bool:
    """True for posts published as a bare file name (e.g. 'SH-047_...KARAOKE.')."""
    first = title.split("|")[0].strip()
    return bool(re.search(r"\.(mp3|mp4|m4a|wav)$", first, re.I) or "_" in first)


def ensure_cover(post: dict) -> str | None:
    """Download a 640px JPEG of the episode art; return its path, or None."""
    src = post.get("cover_image")
    if not src:
        return None
    COVERS.mkdir(parents=True, exist_ok=True)
    dest = COVERS / f"{post['id']}.jpg"
    if dest.exists() and dest.stat().st_size > 1000:
        return f"assets/covers/{dest.name}"
    # Substack's CDN resize proxy: 640px fill, ~118KB vs 2.4MB for the raw file.
    url = ("https://substackcdn.com/image/fetch/"
           f"w_640,h_640,c_fill,f_auto,q_auto:good/{src}")
    try:
        data = http_get(url, timeout=40)
        if len(data) < 1000:
            raise RuntimeError(f"response too small ({len(data)} bytes)")
        dest.write_bytes(data)
        return f"assets/covers/{dest.name}"
    except Exception as exc:                      # noqa: BLE001 - SVG scene instead
        print(f"warning: cover download failed for post {post.get('id')} ({exc})",
              file=sys.stderr)
        return None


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


def assign_theater(title: str, raw: str, rules: list, overrides: dict,
                   default: str | None) -> str | None:
    """Tag one episode. The raw title is matched too: cleaned titles like
    'The Empty House' only identify as Mystery via 'Sherlock Holmes' in the
    full 'Title | Sherlock Holmes | Full Cast Audio Play' string."""
    haystack = f"{title} {raw}".lower()
    theater = overrides.get(title.lower())
    if theater is None:
        for pattern, key in rules:
            if pattern.search(haystack):
                theater = key
                break
    return theater if theater is not None else default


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

        if is_raw_upload(raw_title):
            print(f"warning: raw upload in feed, skipped: {raw_title}", file=sys.stderr)
            continue

        title = clean_title(raw_title)
        theater = assign_theater(title, raw_title, rules, overrides, default)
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


def archive_programme(archive: list[dict], tags: dict) -> dict[str, list[dict]]:
    """The complete long-form programme per theater, from the archive API.

    The RSS feed only exposes the 20 most recent posts, so the full list has
    to come from the archive. Raw upload file names are dropped and duplicate
    titles keep the newest post.
    """
    if not archive:
        return {}
    rules = [(re.compile(r["pattern"], re.I), r["theater"]) for r in tags.get("rules", [])]
    overrides = {k.lower(): v for k, v in tags.get("overrides", {}).items()}
    default = tags.get("default_theater")

    by_theater: dict[str, list[dict]] = {}
    seen: set[str] = set()
    dropped = 0
    for post in archive:                          # archive order is newest first
        raw = (post.get("title") or "").strip()
        if not raw:
            continue
        if is_raw_upload(raw):
            dropped += 1
            continue
        title = clean_title(raw)
        if title.lower() in seen:
            continue
        seen.add(title.lower())

        theater = assign_theater(title, raw, rules, overrides, default)
        if theater is None:
            print(f"warning: archive post has no theater, skipped: {title}",
                  file=sys.stderr)
            continue

        date_label = ""
        try:
            date_label = datetime.strptime(
                (post.get("post_date") or "")[:10], "%Y-%m-%d").strftime("%b %-d, %Y")
        except ValueError:
            pass
        by_theater.setdefault(theater, []).append({
            "title": title,
            "link": post.get("canonical_url") or SUBSTACK,
            "date": (post.get("post_date") or "")[:10],
            "date_label": date_label,
            "duration": post.get("podcast_duration"),
        })

    if dropped:
        print(f"archive: dropped {dropped} raw upload(s)", file=sys.stderr)
    return by_theater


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
    # Real cover art when it downloaded; the SVG scene is the fallback.
    cover = ep.get("cover")
    art = (f'<img src="{html.escape(cover, quote=True)}" alt="" '
           f'width="640" height="640" loading="lazy">'
           if cover else scene(theater, square=True))

    return f"""      <article class="episode">
        <div class="art">{art}</div>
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


def fmt_duration(seconds) -> str:
    try:
        minutes = max(1, round(float(seconds) / 60))
    except (TypeError, ValueError):
        return ""
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} hr {rest} min" if rest else f"{hours} hr"


def programme(key: str, name: str, rows: list[dict]) -> str:
    """The theater's complete long-form episode list, injected between the
    LIST markers (directly above the footer). Empty region when there are
    no productions yet — the Opening Soon panel already says that."""
    if not rows:
        return ""

    items = []
    for i, ep in enumerate(rows, 1):
        link = html.escape(ep["link"], quote=True)
        title = html.escape(ep["title"])
        meta = " · ".join(x for x in (ep["date_label"],
                                      fmt_duration(ep["duration"])) if x)
        meta_html = f'\n          <span class="ep-meta">{html.escape(meta)}</span>' if meta else ""
        items.append(f"""      <li class="ep-row" data-date="{ep.get("date", "")}">
        <span class="ep-num" aria-hidden="true">{i:02d}</span>
        <div class="ep-info">
          <a class="ep-title" href="{link}" target="_blank" rel="noopener">{title}</a>{meta_html}
        </div>
        <a class="ep-open" href="{link}" target="_blank" rel="noopener">Audio Only<span class="sr-only"> &mdash; {title} on Substack</span></a>
      </li>""")

    count = len(rows)
    plural = "production" if count == 1 else "productions"
    return f"""  <section class="section" aria-labelledby="list-h">
    <div class="section-head">
      <h2 id="list-h">The Full Programme</h2>
      <p>All {count} long-form {plural} in the {name}. Shorts and trailers are
        not listed here &mdash; only the complete books and stories.</p>
      <div class="btn-row" style="justify-content:center">
        <a class="btn ghost" href="{SPOTIFY}" target="_blank" rel="noopener">Watch, Listen &amp; Read Along on Spotify</a>
      </div>
    </div>
    <div class="list-tools">
      <input type="search" id="list-q" class="list-search" placeholder="Search episodes&hellip;"
             aria-label="Search episodes" autocomplete="off">
      <label class="list-sort">Sort
        <select id="list-sort" aria-label="Sort the episode list">
          <option value="new">Newest first</option>
          <option value="old">Oldest first</option>
          <option value="az">A&ndash;Z</option>
          <option value="za">Z&ndash;A</option>
        </select>
      </label>
      <p class="list-count" id="list-count" aria-live="polite">{count} episodes</p>
    </div>
    <ol class="ep-list">
{chr(10).join(items)}
    </ol>
    <p class="list-empty" id="list-empty" hidden>No episodes match your search.</p>
{LIST_SCRIPT}
  </section>"""


# Plain (non-f) string: the JavaScript braces must not be eaten by an f-string.
LIST_SCRIPT = """
    <script>
    (function () {
      var list = document.querySelector(".ep-list");
      if (!list) return;
      var base = Array.prototype.slice.call(list.children);
      var q = document.getElementById("list-q");
      var sel = document.getElementById("list-sort");
      var out = document.getElementById("list-count");
      var empty = document.getElementById("list-empty");
      var pad = String(base.length).length;
      function titleOf(r) {
        var t = r.querySelector(".ep-title");
        return t ? t.textContent : r.textContent;
      }
      function apply() {
        var term = (q.value || "").trim().toLowerCase();
        var mode = sel.value;
        var vis = base.filter(function (r) {
          return !term || r.textContent.toLowerCase().indexOf(term) !== -1;
        });
        if (mode === "old") {
          vis.sort(function (a, b) {
            return (a.dataset.date || "") < (b.dataset.date || "") ? -1 : 1;
          });
        } else if (mode === "az") {
          vis.sort(function (a, b) { return titleOf(a).localeCompare(titleOf(b)); });
        } else if (mode === "za") {
          vis.sort(function (a, b) { return titleOf(b).localeCompare(titleOf(a)); });
        }
        var hidden = base.filter(function (r) { return vis.indexOf(r) === -1; });
        vis.concat(hidden).forEach(function (r, i) {
          if (i < vis.length) {
            r.hidden = false;
            r.querySelector(".ep-num").textContent =
              String(i + 1).padStart(pad, "0");
          } else {
            r.hidden = true;
          }
          list.appendChild(r);
        });
        out.textContent = vis.length === base.length
          ? base.length + " episodes"
          : vis.length + " of " + base.length + " episodes";
        empty.hidden = vis.length > 0;
      }
      q.addEventListener("input", apply);
      sel.addEventListener("change", apply);
    })();
    </script>"""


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

    # Episode artwork: match each feed item to its archive post, then download
    # the cover once (skipped when the file is already on disk).
    archive = load_archive()
    by_url = {(p.get("canonical_url") or "").rstrip("/"): p for p in archive}
    for ep in episodes:
        post = by_url.get(ep["link"].rstrip("/"))
        if post is not None:
            cover = ensure_cover(post)
            if cover:
                ep["cover"] = cover

    programme_by_theater = archive_programme(archive, tags)

    by_theater: dict[str, list[dict]] = {}
    for ep in episodes:
        by_theater.setdefault(ep["theater"], []).append(ep)

    landing_limit = args.limit or LANDING_LIMIT
    jobs = [("index.html", "EPISODES", "landing",
             block(episodes, landing_limit, "Full episode archive on Substack"))]
    for key, name in THEATERS.items():
        jobs.append((f"{key}-theater.html", "CATALOGUE", key,
                     catalogue(key, name, by_theater.get(key, []))))
        jobs.append((f"{key}-theater.html", "LIST", key,
                     programme(key, name, programme_by_theater.get(key, []))))

    ok = True
    for filename, prefix, key, content in jobs:
        page = ROOT / filename
        if not page.exists():
            print(f"skip {filename} (missing)", file=sys.stderr)
            ok = False
            continue
        if inject(page, prefix, key, content):
            if key == "landing":
                n = len(episodes)
            elif prefix == "LIST":
                n = len(programme_by_theater.get(key, []))
            else:
                n = len(by_theater.get(key, []))
            print(f"{filename}: {prefix} {n}")
        else:
            print(f"error: {filename} has no {prefix}:{key} marker",
                  file=sys.stderr)
            ok = False

    covered = sum(1 for ep in episodes if ep.get("cover"))
    print(f"total episodes: {len(episodes)} ({covered} with cover art)")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
