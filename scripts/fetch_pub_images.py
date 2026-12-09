#!/usr/bin/env python3
"""Find, for each publication, its links (arXiv, project page, code) and its figures.

    python3 scripts/fetch_pub_images.py --figures

That is all. The first run installs what it needs into a private folder (.venv-pubs, about a
minute); nothing is installed system-wide. A full run takes about ten minutes, because arXiv
asks programs to wait three seconds between requests. It can be stopped and started again.

Two ways to run it:

  --figures   Collect EVERY figure of the main paper (not the appendix) for each publication
              into pub-figures/<id>/, with its caption, so that a person (or an agent) can choose
              the one that represents the paper best. At the end it offers to publish the
              result: link changes go to the current branch, the figures go to a side branch
              called `pub-figures` (so the pictures that are not chosen never weigh on `main`).
  (nothing)   For publications that have no picture yet, take one automatically: the project
              page's preview image, otherwise the paper's first figure. Good for a new paper;
              look at what it picked.

Both also complete the links of each entry in data/publications.yml:
  arxiv     the exact title is looked up on arXiv (title and authors must match);
  code      a GitHub repository named in the arXiv record, on the first page of the paper
            (as a link or as plain text) or behind a button on the project page;
  project   a project page named in the same places, or set as the repository's website.
A link or picture that is already in the file is never replaced.

A third way, quick (under a minute) and separate from the two above:

  --abstracts Copy each paper's abstract from its arXiv record into data/publications.yml
              (`abstract:`), for every entry that has an arXiv link and no abstract yet. The
              abstract is shown on the paper's own page and is what search engines and AI
              assistants read about the paper. An abstract that is already there is kept.

Options:  --only himu,vedje   just these publications        --yes   publish without asking
          --refresh           (without --figures) pick pictures again, even where one is set
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
NEEDS = ["pyyaml", "requests", "pillow", "beautifulsoup4", "pdfplumber", "pypdfium2"]


def setup_and_restart() -> None:
    """First run: put the libraries in a private environment, then start again inside it."""
    if os.environ.get("PUBS_SETUP") == "done":
        sys.exit("The libraries were installed but still cannot be loaded. Delete the folder .venv-pubs and run again.")
    env = ROOT / ".venv-pubs"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    try:
        if not python.exists():
            print("First run: setting up a private environment in .venv-pubs (about a minute) ...", flush=True)
            import venv
            venv.create(env, with_pip=True)
        subprocess.check_call([str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *NEEDS])
    except Exception as err:   # noqa: BLE001
        sys.exit(f"Automatic setup failed ({err}).\nCheck the internet connection, or install the libraries yourself and run again:\n"
                 f"    python3 -m pip install {' '.join(NEEDS)}")
    code = subprocess.call([str(python), str(Path(__file__).resolve()), *sys.argv[1:]], env={**os.environ, "PUBS_SETUP": "done"})
    sys.exit(code)


try:
    import pdfplumber
    import pypdfium2
    import requests
    import yaml
    from bs4 import BeautifulSoup
    from PIL import Image, ImageChops
except ImportError:
    setup_and_restart()

DATA = ROOT / "data" / "publications.yml"
OUT = ROOT / "assets" / "img" / "pubs"
FIGS = ROOT / "pub-figures"
CACHE = ROOT / ".cache-pubs"
UA = {"User-Agent": "Mozilla/5.0 (compatible; lab-website publication fetcher; +https://github.com/GabrieleSerussi/insight-bgu.github.io)"}
ATOM = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
TEASER = re.compile(r"teaser|overview|method|pipeline|framework|architecture|arch|main|fig|result|qualitative|comparison|diagram", re.I)
SKIP_IMG = re.compile(r"logo|icon|favicon|badge|shield|avatar|profile|qr[-_.]|sprite|button|banner-ad|\.svg($|\?)", re.I)
last_arxiv = 0.0


def get(url: str, arxiv: bool = False, **kw):
    """GET with retries. arXiv asks for at most one request every three seconds."""
    global last_arxiv
    for attempt in range(3):
        if arxiv:
            wait = 3.2 - (time.time() - last_arxiv)
            if wait > 0:
                time.sleep(wait)
            last_arxiv = time.time()
        try:
            r = requests.get(url, headers=UA, timeout=60, **kw)
            if r.status_code == 200:
                return r
            if r.status_code in (403, 404, 410):
                return None
            time.sleep(6 * (attempt + 1))
        except requests.RequestException:
            time.sleep(4 * (attempt + 1))
    return None


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def surname(author: str) -> str:
    return norm(author.split()[-1])


def arxiv_id(url: str | None) -> str | None:
    m = re.search(r"arxiv\.org/(?:abs|pdf|html)/([0-9]{4}\.[0-9]{4,5}|[a-z\-]+/[0-9]{7})", url or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------- arXiv records
def arxiv_entries(params: dict) -> list[dict]:
    r = get("https://export.arxiv.org/api/query", arxiv=True, params=params)
    if not r:
        return []
    out = []
    for e in ET.fromstring(r.text).findall("a:entry", ATOM):
        ident = (e.findtext("a:id", "", ATOM) or "").rsplit("/abs/", 1)[-1]
        out.append({
            "id": re.sub(r"v\d+$", "", ident),
            "title": " ".join((e.findtext("a:title", "", ATOM) or "").split()),
            "summary": " ".join((e.findtext("a:summary", "", ATOM) or "").split()),
            "comment": " ".join((e.findtext("x:comment", "", ATOM) or "").split()),
            "authors": [a.findtext("a:name", "", ATOM) for a in e.findall("a:author", ATOM)],
        })
    return out


def find_on_arxiv(pub: dict) -> dict | None:
    words = re.sub(r"[^A-Za-z0-9 ]+", " ", pub["title"]).split()
    for entry in arxiv_entries({"search_query": 'ti:"' + " ".join(words) + '"', "max_results": 5}):
        same_title = norm(entry["title"]) == norm(pub["title"]) or SequenceMatcher(None, norm(entry["title"]), norm(pub["title"])).ratio() > 0.94
        theirs = {surname(a) for a in entry["authors"]}
        shared = sum(1 for a in pub["authors"] if surname(a) in theirs)
        if same_title and shared >= min(2, len(pub["authors"])):
            return entry
    return None


# ---------------------------------------------------------------- GitHub references
GH_REPO = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)((?:/tree/[^\s<>\"')\]},;]+)?)", re.I)
GH_PAGES = re.compile(r"(?:https?://)?([A-Za-z0-9-]+\.github\.io)((?:/[^\s<>\"')\]},;]*)?)", re.I)
NOT_REPOS = {"features", "topics", "orgs", "sponsors", "about", "login", "site", "marketplace", "collections", "settings"}
TEMPLATES = {"nerfies", "eliahuhorwitz", "academicpages", "jekyll", "alshedivat", "jonbarron", "minimal-mistakes", "themes"}
ELSEWHERE = ("arxiv.org", "doi.org", "openreview.net", "huggingface.co", "youtu", "github.com", "creativecommons", "twitter.com", "x.com", "linkedin.com")


def github_refs(text: str, title: str) -> dict:
    """The code repository and the project page a piece of text points to, written as a link or as plain text."""
    out: dict = {}
    # An address broken across two lines of a PDF is put back together only where it is clearly
    # unfinished (it ends in a hyphen, or right after "github.com/" or "github.com/owner/").
    # Anything else stays apart, or the next line would be glued onto a complete address.
    text = re.sub(r"(?<=[A-Za-z0-9][-_])\n(?=[A-Za-z0-9])", "", text)
    text = re.sub(r"(github\.com/(?:[A-Za-z0-9_.-]+/)?)\s*\n\s*(?=[A-Za-z0-9_.-]+)", r"\1", text, flags=re.I)
    text = re.sub(r"(?<=\S)(?=https?://)", " ", text)       # two addresses with nothing between them
    for m in GH_REPO.finditer(text):
        owner, repo = m.group(1), re.sub(r"(\.git|[.,;:]+)$", "", m.group(2))
        if owner.lower() in NOT_REPOS or owner.lower() in TEMPLATES or not repo:
            continue
        out.setdefault("code", f"https://github.com/{owner}/{repo}" + (m.group(3) or "").rstrip(".,;:"))
    key = norm(title.split(":")[0]) if ":" in title else ""
    for m in GH_PAGES.finditer(text):
        host, path = m.group(1).lower(), (m.group(2) or "").rstrip(".,;:")
        if host.split(".")[0] in TEMPLATES:
            continue
        own_site = len(key) >= 3 and key in norm(host)          # e.g. herbench.github.io
        if path.strip("/") or own_site:                         # user.github.io alone is somebody's home page
            out.setdefault("project", f"https://{host}{path or '/'}")
    return out


def links_from_record(entry: dict, title: str) -> dict:
    """Links named in the arXiv comments or abstract."""
    text = entry["comment"] + "  " + entry["summary"]
    out = github_refs(text, title)
    for m in re.finditer(r"https?://[^\s<>\"')\]}]+", text):
        url, before = m.group(0).rstrip(".,;:"), text[max(0, m.start() - 70):m.start()].lower()
        host = urlparse(url).netloc.lower()
        if not any(h in host for h in ELSEWHERE) and not host.endswith("github.io") and re.search(r"project|page|website|webpage|site|demo", before):
            out.setdefault("project", url)
    return out


def code_from_project_page(html: str) -> str | None:
    """The repository behind the "Code" / "GitHub" button of a project page."""
    soup = BeautifulSoup(html, "html.parser")
    for footer in soup.find_all("footer"):
        footer.decompose()
    for a in soup.find_all("a", href=True):
        found = github_refs(a["href"], "").get("code")
        if found:
            return found
    return None


def project_from_repo(code_url: str, title: str) -> str | None:
    """The website a GitHub repository gives as its home page, when it is a project page."""
    m = GH_REPO.search(code_url)
    if not m:
        return None
    r = get(f"https://api.github.com/repos/{m.group(1)}/{re.sub(r'[.]git$', '', m.group(2))}")
    try:
        home = (r.json().get("homepage") or "").strip() if r else ""
    except ValueError:
        home = ""
    if not home:
        return None
    if not home.startswith("http"):
        home = "https://" + home
    host = urlparse(home).netloc.lower()
    if any(h in host for h in ELSEWHERE):
        return None
    if host.endswith("github.io"):
        return github_refs(home, title).get("project") or (home if urlparse(home).path.strip("/") else None)
    return home


# ---------------------------------------------------------------- the paper itself (PDF)
def pdf_bytes(aid: str) -> bytes | None:
    CACHE.mkdir(exist_ok=True)
    cached = CACHE / (aid.replace("/", "_") + ".pdf")
    if cached.exists() and cached.stat().st_size > 1000:
        return cached.read_bytes()
    r = get(f"https://arxiv.org/pdf/{aid}", arxiv=True)
    if not r or not r.content.startswith(b"%PDF"):
        return None
    cached.write_bytes(r.content)
    return r.content


CAPTION = re.compile(r"^(Figure|Fig\.?|FIGURE)\s*(\d+)\s*[:.|–-]", re.I)
ENDING = re.compile(r"^(\d+\.?\s+)?(References|Bibliography|Reference)\s*$", re.I)


def page_lines(page) -> tuple[list[dict], bool]:
    """Text of a page as lines, and whether the page is set in two columns.
    In a two-column page hardly any word lies across the middle of the page; there each
    row of words is cut at the gutter, so the two columns come out as separate lines."""
    W = float(page.width)
    words = page.extract_words(x_tolerance=2, y_tolerance=3)
    words.sort(key=lambda w: (round(w["top"] / 3), w["x0"]))
    rows: list[list[dict]] = []
    for w in words:
        if rows and abs(rows[-1][-1]["top"] - w["top"]) <= 3:
            rows[-1].append(w)
        else:
            rows.append([w])
    full = [r for r in rows if len(r) >= 6]
    across = sum(1 for r in full if any(w["x0"] < W / 2 - 2 and w["x1"] > W / 2 + 2 for w in r))
    two_columns = len(full) >= 8 and across < 0.35 * len(full)
    pieces = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        cut = None
        if two_columns:
            for i in range(1, len(row)):
                if row[i - 1]["x1"] <= W / 2 + 2 and row[i]["x0"] >= W / 2 - 2 and row[i]["x0"] - row[i - 1]["x1"] >= 9:
                    cut = i
        pieces += [row[:cut], row[cut:]] if cut else [row]
    return [{"x0": p[0]["x0"], "x1": p[-1]["x1"], "top": min(w["top"] for w in p), "bottom": max(w["bottom"] for w in p),
             "text": " ".join(w["text"] for w in p), "n": len(p),
             # how much of the line is covered by words: running text is dense, labels inside a figure are not
             "dense": sum(w["x1"] - w["x0"] for w in p) / max(1.0, p[-1]["x1"] - p[0]["x0"])} for p in pieces], two_columns


def drop_rule(im):
    """Remove a header rule (a thin line across the page) left at the top of a figure."""
    rows = list(im.convert("L").resize((1, im.height), Image.BOX).getdata())
    ink = [y for y in range(min(40, len(rows))) if rows[y] < 235]
    if ink and ink[-1] - ink[0] <= 5 and all(v >= 250 for v in rows[ink[-1] + 1:ink[-1] + 12]) and len(rows) > ink[-1] + 60:
        im = im.crop((0, ink[-1] + 1, im.width, im.height))
        box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
        im = im.crop(box) if box else im
    return im


def paper_figures(data: bytes, scale: float = 2.4, max_pages: int = 30) -> dict:
    """Every figure of the main paper (up to the references): {"figures": [...], "first_page_text", "first_page_links", "pages"}.
    A figure is the area between its caption and the nearest full line of body text above it,
    in the caption's column, so drawings, photos and sub-figures all come out as printed."""
    figures, seen = [], set()
    pdf = pdfplumber.open(io.BytesIO(data))
    render = pypdfium2.PdfDocument(data)
    first_text, first_links, main_pages = "", [], 0
    for index, page in enumerate(pdf.pages[:max_pages]):
        W, H = float(page.width), float(page.height)
        lines, two_columns = page_lines(page)
        if index == 0:
            first_text = "\n".join(l["text"] for l in sorted(lines, key=lambda l: (l["top"], l["x0"])))
            first_links = [h.get("uri") for h in (page.hyperlinks or []) if h.get("uri")]
        stop = min((l["top"] for l in lines if ENDING.match(l["text"].strip())), default=None)
        if stop is not None:
            lines = [l for l in lines if l["bottom"] <= stop]
        main_pages = index + 1
        left, right = min((l["x0"] for l in lines), default=0.08 * W), max((l["x1"] for l in lines), default=0.92 * W)
        column_width = (right - left - 18) / 2 if two_columns else right - left
        bitmap = None
        for cap in sorted((l for l in lines if CAPTION.match(l["text"])), key=lambda l: l["top"]):
            number = int(CAPTION.match(cap["text"]).group(2))
            if number in seen:
                continue
            if not two_columns or (cap["x0"] < 0.5 * W - 5 and cap["x1"] > 0.5 * W + 5):
                x0, x1 = left, right
            elif (cap["x0"] + cap["x1"]) / 2 < W / 2:
                x0, x1 = left, left + column_width
            else:
                x0, x1 = right - column_width, right
            above = [l for l in lines if l["bottom"] <= cap["top"] + 1 and l["x1"] > x0 + 3 and l["x0"] < x1 - 3]
            walls = [l for l in above if ((l["x1"] - l["x0"]) >= 0.7 * column_width and l["n"] >= 4 and l["dense"] >= 0.72)
                     or CAPTION.match(l["text"]) or re.match(r"^Table\s*\d+\s*[:.]", l["text"])]
            top = max((l["bottom"] for l in walls), default=None)
            if top is None:
                header = [l for l in above if l["top"] < 0.075 * H]
                top = max((l["bottom"] for l in header), default=0.035 * H) + 1
            else:
                # the last, short line of the paragraph above still belongs to the text
                for l in sorted((l for l in above if l["top"] >= top - 1), key=lambda l: l["top"]):
                    if l["top"] - top < 5 and abs(l["x0"] - x0) < 4:
                        top = l["bottom"]
            if cap["top"] - top < 40:
                continue
            if bitmap is None:
                bitmap = render[index].render(scale=scale).to_pil().convert("RGB")
            im = bitmap.crop((int((x0 - 5) * scale), int((top + 2) * scale), int((x1 + 5) * scale), int((cap["top"] - 1.5) * scale)))
            box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
            if not box or (box[2] - box[0]) < 90 or (box[3] - box[1]) < 60:
                continue
            im = drop_rule(im.crop(box))
            if im.height < 60:
                continue
            follow = sorted((l for l in lines if l["top"] >= cap["top"] - 1 and l["x1"] > x0 + 3 and l["x0"] < x1 - 3), key=lambda l: l["top"])
            text, last = [], cap["top"]
            for l in follow:
                if l["top"] - last > 16:
                    break
                text.append(l["text"])
                last = l["bottom"]
            seen.add(number)
            figures.append({"n": number, "page": index + 1, "caption": " ".join(text)[:400], "image": im})
        if stop is not None:
            break
    figures.sort(key=lambda f: f["n"])
    return {"figures": figures, "first_page_text": first_text, "first_page_links": first_links, "pages": main_pages, "render": render}


