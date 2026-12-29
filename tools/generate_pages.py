#!/usr/bin/env python3
"""
Generate the Heritage Playhouse static pages.

Run once to (re)create index.html, the six theater pages and about-contact.html.
Episode listings are injected separately by build.py between the
<!-- EPISODES:xxx --> markers, so re-running this would wipe them --
it therefore refuses to overwrite a file that already contains injected
episodes unless --force is given.

    python3 tools/generate_pages.py [--force]
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- motifs
# Silhouette artwork for the six theaters. One <symbol> per theater,
# emitted as a hidden sprite on every page and referenced with <use href="#id">.
# Everything inherits fill/stroke from .scene .motif in styles.css.

MOTIFS = {
    # The theater-hero box is wide and short, so `slice` crops the top of the
    # viewBox down to roughly y=175 on a typical screen. Every motif therefore
    # keeps its silhouette inside y>=178, and neighbouring shapes keep a gap so
    # they do not merge into one flat blob.
    "mystery": """
  <symbol id="mot-mystery" viewBox="0 0 400 300">
    <rect x="0"   y="238" width="70" height="62"/>
    <rect x="14"  y="222" width="10" height="16"/>
    <rect x="70"  y="250" width="58" height="50"/>
    <rect x="128" y="228" width="58" height="72"/>
    <rect x="140" y="212" width="9"  height="16"/>
    <rect x="240" y="244" width="60" height="56"/>
    <rect x="300" y="220" width="60" height="80"/>
    <rect x="314" y="204" width="9"  height="16"/>
    <rect x="360" y="252" width="40" height="48"/>
    <rect x="211" y="200" width="6"  height="100"/>
    <rect x="195" y="204" width="38" height="5"/>
    <path d="M199 204h34l-6-30h-22Z"/>
    <rect x="213" y="168" width="4"  height="6"/>
  </symbol>""",

    "family": """
  <symbol id="mot-family" viewBox="0 0 400 300">
    <ellipse cx="200" cy="336" rx="258" ry="58"/>
    <rect x="192" y="244" width="16" height="56"/>
    <circle cx="200" cy="216" r="44"/>
    <circle cx="154" cy="234" r="32"/>
    <circle cx="246" cy="234" r="32"/>
    <ellipse cx="322" cy="196" rx="15" ry="19"/>
    <path d="M322 213l5 7h-10Z"/>
    <rect x="321" y="219" width="2" height="38"/>
    <ellipse cx="366" cy="238" rx="12" ry="15"/>
    <path d="M366 251l4 6h-8Z"/>
    <rect x="365" y="256" width="2" height="32"/>
    <ellipse cx="288" cy="250" rx="10" ry="13"/>
    <path d="M288 261l4 5h-8Z"/>
    <rect x="287" y="265" width="2" height="22"/>
  </symbol>""",

    "wisdom": """
  <symbol id="mot-wisdom" viewBox="0 0 400 300">
    <rect x="48" y="212" width="26" height="88"/>
    <path d="M61 180c12 12 12 22 0 32-12-10-12-20 0-32Z"/>
    <rect x="34" y="290" width="54" height="12"/>
    <path d="M110 232Q155 226 198 258V300h-88Z"/>
    <path d="M290 232Q245 226 202 258V300h88Z"/>
    <rect x="196" y="256" width="8" height="44"/>
  </symbol>""",

    "adventure": """
  <symbol id="mot-adventure" viewBox="0 0 400 300">
    <rect x="168" y="180" width="7" height="70"/>
    <rect x="248" y="180" width="7" height="70"/>
    <path d="M172 180l42 9-42 9Z"/>
    <path d="M179 198h65v50h-65Z"/>
    <path d="M164 206l-44 16v38l44-10Z"/>
    <path d="M259 202l44 18v38l-44-12Z"/>
    <path d="M104 246h192l-30 40H134Z"/>
    <path d="M0 284q40-10 80 0t80 0 80 0 80 0 80 0v16H0Z"/>
  </symbol>""",

    "scifi": """
  <symbol id="mot-scifi" viewBox="0 0 400 300">
    <circle cx="336" cy="196" r="24"/>
    <ellipse cx="336" cy="196" rx="54" ry="12" fill="none" stroke-width="5"/>
    <path d="M0 300v-50h30v-34h26v34h32v-4h36v6h32v-32h28v30h32v-56h30v56h36v-26h28v26h32v-18h30v18h28v50H400Z"/>
    <path d="M122 178c24 40 26 66 26 88H96c0-22 2-48 26-88Z"/>
    <path d="M96 244l-18 40 34-16Z"/>
    <path d="M148 244l18 40-34-16Z"/>
  </symbol>""",

    "historical": """
  <symbol id="mot-historical" viewBox="0 0 400 300">
    <ellipse cx="200" cy="330" rx="258" ry="54"/>
    <path d="M84 216L200 178l116 38Z"/>
    <rect x="80"  y="216" width="240" height="14"/>
    <rect x="95"  y="234" width="20" height="56"/>
    <rect x="133" y="234" width="20" height="56"/>
    <rect x="171" y="234" width="20" height="56"/>
    <rect x="209" y="234" width="20" height="56"/>
    <rect x="247" y="234" width="20" height="56"/>
    <rect x="285" y="234" width="20" height="56"/>
    <rect x="74"  y="290" width="252" height="10"/>
  </symbol>""",
}

# ---------------------------------------------------------------- data
THEATERS = [
    ("mystery",    "Mystery Theater",    "mystery-theater.html",    True),
    ("family",     "Family Theater",     "family-theater.html",     False),
    ("wisdom",     "Wisdom Theater",     "wisdom-theater.html",     True),
    ("adventure",  "Adventure Theater",  "adventure-theater.html",  False),
    ("scifi",      "SciFi Theater",      "scifi-theater.html",      False),
    ("historical", "Historical Theater", "historical-theater.html", False),
]

BLURBS = {
    "mystery":    "Detectives, locked rooms and clues left in the fog.",
    "family":     "Stories the whole household can gather round and share.",
    "wisdom":     "Parable, philosophy and the questions that outlast us.",
    "adventure":  "Voyages, expeditions and narrow escapes from peril.",
    "scifi":      "Distant futures, far frontiers and impossible machines.",
    "historical": "Empires, eras and the lives that shaped the world.",
}

# Theaters with real painted artwork. Each entry has two crops:
#   "hero" — full artwork for the theater page's framed-poster hero
#            (the art carries its own title, so the page <h1> goes sr-only);
#   "card" — 16:9 scene band for the landing-page card, cropped below any
#            baked-in title (the card's label bar names the theater).
# To give a theater real art: drop both files in assets/ and add one entry.
POSTERS = {
    "family": {
        "hero": ("assets/family-theater.jpg", 1000, 1007,
                 "Family Theater artwork: three generations gathered around a table by "
                 "the fireplace, framed by red stage curtains."),
        "card": ("assets/family-card.jpg", 948, 533, ""),
    },
    "mystery": {
        "hero": ("assets/mystery-theater.jpg", 1000, 1000,
                 "Mystery Theater artwork: a lantern-bearing detective studies footprints "
                 "on a foggy cobblestone street as a horse-drawn carriage waits, framed by "
                 "red stage curtains."),
        "card": ("assets/mystery-card.jpg", 948, 533, ""),
    },
    "wisdom": {
        "hero": ("assets/wisdom-theater.jpg", 1000, 1000,
                 "Wisdom Theater artwork: a robed philosopher teaches a student over an "
                 "open book, with an owl and the Parthenon at sunset, framed by red stage "
                 "curtains."),
        "card": ("assets/wisdom-card.jpg", 948, 533, ""),
    },
    "adventure": {
        "hero": ("assets/adventure-theater.jpg", 1000, 1000,
                 "Adventure Theater artwork: an explorer reads by a campfire beside a "
                 "treasure chest in jungle temple ruins, with a sailing ship beyond, "
                 "framed by red stage curtains."),
        "card": ("assets/adventure-card.jpg", 948, 534, ""),
    },
    "scifi": {
        "hero": ("assets/scifi-theater.jpg", 1000, 1000,
                 "SciFi Theater artwork: two astronauts with a chrome rocket look out over "
                 "an alien world of ringed planets and a domed city, framed by red stage "
                 "curtains."),
        "card": ("assets/scifi-card.jpg", 948, 533, ""),
    },
    "historical": {
        "hero": ("assets/historical-theater.jpg", 1000, 1000,
                 "Historical Theater artwork: a queen and an armored king study a map "
                 "among courtiers on a castle balcony at sunset, framed by red stage "
                 "curtains."),
        "card": ("assets/historical-card.jpg", 948, 533, ""),
    },
}

SPOTIFY = "https://open.spotify.com/show/2A19HsAGsNovNyLHvmzpLG"
YOUTUBE = "https://www.youtube.com/@HeritagePlayhouseFullCast"
SUBSTACK = "https://heritageplayhouse.substack.com/"
FACEBOOK = "https://www.facebook.com/heritageplayhousefullcast"
INSTAGRAM = "https://www.instagram.com/heritageplayhousefullcast"

SPRITE = ('<svg class="sprite" aria-hidden="true" focusable="false" width="0" height="0" '
          'style="position:absolute;overflow:hidden">'
          + "".join(MOTIFS.values())
          + "</svg>")


def nav(active: str) -> str:
    items = []
    for key, name, href, _ in THEATERS:
        cur = ' aria-current="page"' if key == active else ""
        items.append(f'<li><a href="{href}"{cur}>{name.split()[0]}</a></li>')
    about_cur = ' aria-current="page"' if active == "about" else ""
    items.append(f'<li><a href="about-contact.html"{about_cur}>About</a></li>')
    return f"""  <nav class="site-nav">
    <a class="brand" href="index.html">
      <img src="assets/mark.png" alt="Heritage Playhouse">
      <span class="brand-text">Heritage Playhouse<small>Full Cast Audio Plays</small></span>
    </a>
    <ul class="nav-links">
{chr(10).join('      ' + i for i in items)}
    </ul>
  </nav>"""


def footer() -> str:
    links = "\n".join(
        f'          <li><a href="{href}">{name}</a></li>' for _, name, href, _ in THEATERS)
    return f"""  <footer class="site-footer">
    <div class="footer-inner">
      <div class="footer-brand">
        <img src="assets/lockup.png" alt="Heritage Playhouse">
        <p>Full-cast audio plays adapted from public-domain literature, with karaoke-style
          read-along text and story-matched imagery.</p>
      </div>
      <div>
        <h4>Theaters</h4>
        <ul>
{links}
        </ul>
      </div>
      <div>
        <h4>Listen &amp; Follow</h4>
        <ul>
          <li><a href="{SUBSTACK}" target="_blank" rel="noopener">Substack</a></li>
          <li><a href="{SPOTIFY}" target="_blank" rel="noopener">Spotify</a></li>
          <li><a href="{YOUTUBE}" target="_blank" rel="noopener">YouTube</a></li>
          <li><a href="{FACEBOOK}" target="_blank" rel="noopener">Facebook</a></li>
          <li><a href="{INSTAGRAM}" target="_blank" rel="noopener">Instagram</a></li>
          <li><a href="about-contact.html">About &amp; Contact</a></li>
        </ul>
      </div>
    </div>
    <p class="copyright">&copy; 2026 Heritage Playhouse &middot; Full Cast Audio Plays</p>
  </footer>"""


def scene(key: str) -> str:
    return (f'<div class="scene scene--{key}" aria-hidden="true">'
            f'<span class="stars"></span>'
            f'<svg class="motif" viewBox="0 0 400 300" preserveAspectRatio="xMidYMax slice">'
            f'<use href="#mot-{key}"/></svg></div>')


def page(title: str, desc: str, active: str, body: str, canonical: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="https://urmt.github.io/HeritagePlayhouse/assets/logo.jpeg">
<meta name="theme-color" content="#12151C">
<link rel="icon" type="image/png" href="assets/favicon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@400;600;700;900&family=Cormorant+Garamond:ital,wght@0,400;0,600;1,400&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/styles.css">
</head>
<body>
{SPRITE}
<div class="stage-frame" aria-hidden="true">
  <div class="valance"></div>
  <div class="drape left"></div>
  <div class="drape right"></div>
  <div class="column left"></div>
  <div class="column right"></div>
  <div class="rule"></div>
</div>

<div class="page">
{nav(active)}

{body}

{footer()}
</div>
</body>
</html>
"""


