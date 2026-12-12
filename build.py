#!/usr/bin/env python3
"""Build the site: data/*.yml + templates/ -> dist/

    python build.py            build into dist/
    python build.py --serve    build, then preview at http://localhost:8000
    python build.py --check    validate the data files only

Content lives in data/. Layout lives in templates/. Nothing in dist/ is edited by hand.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import html
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import markdown as md_lib
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
TEMPLATES = ROOT / "templates"
PAGES = TEMPLATES / "pages"
ASSETS = ROOT / "assets"
DIST = ROOT / "dist"

sys.path.insert(0, str(ROOT / "scripts"))
import validate  # noqa: E402  (scripts/validate.py)
import seo  # noqa: E402  (scripts/seo.py: structured data, llms.txt, BibTeX, sitemap)

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

PUB_TYPES = {
    "conference": "Conference papers",
    "journal": "Journal articles",
    "workshop": "Workshop papers",
    "preprint": "Preprints",
    "thesis": "Theses",
    "patent": "Patents",
}
PUB_TYPE_SINGULAR = {
    "conference": "Conference",
    "journal": "Journal",
    "workshop": "Workshop",
    "preprint": "Preprint",
    "thesis": "Thesis",
    "patent": "Patent",
}
LINK_LABELS = {
    "paper": "Paper",
    "arxiv": "arXiv",
    "pdf": "PDF",
    "openreview": "OpenReview",
    "project": "Project page",
    "code": "Code",
    "data": "Data",
    "model": "Model",
    "video": "Video",
    "slides": "Slides",
    "poster": "Poster",
}


# ---------------------------------------------------------------- data

def load_data() -> dict:
    data = {}
    for path in sorted(DATA.glob("*.yml")):
        with path.open(encoding="utf-8") as fh:
            data[path.stem] = yaml.safe_load(fh)
    return data


def parse_date(value) -> dict:
    """Dates may be a year (2026), a month ("2026-02") or a day (2026-02-14)."""
    if isinstance(value, dt.date):
        y, m, d = value.year, value.month, value.day
    else:
        parts = [int(p) for p in str(value).strip().split("-")]
        y, m, d = (parts + [None, None])[:3]
    if d:
        label = f"{d} {MONTHS[m - 1]} {y}"
    elif m:
        label = f"{MONTHS[m - 1]} {y}"
    else:
        label = str(y)
    iso = f"{y:04d}" + (f"-{m:02d}" if m else "") + (f"-{d:02d}" if d else "")
    return {
        "year": y,
        "month": m,
        "day": d,
        "label": label,
        "short": (f"{d} {MONTHS[m - 1]}" if d else MONTHS[m - 1]) if m else "",
        "iso": iso,
    }


def prepare_news(items: list | None) -> list:
    out = []
    for item in items or []:
        item = dict(item)
        item["when"] = parse_date(item["date"])
        out.append(item)
    return out


def prepare_gallery(gallery: dict | None) -> dict:
    """Photos for the home-page carousel (data/gallery.yml), in the order of the file."""
    gallery = dict(gallery or {})
    photos = []
    for item in gallery.get("photos") or []:
        item = dict(item)
        item["when"] = parse_date(item["date"]) if item.get("date") else None
        photos.append(item)
    gallery["photos"] = photos
    return gallery


def prepare_publications(items: list | None, highlight: list, roster: dict | None = None, details_base: str | None = None) -> list:
    """`roster` maps author names to lab people (lab site); `details_base` is where each paper's
    own page lives when it is on another site (the personal site points at the lab's pages)."""
    roster = roster or {}
    out = []
    for order, pub in enumerate(items or []):
        pub = dict(pub)
        pub["order"] = order
        pub["areas"] = pub.get("areas") or []
        links = pub.get("links") or {}
        pub["link_list"] = [
            {"key": key, "label": LINK_LABELS[key], "url": links[key]}
            for key in LINK_LABELS
            if links.get(key)
        ]
        pub["href"] = next((l["url"] for l in pub["link_list"]), None)
        pub["path"] = f"publications/{pub['id']}/"
        pub["details_url"] = f"{details_base.rstrip('/')}/publications/{pub['id']}/" if details_base else None
        pub["type_label"] = PUB_TYPE_SINGULAR[pub["type"]]
        parts, author_list, lab_authors = [], [], []
        for name in pub["authors"]:
            safe = html.escape(name)
            parts.append(f"<b>{safe}</b>" if name in highlight else safe)
            person = roster.get(seo.author_key(name))
            author_list.append({"name": name, "bold": name in highlight, "person": person})
            if person and person not in lab_authors:
                lab_authors.append(person)
        pub["authors_html"] = Markup(", ".join(parts))
        pub["author_list"] = author_list
        pub["lab_authors"] = lab_authors
        if pub.get("abstract"):
            pub["abstract"] = seo.detex(pub["abstract"])
        pub["bibtex"] = seo.bibtex(pub)
        pub["description"] = seo.clip(seo.pub_description(pub), 300)
        pub["search"] = " ".join(
            [pub["title"], " ".join(pub["authors"]), " ".join(p["name"] for p in lab_authors), pub.get("venue", ""), str(pub["year"])]
        ).lower()
        out.append(pub)
    out.sort(key=lambda p: (-p["year"], p["order"]))
    return out


STOP_WORDS = set("a an the of for in on to and with via from by is are at as or its their using towards toward under "
                 "new learning deep neural networks network model models based approach method methods".split())


def title_words(title: str) -> set:
    words = {w.lower().rstrip("s") for w in re.findall(r"[A-Za-z][A-Za-z-]{2,}", title)}
    return {w for w in words if w not in STOP_WORDS}


def related_publications(pub: dict, publications: list, limit: int = 4) -> list:
    """The papers closest to this one: shared research areas, shared co-authors (the head of the
    lab aside, who is on every paper) and shared title words; among equals, the nearest in time."""
    def coauthors(p):
        return {seo.author_key(a["name"]) for a in p["author_list"] if not (a.get("person") and a["person"]["kind"] == "head") and not a.get("bold")}
    mine, words = coauthors(pub), title_words(pub["title"])
    scored = []
    for rank, other in enumerate(publications):
        if other is pub:
            continue
        score = (2 * len(set(pub["areas"]) & set(other["areas"])) + 2 * len(mine & coauthors(other))
                 + min(3, len(words & title_words(other["title"]))))
        if score >= 3:
            scored.append((-score, abs(pub["year"] - other["year"]), rank, other))
    return [other for *_, other in sorted(scored, key=lambda t: t[:3])[:limit]]


def site_modified() -> dt.date:
    """The day the site last changed: the date of the last commit, or today outside a repository."""
    try:
        stamp = subprocess.run(["git", "log", "-1", "--format=%cs"], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        if stamp and not dirty:
            return dt.date.fromisoformat(stamp)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return dt.date.today()


def group_by_year(items: list, key=lambda x: x["year"]) -> list:
    groups: list = []
    for item in items:
        year = key(item)
        if not groups or groups[-1]["year"] != year:
            groups.append({"year": year, "items": []})
        groups[-1]["items"].append(item)
    return groups


# ---------------------------------------------------------------- mosaic

def mosaic_field(cfg: dict):
    w, h = cfg["w"], cfg["h"]
    blobs = cfg["blobs"]

    def f(x: float, y: float) -> float:
        total = 0.0
        for bx, by, bs, ba in blobs:
            dx, dy = x - bx * w, y - by * h
            total += ba * math.exp(-(dx * dx + dy * dy) / (2 * (bs * w) ** 2))
        return min(total, 0.999)

    return f


def build_mosaic(cfg: dict) -> tuple[str, int]:
    """A smooth field drawn as a quadtree: cells split only where the tone changes.

    The same rule is implemented in assets/js/site.js, which redraws the picture on a
    canvas and refines it around the pointer. This SVG is what loads first and what
    stays when scripts are off.
    """
    w, h, base, depth_max = cfg["w"], cfg["h"], cfg["cell"], cfg["depth"]
    tones = cfg["tones"]
    f = mosaic_field(cfg)
    levels = len(tones)

    def q(x, y):
        return int(f(x, y) * levels)

    cells = []

    def split(x, y, size, depth):
        samples = {q(x, y), q(x + size, y), q(x, y + size), q(x + size, y + size), q(x + size / 2, y + size / 2)}
        if depth < depth_max and len(samples) > 1:
            half = size / 2
            for ox, oy in ((0, 0), (half, 0), (0, half), (half, half)):
                split(x + ox, y + oy, half, depth + 1)
        else:
            cells.append((x, y, size, q(x + size / 2, y + size / 2)))

    for row in range(h // base):
        for col in range(w // base):
            split(col * base, row * base, base, 0)

    by_tone: dict[int, list] = {}
    for x, y, size, tone in cells:
        by_tone.setdefault(tone, []).append((x, y, size))

    def num(v):
        return f"{v:g}"

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="">']
    for tone in sorted(by_tone):
        d = "".join(
            f"M{num(x + 0.5)} {num(y + 0.5)}h{num(size - 1)}v{num(size - 1)}h-{num(size - 1)}z"
            for x, y, size in by_tone[tone]
        )
        parts.append(f'<path fill="{tones[tone]}" d="{d}"/>')
    parts.append("</svg>")
    return "".join(parts), len(cells)


# ---------------------------------------------------------------- templating

def inline_md(text) -> Markup:
    """Markdown for one-line fields: links, emphasis. No wrapping paragraph."""
    if not text:
        return Markup("")
    out = md_lib.markdown(str(text).strip(), extensions=["smarty"])
    out = re.sub(r"^<p>|</p>$", "", out.strip())
    out = out.replace("</p>\n<p>", "<br>")
    out = out.replace('<a href="http', '<a rel="noopener" href="http')
    return Markup(out)


def block_md(text) -> Markup:
    if not text:
        return Markup("")
    out = md_lib.markdown(str(text).strip(), extensions=["smarty"])
    out = out.replace('<a href="http', '<a rel="noopener" href="http')
    return Markup(out)


def initials(name: str) -> str:
    words = [w for w in re.sub(r"^(Prof\.|Dr\.)\s*", "", name).split() if w[0].isalpha()]
    if not words:
        return "?"
    return (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper()


def is_remote(path: str) -> bool:
    return bool(re.match(r"^(https?:)?//", path or ""))


def make_url(root: str):
    def url(path: str = "") -> str:
        path = path or ""
        if re.match(r"^(https?:|mailto:|tel:|#|data:)", path):
            return path
        path = path.lstrip("/")
        if not path:
            return root or "./"
        return root + path

    return url


def find_logo(org_id: str) -> str | None:
    for ext in ("svg", "png", "webp", "jpg"):
        candidate = ASSETS / "img" / "logos" / f"{org_id}.{ext}"
        if candidate.exists():
            return f"assets/img/logos/{org_id}.{ext}"
    return None


def asset_exists(path: str) -> bool:
    return (ROOT / path.lstrip("/")).is_file()


def page_url_path(rel: Path) -> str:
    """templates/pages/team/index.html -> 'team/' ; pages/404.html -> '404.html'"""
    posix = rel.as_posix()
    if posix == "index.html":
        return ""
    if posix.endswith("/index.html"):
        return posix[: -len("index.html")]
    return posix


def pages_address(owner: str, repo: str) -> str:
    """Where GitHub Pages serves a repository: https://<owner>.github.io/<repo>, or the bare
    https://<owner>.github.io when the repository is the owner's own <owner>.github.io."""
    owner, repo = owner.strip().lower(), repo.strip()
    host = f"https://{owner}.github.io"
    return host if repo.lower() == f"{owner}.github.io" else f"{host}/{repo}"


def resolve_addresses(data: dict) -> list[str]:
    """Work out this site's address and the address of each site it links to, then write them
    into the data wherever a placeholder such as {lab} or {chaim} stands.

    This site: on GitHub the workflow passes the address GitHub Pages reports (SITE_URL), which
    follows the repository when it moves to another owner or gets its own domain. Elsewhere it is
    `url` in data/site.yml. One exception: GitHub reports a custom domain with http:// until
    "Enforce HTTPS" is switched on in the repository's Pages settings. When `url` gives the very
    same address with https://, https is kept, so canonical links and the sitemap never say http.
    Another site (`sites` in data/site.yml): its `domain` when it has one, otherwise the GitHub
    Pages address of its `repo` under the same owner as this repository.
    """
    site = data.get("site")
    if not isinstance(site, dict) or not site.get("url"):
        return []     # validate reports it
    declared = str(site["url"]).strip().rstrip("/")
    own = (os.environ.get("SITE_URL") or declared).strip().rstrip("/")
    if own.startswith("http://") and declared == "https://" + own[len("http://"):]:
        own = declared
    site["url"] = own
    host = urlparse(own).hostname or ""
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER") or (host[: -len(".github.io")] if host.endswith(".github.io") else "")
    problems, table = [], {}
    for key, entry in (site.get("sites") or {}).items():
        if isinstance(entry, str):
            table[key] = entry.strip().rstrip("/")
        elif isinstance(entry, dict) and entry.get("domain"):
            table[key] = "https://" + str(entry["domain"]).strip().strip("/")
        elif isinstance(entry, dict) and entry.get("repo") and (entry.get("owner") or owner):
            table[key] = pages_address(str(entry.get("owner") or owner), str(entry["repo"]))
        else:
            problems.append(f"site.yml: sites.{key} needs `domain` (the other site's own address) or `repo` (its GitHub repository)")
    site["sites"] = table

    def expand(node):
        if isinstance(node, str):
            for key, address in table.items():
                node = node.replace("{" + key + "}", address)
            return node
        if isinstance(node, list):
            return [expand(item) for item in node]
        if isinstance(node, dict):
            return {key: expand(value) for key, value in node.items()}
        return node

    for name in list(data):
        if name != "publications":
            data[name] = expand(data[name])
    left = sorted(set(re.findall(r"\{(?:lab|chaim)\}", json.dumps({k: v for k, v in data.items() if k != "publications"}, default=str))))
    for token in left:
        problems.append(f"data/: {token} is used but site.yml has no `sites.{token[1:-1]}` entry to say where that site is")
    return problems


def build() -> int:
    data = load_data()
    problems = resolve_addresses(data) + validate.check(data, ROOT)
    if problems:
        print(f"\n{len(problems)} problem(s) in data/ - nothing was built:\n", file=sys.stderr)
        for line in problems:
            print("  - " + line, file=sys.stderr)
        return 1

    site = data["site"]
    # `show_supporters: false` in site.yml keeps the funders in the data but off the site: no
    # tiles on the home page, no sentence on About, no FAQ answer, nothing in llms.txt or in the
    # structured data, and their logo files are not published. `true` brings all of it back.
    hidden_logos = []
    if not site.get("show_supporters", True):
        hidden_logos = [s["logo"] for s in site.get("supporters") or [] if s.get("logo")]
        site["supporters"] = []
    shown = {"supporters": bool(site.get("supporters"))}
    data["faq"] = [q for q in data.get("faq") or [] if shown.get(q.get("needs"), True)]
    highlight = site.get("highlight_authors") or []
    people = data.get("people") or {}
    roster = seo.build_roster(people)
    lab_site = (site.get("lab") or {}).get("url")
    publications = prepare_publications(data.get("publications"), highlight, roster, lab_site)
    # Every current member gets a page (team/<name>/) listing the papers they are an author of.
    members = people.get("members") or []
    for member in members:
        member["slug"] = seo.slugify(member["name"])
        member["path"] = f"team/{member['slug']}/"
        member["papers"] = [p for p in publications if any(a["source"] is member for a in p["lab_authors"])]
    news = prepare_news(data.get("news"))

    orgs = {}
    for org in data.get("orgs") or []:
        org = dict(org)
        org["logo"] = org.get("logo") or find_logo(org["id"])
        orgs[org["id"]] = org

    areas = (data.get("research") or {}).get("areas") or []
    for area in areas:
        area["count"] = sum(1 for p in publications if area["id"] in p["areas"])
        area["recent"] = [p for p in publications if area["id"] in p["areas"]][:4]

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    shutil.copytree(ASSETS, DIST / "assets", ignore=shutil.ignore_patterns("*.md"))
    for logo in hidden_logos:
        (DIST / logo).unlink(missing_ok=True)

    mosaic = None
    if site.get("mosaic"):
        cfg = site["mosaic"]
        svg, cell_count = build_mosaic(cfg)
        (DIST / "assets" / "img").mkdir(parents=True, exist_ok=True)
        (DIST / "assets" / "img" / "mosaic.svg").write_text(svg, encoding="utf-8")
        mosaic = {"config": json.dumps(cfg, separators=(",", ":")), "cells": cell_count, "tones": len(cfg["tones"]), "w": cfg["w"], "h": cfg["h"]}

    css = (ASSETS / "css" / "site.css").read_bytes() + (ASSETS / "js" / "site.js").read_bytes()
    today = site_modified()
    base_url = site["url"].rstrip("/")
    paper_pages = (PAGES / "publications" / "_paper.html").exists()
    member_pages = (PAGES / "team" / "_member.html").exists()

    def asset_size(path: str):
        return None if is_remote(path) else seo.image_size(ROOT / path)

    # the addresses of the pages this site has ('' is the home page), for the code that describes them
    site["page_paths"] = sorted(page_url_path(p.relative_to(PAGES)) for p in PAGES.rglob("*.html") if not p.name.startswith("_"))
    schema = seo.Schema(site, data, base_url, publications, areas, roster, today.isoformat(), asset_size)

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["md"] = inline_md
    env.filters["mdblock"] = block_md
    env.filters["initials"] = initials
    env.filters["plain"] = seo.plain
    env.filters["clip"] = seo.clip
    env.globals.update(
        site=site,
        data=data,
        publications=publications,
        pub_years=group_by_year(publications),
        pub_types=PUB_TYPES,
        pubs_have_pictures=any(p.get("image") for p in publications),
        news=news,
        news_groups=lambda start=0, stop=None: group_by_year(news[start:stop], key=lambda n: n["when"]["year"]),
        gallery=prepare_gallery(data.get("gallery")),
        orgs=orgs,
        areas=areas,
        mosaic=mosaic,
        asset_exists=asset_exists,
        is_remote=is_remote,
        asset_size=asset_size,
        schema=schema.page,
        paper_pages=paper_pages,
        member_pages=member_pages,
        featured=[p for p in publications if p.get("featured")],
        build={
            "date": today,
            "date_label": f"{today.day} {MONTHS[today.month - 1]} {today.year}",
            "year": today.year,
            "hash": hashlib.sha1(css).hexdigest()[:8],
        },
    )

    env.globals["base_path"] = urlparse(base_url).path.rstrip("/") + "/"
    sitemap = []

    def render(template_name: str, out_rel: str, url_path: str, nav_path: str | None = None, images=(), **context) -> None:
        depth = len(Path(out_rel).parts) - 1
        root = "../" * depth
        canonical = f"{base_url}/{url_path}"
        rendered = env.get_template(template_name).render(
            root=root,
            url=make_url(root),
            page_path=url_path if nav_path is None else nav_path,
            self_path=url_path,
            canonical=canonical,
            **context,
        )
        out = DIST / out_rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered, encoding="utf-8")
        if Path(out_rel).name != "404.html":
            sitemap.append({"loc": canonical, "images": [f"{base_url}/{i}" for i in images if i and not is_remote(i)]})

    pages = sorted(p for p in PAGES.rglob("*.html") if not p.name.startswith("_"))
    for path in pages:
        rel = path.relative_to(PAGES)
        render(f"pages/{rel.as_posix()}", rel.as_posix(), page_url_path(rel))

    # One page per paper and one per current member, from the templates whose names start with "_".
    generated = 0
    if paper_pages:
        for pub in publications:
            render("pages/publications/_paper.html", pub["path"] + "index.html", pub["path"], nav_path="publications/",
                   images=[pub.get("image")], paper=pub, related=related_publications(pub, publications),
                   citation=seo.citation_tags(pub, f"{base_url}/{pub['path']}"))
            generated += 1
    if member_pages:
        for member in members:
            render("pages/team/_member.html", member["path"] + "index.html", member["path"], nav_path="team/",
                   images=[member.get("photo")], member=member)
            generated += 1

    # Old addresses that should keep working (site.yml: redirects).
    for old, new in (site.get("redirects") or {}).items():
        old = old.strip("/")
        depth = len(Path(old).parts)
        target = make_url("../" * depth)(new)
        out = DIST / old / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<title>Moved</title><meta http-equiv=\"refresh\" content=\"0; url={html.escape(target)}\">"
            f"<link rel=\"canonical\" href=\"{html.escape(target)}\"><meta name=\"robots\" content=\"noindex\"></head>"
            f"<body><p>This page has moved to <a href=\"{html.escape(target)}\">{html.escape(target)}</a>.</p></body></html>",
            encoding="utf-8",
        )

    (DIST / "sitemap.xml").write_text(seo.sitemap_xml(sitemap, today.isoformat()), encoding="utf-8")
    (DIST / "robots.txt").write_text(seo.robots_txt(base_url), encoding="utf-8")
    # llms.txt: a plain-text map of the site for AI assistants; llms-full.txt: its content in one file.
    for name, full in (("llms.txt", False), ("llms-full.txt", True)):
        if site.get("kind") == "lab":
            text = seo.llms_lab(site, data, base_url, publications, areas, schema, full)
        else:
            text = seo.llms_personal(site, data, base_url, publications, full)
        (DIST / name).write_text(text.rstrip() + "\n", encoding="utf-8")
    (DIST / ".nojekyll").write_text("", encoding="utf-8")
    if site.get("cname"):
        (DIST / "CNAME").write_text(site["cname"].strip() + "\n", encoding="utf-8")

    print(f"Built {len(pages) + generated} pages, {len(publications)} publications, {len(news)} news items -> {DIST.relative_to(ROOT)}/")
    return 0


def serve(port: int) -> None:
    import functools
    import http.server

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Preview at http://localhost:{port}  (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serve", action="store_true", help="preview the built site locally")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--check", action="store_true", help="validate data/ and stop")
    args = parser.parse_args()

    if args.check:
        problems = validate.check(load_data(), ROOT)
        for line in problems:
            print("- " + line)
        print("Data is valid." if not problems else f"{len(problems)} problem(s).")
        return 1 if problems else 0

    code = build()
    if code == 0 and args.serve:
        serve(args.port)
    return code


if __name__ == "__main__":
    sys.exit(main())