# ---------------------------------------------------------------- pictures
def open_image(data: bytes):
    try:
        im = Image.open(io.BytesIO(data))
        im.seek(0)
        im.load()
    except Exception:   # noqa: BLE001
        return None
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        white = Image.new("RGBA", im.size, "white")
        white.alpha_composite(im)
        im = white
    return im.convert("RGB")


def good(im, min_w: int = 420, min_h: int = 180) -> bool:
    return bool(im) and im.width >= min_w and im.height >= min_h and 0.45 <= im.width / im.height <= 4.2


def image_from_project(html: str, base: str):
    """The page's own preview image, or a picture whose file name says it is a teaser.
    Not simply the first large picture: that is often a university logo or a portrait."""
    soup = BeautifulSoup(html, "html.parser")
    cands = [m.get("content") for m in soup.find_all("meta", attrs={"property": re.compile(r"og:image$")})]
    cands += [m.get("content") for m in soup.find_all("meta", attrs={"name": re.compile(r"twitter:image")})]
    named = [i.get("src") or i.get("data-src") for i in soup.find_all("img")] + [v.get("poster") for v in soup.find_all("video")]
    cands += [src for src in named if src and TEASER.search(src.rsplit("/", 1)[-1])]
    seen = set()
    for src in cands:
        if not src or src.startswith("data:"):
            continue
        full = urljoin(base, src)
        if full in seen or SKIP_IMG.search(full):
            continue
        seen.add(full)
        if len(seen) > 14:
            break
        got = get(full)
        im = open_image(got.content) if got else None
        if good(im):
            return im
    return None