# ---------------------------------------------------------------- landing
def theater_cards() -> str:
    out = []
    for key, name, href, now in THEATERS:
        status = "Now Playing" if now else "Opening Soon"
        if key in POSTERS:
            src, w, h, alt = POSTERS[key]["card"]
            art = (f'<div class="scene scene--photo">'
                   f'<img src="{src}" width="{w}" height="{h}" alt="{alt}" '
                   f'loading="lazy"></div>')
        else:
            art = scene(key)
        out.append(f"""      <a class="theater-card" href="{href}">
        {art}
        <div class="label"><h3>{name}</h3><span>{status}</span></div>
      </a>""")
    return "\n\n".join(out)


def build_index() -> str:
    body = f"""  <header class="hero">
    <p class="kicker">Production Company</p>
    <h1>Heritage Playhouse</h1>
    <p class="sub">Full Cast Audio Plays</p>
    <div class="flourish"><span></span></div>
    <p class="tag">Timeless literature brought to life &mdash; full-cast audio, karaoke-style
      read-along text, and imagery that moves with the story.</p>
    <div class="btn-row" style="justify-content:center">
      <a class="btn solid" href="{SUBSTACK}" target="_blank" rel="noopener">Subscribe on Substack</a>
      <a class="btn" href="{SPOTIFY}" target="_blank" rel="noopener">Listen on Spotify</a>
    </div>
  </header>

  <section class="featured" aria-labelledby="featured-h">
    <div class="frame">
      <img src="assets/featured-classic-books.jpg" width="1000" height="1000" loading="lazy"
        alt="Classic Book Theater artwork: an open book glowing beneath a spotlight on stage, with a castle and a lone reader, framed by red stage curtains.">
    </div>
    <p class="eyebrow">Featured artwork</p>
    <h2 id="featured-h" class="sr-only">Classic Book Theater</h2>
    <p class="caption">Classic books. New voices. Cinematic storytelling.</p>
  </section>

  <section class="showcase" aria-labelledby="example-h">
    <div class="screen">
      <iframe src="https://www.youtube.com/embed/xTj4mDA4yh8"
        title="The Final Problem &mdash; Meet the Cast | Heritage Playhouse"
        loading="lazy"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
        allowfullscreen></iframe>
      <p class="caption">The Final Problem &middot; Meet the Cast</p>
    </div>
    <div class="copy">
      <p class="eyebrow">Hear the voices</p>
      <h2 id="example-h">Every character. Every voice. One stage.</h2>
      <p>Sherlock, Watson and Moriarty are each played by a distinct voice &mdash; no single
        narrator reading everything. Press play and hear the difference a full cast makes, then
        follow the read-along text as the story unfolds.</p>
      <p>Every production runs from public-domain literature, adapted, cast, recorded and
        illustrated through our own production process.</p>
      <div class="btn-row">
        <a class="btn" href="{YOUTUBE}" target="_blank" rel="noopener">More on YouTube</a>
        <a class="btn ghost" href="about-contact.html">How it's made</a>
      </div>
    </div>
  </section>

  <section class="section" aria-labelledby="theaters-h">
    <div class="section-head">
      <h2 id="theaters-h">The Six Theaters</h2>
      <p>Every play takes the stage it belongs to. Choose a theater and take your seat.</p>
    </div>
    <div class="theater-grid">

{theater_cards()}

    </div>
  </section>

  <section class="section" aria-labelledby="latest-h">
    <div class="section-head">
      <h2 id="latest-h">Latest From the Stage</h2>
      <p>Fresh productions, added as they premiere.</p>
    </div>
    <div class="episode-grid">
      <!-- EPISODES:landing -->
      <p style="grid-column:1/-1;text-align:center;color:var(--cream-dim)">
        New productions appear here automatically.
      </p>
      <!-- /EPISODES:landing -->
    </div>
  </section>

  <section class="cta-band">
    <h2>Take Your Seat</h2>
    <p>Subscribe for new productions, or follow wherever you already listen.</p>
    <div class="btn-row">
      <a class="btn solid" href="{SUBSTACK}" target="_blank" rel="noopener">Subscribe on Substack</a>
      <a class="btn" href="{SPOTIFY}" target="_blank" rel="noopener">Listen on Spotify</a>
      <a class="btn ghost" href="{YOUTUBE}" target="_blank" rel="noopener">Follow on YouTube</a>
    </div>
  </section>"""
    return page(
        "Heritage Playhouse — Full Cast Audio Plays",
        "Heritage Playhouse brings timeless literature to life through immersive full-cast audio "
        "plays with karaoke-style read-along text and story-matched imagery.",
        "index", body, "https://urmt.github.io/HeritagePlayhouse/")


