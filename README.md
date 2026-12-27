# Heritage Playhouse — Full Cast Audio Plays

Static eight-page website: a landing page, six theater sub-pages and an
About / Contact page. No framework, no client-side data fetching — the pages
are plain HTML with one stylesheet.

## Pages

| File | Page |
| --- | --- |
| `index.html` | Landing: hero, featured "Meet the Cast" Short, the six theaters, latest episodes |
| `mystery-theater.html` | Mystery Theater |
| `family-theater.html` | Family Theater |
| `wisdom-theater.html` | Wisdom Theater |
| `adventure-theater.html` | Adventure Theater |
| `scifi-theater.html` | SciFi Theater |
| `historical-theater.html` | Historical Theater |
| `about-contact.html` | Production process + contact form |

## How episode listings work

The Substack RSS feed cannot be read from the browser (CORS), so listings are
baked into the HTML at build time.

```
Substack RSS ──▶ build.py ──▶ data/theater-tags.json (manual rules)
                  │
                  └─▶ rewrites the HTML between marker comments
```

- `<!-- EPISODES:landing -->` on `index.html`
- `<!-- CATALOGUE:<theater> -->` on each theater page — `build.py` decides
  whether that section is a real episode list or the "Opening Soon" panel, so
  a theater flips over automatically when its first production is published.

Run it locally:

```bash
python3 build.py                 # fetches the feed
python3 build.py --feed feed.xml # or use a local copy
```

It is idempotent — re-running just replaces what is between the markers.

Tagging lives in `data/theater-tags.json`: an `overrides` map for exact
titles, then ordered regex `rules`. Anything unmatched still appears on the
landing page and is reported as a warning.

## Regenerating the pages

`tools/generate_pages.py` owns the page shell (nav, footer, hero, motifs).
It refuses to overwrite a page that already has injected episodes unless you
pass `--force`:

```bash
python3 tools/generate_pages.py --force
python3 build.py
```

## Previewing locally

Do **not** open `index.html` by double-clicking it — under `file://` YouTube
shows *"Video player configuration error (Error 153)"* because the page has no
real origin. Serve the folder over HTTP instead:

```bash
python3 -m http.server 8000
# open http://localhost:8000/
```

On GitHub Pages (real `https://` origin) the embed works normally.

## Deploying

GitHub Pages via `.github/workflows/deploy.yml`, which runs on every push and
on a schedule every 6 hours so new episodes appear without a manual rebuild.

1. Push this directory to a GitHub repository.
2. **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. The site publishes to `https://<user>.github.io/<repo>/` (or a custom
   domain, if you add one later).

## Contact form

The form posts to [Basin](https://usebasin.com) — a form backend with a free
tier, no server needed. It is already wired to this project's form:

- **Endpoint:** `https://usebasin.com/f/fd0e74d03217` (HTML Form Backend;
  submissions land in the Form Studio form's Basin inbox)
- **Fields:** `full_name`, `email`, `message`, plus hidden `_subject` and `_next`
- **Redirect:** `_next` sends the visitor back to
  `https://urmt.github.io/HeritagePlayhouse/about-contact.html#sent`, which
  reveals the "Thank you" note (pure CSS — `.form-thanks:target`).

If you ever recreate the form, update the `action` and `_next` values in
`tools/generate_pages.py`, then regenerate:

```bash
python3 tools/generate_pages.py --force
python3 build.py
```

## Artwork

Theater artwork is CSS/SVG scene art generated from the motifs in
`tools/generate_pages.py` — a silhouette over a per-theater sky gradient.
To swap in real key art later, drop the image in `assets/` and replace the
`.scene` block in the card/hero with an `<img>`.

The logo is the supplied JPEG, cropped and alpha-keyed into `assets/mark.png`
(nav), `assets/lockup.png` (footer) and `assets/favicon.png`.