def tidy(im, size: int = 760):
    """Trim the white margin and bring the picture down to web size."""
    box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
    if box:
        im = im.crop(box)
    im = im.copy()
    im.thumbnail((size, size), Image.LANCZOS)
    return im


# ---------------------------------------------------------------- writing data/publications.yml
# The file is edited as text so that its comments and layout stay exactly as they are.
def entry_span(text: str, pub_id: str):
    m = re.search(rf"^- id: {re.escape(pub_id)}[ \t]*$", text, re.M)
    if not m:
        return None
    nxt = re.search(r"^(- id: |# -{4,})", text[m.end():], re.M)
    end = m.end() + nxt.start() if nxt else len(text)
    while end > m.end() and text[end - 2:end] == "\n\n":
        end -= 1
    return m.start(), end


def add_link(text: str, pub_id: str, kind: str, url: str) -> str:
    span = entry_span(text, pub_id)
    if not span:
        return text
    block = text[span[0]:span[1]]
    line = re.search(r"^  links: \{(.*)\}[ \t]*$", block, re.M)
    item = f'{kind}: "{url}"'
    if line:
        inner = line.group(1).strip()
        new = block[:line.start()] + "  links: {" + (inner + ", " if inner else "") + item + "}" + block[line.end():]
    elif re.search(r"^  links:", block, re.M):
        print(f"{pub_id}: links are not on one line, add `{item}` by hand", file=sys.stderr)
        return text
    else:
        anchor = re.search(r"^  (areas|type): .*$", block, re.M)
        at = anchor.end() if anchor else len(block.rstrip("\n"))
        new = block[:at] + "\n  links: {" + item + "}" + block[at:]
    return text[:span[0]] + new + text[span[1]:]