# ---------------------------------------------------------------- theater pages
def build_theater(key: str, name: str, href: str, now: bool) -> str:
    status = "Now Playing" if now else "Opening Soon"
    heading = f"{name}"

    if now:
        catalogue = f"""  <section class="section" aria-labelledby="cat-h">
    <div class="section-head">
      <h2 id="cat-h">Now Playing</h2>
      <p>Productions currently on stage in the {name}.</p>
    </div>
    <div class="episode-grid">
      <!-- EPISODES:{key} -->
      <p style="grid-column:1/-1;text-align:center;color:var(--cream-dim)">
        New productions appear here automatically.
      </p>
      <!-- /EPISODES:{key} -->
    </div>
  </section>"""
    else:
        catalogue = f"""  <section class="section">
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

    # build.py owns this region: it rewrites the section to match whatever the
    # Substack feed currently holds, so an "Opening Soon" theater flips to a
    # real episode list the moment its first production is published.
    catalogue = (f"  <!-- CATALOGUE:{key} -->\n{catalogue}\n"
                 f"  <!-- /CATALOGUE:{key} -->")

    if key in POSTERS:
        src, w, h, alt = POSTERS[key]["hero"]
        hero = f"""  <section class="theater-hero poster-hero">
    <div class="hero-inner">
      <p class="presents">Heritage Playhouse Presents</p>
      <h1 class="sr-only">{heading}</h1>
      <div class="frame">
        <img src="{src}" width="{w}" height="{h}" alt="{alt}">
      </div>
      <p class="blurb">{BLURBS[key]}</p>
      <div class="btn-row" style="justify-content:center">
        <a class="btn solid" href="{SUBSTACK}" target="_blank" rel="noopener">Subscribe on Substack</a>
        <a class="btn" href="{SPOTIFY}" target="_blank" rel="noopener">Listen on Spotify</a>
      </div>
    </div>
  </section>"""
    else:
        hero = f"""  <section class="theater-hero">
    {scene(key)}
    <div class="veil"></div>
    <div class="hero-inner">
      <p class="presents">Heritage Playhouse Presents</p>
      <h1>{heading}</h1>
      <p class="blurb">{BLURBS[key]}</p>
    </div>
  </section>"""

    body = f"""{hero}