def add_image(text: str, pub_id: str, path: str) -> str:
    span = entry_span(text, pub_id)
    if not span or re.search(r"^  image:", text[span[0]:span[1]], re.M):
        return text
    block = text[span[0]:span[1]].rstrip("\n")
    return text[:span[0]] + block + f"\n  image: {path}\n" + text[span[1]:]


def add_abstract(text: str, pub_id: str, abstract: str) -> str:
    """Append `abstract:` (a folded block) to an entry that has none."""
    span = entry_span(text, pub_id)
    if not span or re.search(r"^  abstract:", text[span[0]:span[1]], re.M):
        return text
    import textwrap
    body = textwrap.fill(" ".join(abstract.split()), width=96, initial_indent="    ", subsequent_indent="    ",
                         break_long_words=False, break_on_hyphens=False)
    block = text[span[0]:span[1]].rstrip("\n")
    return text[:span[0]] + block + "\n  abstract: >-\n" + body + "\n" + text[span[1]:]


def fetch_abstracts(text: str, pubs: list, only: set) -> tuple[str, int]:
    """Ask arXiv for the abstracts of the papers that have an arXiv link and no abstract (25 per request)."""
    want = {}
    for p in pubs:
        aid = arxiv_id((p.get("links") or {}).get("arxiv"))
        if aid and not p.get("abstract") and (not only or p["id"] in only):
            want[aid] = p
    ids, added = list(want), 0
    for start in range(0, len(ids), 25):
        batch = ids[start:start + 25]
        for entry in arxiv_entries({"id_list": ",".join(batch), "max_results": len(batch)}):
            pub = want.get(entry["id"])
            if not pub or not entry["summary"]:
                continue
            if norm(entry["title"]) != norm(pub["title"]):
                print(f"  {pub['id']}: arXiv {entry['id']} has another title ({entry['title'][:60]}...), skipped", flush=True)
                continue
            new = add_abstract(text, pub["id"], entry["summary"])
            if new != text:
                text, added = new, added + 1
                print(f"  {pub['id']}: abstract added ({len(entry['summary'])} characters)", flush=True)
    return text, added


# ---------------------------------------------------------------- publishing the result
def git(*args: str, env: dict | None = None, quiet: bool = False) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {done.stderr.strip() or done.stdout.strip()}")
    if not quiet and done.stdout.strip():
        print("   " + done.stdout.strip().splitlines()[-1])
    return done.stdout.strip()


def publish(figures: bool, message: str = "Publication links (found by scripts/fetch_pub_images.py)") -> None:
    """Changes to publications.yml go to the current branch. Figure candidates go to the side branch
    `pub-figures`, built without touching the files or the branch you are working on."""
    if git("status", "--porcelain", "--", "data/publications.yml", quiet=True):
        git("commit", "-m", message, "--", "data/publications.yml", quiet=True)
        git("push", quiet=True)
        print("   Changes to data/publications.yml pushed.")
    if figures and FIGS.exists():
        index = ROOT / ".git" / "pub-figures.index"
        if index.exists():
            index.unlink()
        env = {**os.environ, "GIT_INDEX_FILE": str(index)}
        try:
            git("add", "-f", "pub-figures", env=env, quiet=True)
            tree = git("write-tree", env=env, quiet=True)
            commit = git("commit-tree", tree, "-m", "Figure candidates for review", quiet=True)
            git("push", "--force", "origin", f"{commit}:refs/heads/pub-figures", quiet=True)
        finally:
            if index.exists():
                index.unlink()
        print("   Figures pushed to the branch pub-figures.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--figures", action="store_true", help="collect every figure of each paper for review")
    ap.add_argument("--abstracts", action="store_true", help="copy each paper's abstract from arXiv into publications.yml")
    ap.add_argument("--only", default="", help="comma-separated publication ids")
    ap.add_argument("--refresh", action="store_true", help="pick pictures again even where one is set")
    ap.add_argument("--yes", action="store_true", help="publish at the end without asking")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",") if s.strip()}

    text = DATA.read_text(encoding="utf-8")
    pubs = yaml.safe_load(text)
    for p in pubs:
        p["links"] = dict(p.get("links") or {})
    if args.abstracts:
        text, added = fetch_abstracts(text, pubs, only)
        final = yaml.safe_load(text)   # refuse to write a file that no longer parses
        DATA.write_text(text, encoding="utf-8")
        have = sum(1 for p in final if p.get("abstract"))
        print(f"\nDone. {added} abstracts added; {have} of {len(final)} publications now have one.")
        if added and (args.yes or (sys.stdin.isatty() and input("\nPublish now (to this branch)? [Y/n] ").strip().lower() in ("", "y", "yes"))):
            try:
                publish(False, "Publication abstracts (copied from arXiv by scripts/fetch_pub_images.py)")
            except Exception as err:   # noqa: BLE001
                print(f"   Could not publish: {err}\n   Nothing is lost; fix the problem and run the same command again.")
                return 1
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    todo = [p for p in pubs if (not only or p["id"] in only) and p.get("type") != "patent"]
    count = {"links": 0, "figures": 0, "papers": 0, "pictures": 0}

    def save() -> None:
        yaml.safe_load(text)   # refuse to write a file that no longer parses
        DATA.write_text(text, encoding="utf-8")

    def link(p: dict, kind: str, url: str, where: str) -> None:
        nonlocal text
        if not url or kind in p["links"]:
            return
        p["links"][kind] = url
        text = add_link(text, p["id"], kind, url)
        count["links"] += 1
        print(f"  {p['id']}: {kind} -> {url}   ({where})", flush=True)

    def careful(what: str, fn, *a):
        try:
            return fn(*a)
        except Exception as err:   # noqa: BLE001 - one bad paper must not stop the run
            print(f"  {what}: failed ({err})", flush=True)
            return None

    try:
        # 1. arXiv links for entries that lack one
        need = [p for p in todo if not arxiv_id(p["links"].get("arxiv")) and p.get("type") != "thesis"]
        if need:
            print(f"Looking up {len(need)} titles on arXiv ...", flush=True)
        for p in need:
            entry = careful(p["id"], find_on_arxiv, p)
            if entry:
                link(p, "arxiv", f"https://arxiv.org/abs/{entry['id']}", "arXiv title search")
        save()

        # 2. links named in the arXiv record
        ids = {arxiv_id(p["links"].get("arxiv")): p for p in todo}
        ids.pop(None, None)
        keys = list(ids)
        if keys:
            print(f"Reading {len(keys)} arXiv records ...", flush=True)
        for i in range(0, len(keys), 40):
            for entry in careful("arXiv records", arxiv_entries, {"id_list": ",".join(keys[i:i + 40]), "max_results": 40}) or []:
                p = ids.get(entry["id"])
                for kind, url in (links_from_record(entry, p["title"]) if p else {}).items():
                    link(p, kind, url, "arXiv record")
        save()

        # 3. the paper: its first page (links) and its figures
        print("Reading the papers ..." if keys else "", flush=True)
        for n, p in enumerate(todo, 1):
            aid = arxiv_id(p["links"].get("arxiv"))
            target, rel = OUT / f"{p['id']}.jpg", f"assets/img/pubs/{p['id']}.jpg"
            wants_picture = not args.figures and (args.refresh or not (p.get("image") or target.exists()))
            folder = FIGS / p["id"]
            wants_figures = args.figures and aid and not (folder / "figures.json").exists()
            paper = None
            if aid and (wants_figures or wants_picture or "code" not in p["links"] or "project" not in p["links"]):
                data = careful(p["id"], pdf_bytes, aid)
                paper = careful(p["id"], paper_figures, data) if data else None
            if paper:
                # clickable links first (they are exact), then the text of the page
                refs = github_refs("\n\n".join(paper["first_page_links"]) + "\n\n" + paper["first_page_text"], p["title"])
                for kind, url in refs.items():
                    link(p, kind, url, "first page of the paper")
            page_html = None
            if p["links"].get("project") and ("code" not in p["links"] or wants_picture):
                r = get(p["links"]["project"])
                page_html = r.text if r and "html" in r.headers.get("content-type", "") else None
                if page_html:
                    link(p, "code", careful(p["id"], code_from_project_page, page_html), "button on the project page")
            if p["links"].get("code") and "project" not in p["links"]:
                link(p, "project", careful(p["id"], project_from_repo, p["links"]["code"], p["title"]), "website of the repository")
            save()

            if wants_figures and paper is not None:
                if folder.exists():
                    shutil.rmtree(folder)
                folder.mkdir(parents=True)
                listing = []
                for f in paper["figures"]:
                    name = f"fig-{f['n']:02d}.jpg"
                    tidy(f["image"], 800).save(folder / name, "JPEG", quality=80, optimize=True)
                    listing.append({"n": f["n"], "file": name, "page": f["page"], "caption": f["caption"], "size": list(f["image"].size)})
                if len(listing) < 2:   # too little was recognised: keep the pages themselves, to cut a figure out by hand
                    for i in range(min(paper["pages"], 12)):
                        page = paper["render"][i].render(scale=1.5).to_pil().convert("RGB")
                        page.save(folder / f"page-{i + 1:02d}.jpg", "JPEG", quality=72, optimize=True)
                (folder / "figures.json").write_text(json.dumps({"id": p["id"], "title": p["title"], "arxiv": aid, "figures": listing}, indent=1), encoding="utf-8")
                count["figures"] += len(listing)
                count["papers"] += 1
                print(f"[{n}/{len(todo)}] {p['id']}: {len(listing)} figures", flush=True)
            elif wants_picture:
                im, source = None, ""
                if page_html:
                    im, source = careful(p["id"], image_from_project, page_html, p["links"]["project"]), "project page"
                if im is None and paper and paper["figures"]:
                    im, source = paper["figures"][0]["image"], f"Figure {paper['figures'][0]['n']} of the paper"
                if im is None:
                    print(f"[{n}/{len(todo)}] {p['id']}: no picture found", flush=True)
                    continue
                tidy(im).save(target, "JPEG", quality=84, optimize=True, progressive=True)
                text = add_image(text, p["id"], rel)
                save()
                count["pictures"] += 1
                print(f"[{n}/{len(todo)}] {p['id']}: picture from {source}", flush=True)
    except KeyboardInterrupt:
        print("\nStopped. What was found so far is kept; run again to continue.", flush=True)
        save()
        return 130
    finally:
        save()

    final = yaml.safe_load(text)
    stats = {k: sum(1 for p in final if (p.get("links") or {}).get(k)) for k in ("arxiv", "project", "code")}
    print(f"\nDone. {count['links']} new links. Of {len(final)} publications: {stats['arxiv']} have an arXiv link, "
          f"{stats['code']} a code link, {stats['project']} a project page.")
    if args.figures:
        print(f"{count['figures']} figures of {count['papers']} papers are in pub-figures/.")
    else:
        print(f"{count['pictures']} new pictures in assets/img/pubs/. Look at them before publishing.")
    if args.figures or count["links"]:
        ask = "\nPublish now (links to this branch" + (", figures to the branch pub-figures" if args.figures else "") + ")? [Y/n] "
        if args.yes or (sys.stdin.isatty() and input(ask).strip().lower() in ("", "y", "yes")):
            try:
                publish(args.figures)
            except Exception as err:   # noqa: BLE001
                print(f"   Could not publish: {err}\n   Nothing is lost; fix the problem and run the same command again.")
                return 1
        else:
            print("Not published. Run the same command again when you want to publish; nothing is fetched twice.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