{catalogue}

  <section class="cta-band">
    <h2>Take Your Seat</h2>
    <p>Subscribe for new productions, or follow wherever you already listen.</p>
    <div class="btn-row">
      <a class="btn solid" href="{SUBSTACK}" target="_blank" rel="noopener">Subscribe on Substack</a>
      <a class="btn" href="{SPOTIFY}" target="_blank" rel="noopener">Listen on Spotify</a>
      <a class="btn ghost" href="{YOUTUBE}" target="_blank" rel="noopener">Follow on YouTube</a>
    </div>
  </section>

  <!-- build.py replaces the region below with this theater's full programme -->
  <!-- LIST:{key} -->
  <!-- /LIST:{key} -->"""
    return page(f"{name} — Heritage Playhouse",
                f"{BLURBS[key]} Full-cast audio plays presented by Heritage Playhouse.",
                key, body, f"https://urmt.github.io/HeritagePlayhouse/{href}")


# ---------------------------------------------------------------- about
STEPS = [
    ("Finding the best literature",
     "We start from public-domain works &mdash; classics, forgotten stories and the titles "
     "worth hearing again."),
    ("Playwright",
     "Characters, context and continuity are worked out first: style, clothing, scenes and "
     "the image direction every scene will follow."),
    ("Casting",
     "Each character is matched to a voice that fits, so the cast reads as a cast rather "
     "than one narrator doing all the parts."),
    ("Voice Recording",
     "The play is read through into a .wav file, performance by performance."),
    ("Quality Control",
     "Errors and glitches are caught and cleared before anything moves on."),
    ("Draw Images",
     "Scenes are illustrated to the style the playwright specified, so the pictures belong "
     "to the story."),
    ("Timestamp",
     "The audio file is timestamped against its images, then checked again in quality "
     "control."),
    ("Render final video",
     "The finished piece is rendered with karaoke-style read-along text timed to the "
     "performance."),
]


def build_about() -> str:
    steps = "\n".join(
        f"""      <li>
        <h3>{t}</h3>
        <p>{d}</p>
      </li>""" for t, d in STEPS)

    body = f"""  <div class="prose">
    <div class="section-head">
      <p class="eyebrow">About the Company</p>
      <h1>How a Playhouse Production is Made</h1>
      <p>Heritage Playhouse is a production company for full-cast audio plays. Every title
        begins as literature and ends as a staged performance you can read along with.</p>
    </div>

    <h2>The Production Process</h2>
    <ol class="process">
{steps}
    </ol>

    <h2>The source material</h2>
    <p>Every adaptation starts from a work in the public domain &mdash; the literature is
      real, the writing is real, and the cast performs it end to end.</p>

    <h2>Contact</h2>
    <p>Press, partnerships and everything else &mdash; send a message and it will reach us.
      We do not publish an email address.</p>

    <form class="contact-form" action="https://usebasin.com/f/fd0e74d03217" method="POST">
      <input type="hidden" name="_subject" value="Heritage Playhouse website — new message">
      <input type="hidden" name="_next" value="https://urmt.github.io/HeritagePlayhouse/about-contact.html#sent">
      <div class="field">
        <label for="cf-name">Name</label>
        <input id="cf-name" name="full_name" type="text" required autocomplete="name">
      </div>
      <div class="field">
        <label for="cf-email">Reply-to email</label>
        <input id="cf-email" name="email" type="email" required autocomplete="email">
      </div>
      <div class="field">
        <label for="cf-message">Message</label>
        <textarea id="cf-message" name="message" required></textarea>
      </div>
      <button class="btn solid" type="submit" style="width:100%;justify-content:center">Send message</button>
      <p class="form-note">Your address is used only to reply to you.</p>
      <p class="form-thanks" id="sent">Thank you &mdash; your message has been sent. We will reply by email.</p>
    </form>
  </div>"""
    return page("About & Contact — Heritage Playhouse",
                "How Heritage Playhouse productions are made, and how to get in touch.",
                "about", body, "https://urmt.github.io/HeritagePlayhouse/about-contact.html")


# ---------------------------------------------------------------- main
def main() -> None:
    force = "--force" in sys.argv
    files = {"index.html": build_index(),
             "about-contact.html": build_about()}
    for key, name, href, now in THEATERS:
        files[href] = build_theater(key, name, href, now)

    for name, content in files.items():
        path = ROOT / name
        if path.exists() and not force:
            old = path.read_text(encoding="utf-8")
            # preserve any episodes already injected by build.py
            for key in ("landing", *[k for k, *_ in THEATERS]):
                marker = f"<!-- EPISODES:{key} -->"
                if marker in old:
                    inner = old.split(marker)[1].split(f"<!-- /EPISODES:{key} -->")[0]
                    if 'class="episode"' in inner:
                        print(f"skip {name} (contains injected episodes) — use --force")
                        break
            else:
                path.write_text(content, encoding="utf-8")
                print(f"wrote {name}")
            continue
        path.write_text(content, encoding="utf-8")
        print(f"wrote {name}")


if __name__ == "__main__":
    main()
