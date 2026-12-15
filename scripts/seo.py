"""What search engines and AI assistants read: structured data (JSON-LD), llms.txt, BibTeX,
citation tags and the sitemap.

Everything here is generated from data/ and follows the order and the wording of the visible
pages. There are no hand-tuned weights and nothing that a visitor cannot also see on the site:
if a paper or a person should stand out, change the page (data/), not this file.
"""
from __future__ import annotations

import html
import re
import struct
from pathlib import Path

SCHEMA = "https://schema.org"


# ---------------------------------------------------------------- small helpers

def slugify(name: str) -> str:
    name = re.sub(r"^(Prof\.|Dr\.)\s*", "", name.strip())
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def plain(text) -> str:
    """Markdown-ish text -> plain text ([label](url) -> label, **bold** / *italic* -> text)."""
    text = str(text or "")
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"(\*\*|\*|`)", "", text)
    return re.sub(r"\s+", " ", text).strip()


_TEX_SYMBOLS = {
    "times": "×", "approx": "≈", "sim": "~", "pm": "±", "cdot": "·", "le": "≤", "leq": "≤", "ge": "≥",
    "geq": "≥", "neq": "≠", "to": "→", "rightarrow": "→", "ldots": "…", "dots": "…", "infty": "∞",
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "theta": "θ", "lambda": "λ",
    "mu": "μ", "sigma": "σ", "tau": "τ", "phi": "φ", "omega": "ω", "ell": "ℓ",
}
_TEX_WRAPPERS = ("emph", "textbf", "textit", "textsc", "texttt", "textrm", "text", "underline", "mathrm",
                 "mathbf", "mathit", "mathcal", "mathbb", "mbox")
_SUBSCRIPT = str.maketrans("0123456789+-", "₀₁₂₃₄₅₆₇₈₉₊₋")
_SUPERSCRIPT = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def detex(text) -> str:
    """An abstract copied from arXiv -> plain text: LaTeX markup such as \\emph{...}, \\url{...} and
    $6.8\\times$ becomes the words and symbols it stands for. Commands it does not know are dropped."""
    text = str(text or "")
    if "\\" not in text and "$" not in text:
        return re.sub(r"\s+", " ", text).strip()

    def href(match):
        target, label = match.group(1), match.group(2).strip()
        if not label or "\\" in label or re.fullmatch(r"(this )?(https?|link|url|here)( url)?", label, re.I):
            return target
        return f"{label} ({target})"

    text = re.sub(r"\\href\{([^{}]*)\}\{((?:[^{}]|\{[^{}]*\})*)\}", href, text)
    text = re.sub(r"\\url\{([^{}]*)\}", r"\1", text)
    wrapper = re.compile(r"\\(?:" + "|".join(_TEX_WRAPPERS) + r")\{([^{}]*)\}")
    while wrapper.search(text):
        text = wrapper.sub(r"\1", text)
    text = re.sub(r"\\([%&_#$])", r"\1", text)
    text = re.sub(r"\\[ ,;:!]|\\\\", " ", text)             # "vs.\ high", thin spaces, line breaks
    text = re.sub(r"\\([a-zA-Z]+)(?![a-zA-Z])", lambda m: _TEX_SYMBOLS.get(m.group(1), m.group(0)), text)
    text = re.sub(r"\\(dim|log|exp|max|min|sum|arg)(?![a-zA-Z])", r"\1", text)
    text = re.sub(r"_\{([0-9+\-]+)\}|_([0-9])", lambda m: (m.group(1) or m.group(2)).translate(_SUBSCRIPT), text)
    text = re.sub(r"\^\{([0-9+\-]+)\}|\^([0-9])", lambda m: (m.group(1) or m.group(2)).translate(_SUPERSCRIPT), text)
    text = re.sub(r"(?<![\\\w])\$([^$]{1,80})\$", r"\1", text)     # $...$ around short inline maths
    text = re.sub(r"\\[a-zA-Z]+(\[[^\]]*\])?(\{[^{}]*\})*", "", text)   # anything still unknown
    text = re.sub(r"×\s+(?=\d)", "×", text)
    text = re.sub(r"(?<=\d)\s+%", "%", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def clip(text: str, limit: int = 160) -> str:
    """Shorten to a whole word within `limit` characters (for meta descriptions)."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:. ")
    return cut + "…"


def image_size(path: Path):
    """(width, height) of a PNG, JPEG, GIF or WebP file, or None. No imaging library needed."""
    try:
        with path.open("rb") as fh:
            head = fh.read(32)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                return struct.unpack(">II", head[16:24])
            if head[:6] in (b"GIF87a", b"GIF89a"):
                return struct.unpack("<HH", head[6:10])
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                fh.seek(0)
                blob = fh.read(64)
                if blob[12:16] == b"VP8X":
                    w = int.from_bytes(blob[24:27], "little") + 1
                    h = int.from_bytes(blob[27:30], "little") + 1
                    return w, h
                if blob[12:16] == b"VP8 ":
                    w, h = struct.unpack("<HH", blob[26:30])
                    return w & 0x3FFF, h & 0x3FFF
                if blob[12:16] == b"VP8L":
                    bits = int.from_bytes(blob[21:25], "little")
                    return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
                return None
            if head[:2] == b"\xff\xd8":
                fh.seek(2)
                while True:
                    byte = fh.read(1)
                    while byte and byte != b"\xff":
                        byte = fh.read(1)
                    while byte == b"\xff":
                        byte = fh.read(1)
                    if not byte:
                        return None
                    marker = byte[0]
                    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                        continue
                    size = struct.unpack(">H", fh.read(2))[0]
                    if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                        fh.read(1)
                        h, w = struct.unpack(">HH", fh.read(4))
                        return w, h
                    fh.seek(size - 2, 1)
    except (OSError, struct.error):
        return None
    return None


# ---------------------------------------------------------------- people <-> author names

def _norm(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def author_key(author: str):
    """'D. Ben-Ami' -> ('d', 'benami'); 'K. S. I. Mantri' -> ('k', 'mantri')."""
    tokens = author.replace(".", ". ").split()
    initials = [t for t in tokens if re.fullmatch(r"[A-Z]\.", t)]
    rest = [t for t in tokens if not re.fullmatch(r"[A-Z]\.", t)]
    return (initials[0][0].lower() if initials else "", _norm("".join(rest)))


def person_keys(name: str) -> set:
    """Every (first initial, surname) reading of a full name: 'Dan Ben Ami' -> d|benami, d|ami."""
    tokens = re.sub(r"^(Prof\.|Dr\.)\s*", "", name).split()
    return {(tokens[0][0].lower(), _norm("".join(tokens[k:]))) for k in range(1, len(tokens))}


def build_roster(people: dict | None) -> dict:
    """author key -> person record, for the head, current members and alumni of the lab.

    A person can list other spellings in people.yml as `author_as: ["D. Ben-Ami"]`.
    """
    roster: dict = {}
    if not people:
        return roster

    def add(record: dict, source: dict):
        keys = person_keys(source["name"])
        for alias in source.get("author_as") or []:
            keys.add(author_key(alias))
        for key in keys:
            roster.setdefault(key, record)

    head = people.get("head")
    if head:
        name = re.sub(r"^(Prof\.|Dr\.)\s*", "", head["name"])
        site_url = (head.get("links") or {}).get("website")
        add({"kind": "head", "name": name, "label": "Principal Investigator", "url": site_url, "path": None, "source": head}, head)
    for member in people.get("members") or []:
        add({"kind": "member", "name": member["name"], "label": member.get("role"), "url": None,
             "path": f"team/{slugify(member['name'])}/", "source": member}, member)
    for alum in people.get("alumni") or []:
        add({"kind": "alum", "name": alum["name"], "label": "Alumnus", "url": alum.get("url"), "path": None, "source": alum}, alum)
    return roster


# ---------------------------------------------------------------- publications

def arxiv_id(pub: dict):
    link = (pub.get("links") or {}).get("arxiv") or ""
    found = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}|[a-z\-]+/[0-9]{7})", link)
    return found.group(1) if found else None


def doi(pub: dict):
    for url in (pub.get("links") or {}).values():
        found = re.search(r"doi\.org/(10\.[^\s?#]+)", url or "")
        if found:
            return found.group(1)
    return None


def _bib_escape(text: str) -> str:
    return re.sub(r"([&%#_])", r"\\\1", text)


def _bib_author(author: str) -> str:
    tokens = author.replace(".", ". ").split()
    initials = [t for t in tokens if re.fullmatch(r"[A-Z]\.", t)]
    rest = [t for t in tokens if not re.fullmatch(r"[A-Z]\.", t)]
    return f"{' '.join(rest)}, {' '.join(initials)}" if initials else author


def bibtex(pub: dict) -> str:
    """A BibTeX entry built from the fields in publications.yml (the venue is the site's short form)."""
    first = _norm(author_key(pub["authors"][0])[1]) or "paper"
    skip = {"a", "an", "the", "on", "of", "for", "to", "in", "and", "with", "via", "from", "is", "are", "do", "does", "have", "i", "you"}
    words = [w for w in re.findall(r"[A-Za-z0-9]+", pub["title"]) if w.lower() not in skip]
    key = f"{first}{pub['year']}{(words[0] if words else '').lower()}"
    venue = pub.get("venue") or ""
    # "CVPR 2026" -> booktitle "CVPR"; the year has its own field
    venue_name = re.sub(rf",?\s*{pub['year']}\s*$", "", venue).strip() or venue
    kind = pub.get("type")
    fields = [("title", "{" + _bib_escape(pub["title"]) + "}"), ("author", " and ".join(_bib_author(a) for a in pub["authors"]))]
    if kind in ("conference", "workshop"):
        entry = "inproceedings"
        fields.append(("booktitle", _bib_escape(venue_name)))
    elif kind == "journal":
        entry = "article"
        fields.append(("journal", _bib_escape(venue_name)))
    elif kind == "thesis":
        entry = "phdthesis"
        fields.append(("school", _bib_escape(venue_name)))
    else:
        entry = "misc"
        if venue_name and kind != "preprint":
            fields.append(("howpublished", _bib_escape(venue_name)))
    fields.append(("year", str(pub["year"])))
    aid = arxiv_id(pub)
    if aid:
        fields += [("eprint", aid), ("archivePrefix", "arXiv")]
    d = doi(pub)
    if d:
        fields.append(("doi", d))
    links = pub.get("links") or {}
    url = links.get("paper") or links.get("arxiv") or links.get("openreview") or links.get("pdf")
    if url:
        fields.append(("url", url))
    if pub.get("note"):
        fields.append(("note", _bib_escape(pub["note"])))
    width = max(len(k) for k, _ in fields)
    body = ",\n".join(f"  {k.ljust(width)} = {{{v}}}" for k, v in fields)
    return f"@{entry}{{{key},\n{body}\n}}"


def join_names(names: list) -> str:
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def pub_description(pub: dict) -> str:
    """The sentence used where a paper has no hand-written summary (meta description, llms.txt)."""
    text = pub.get("summary") or ""
    if text:
        return plain(text)
    out = f"{pub['title']}. {join_names(pub['authors'])}. {pub.get('venue', pub['year'])}."
    if pub.get("note"):
        out += f" {pub['note']}."
    return out


def citation_tags(pub: dict, canonical: str) -> list:
    """Highwire Press tags, read by Google Scholar, Zotero and other reference tools."""
    tags = [("citation_title", pub["title"])]
    tags += [("citation_author", _bib_author(a)) for a in pub["authors"]]
    tags.append(("citation_publication_date", str(pub["year"])))
    venue = re.sub(rf",?\s*{pub['year']}\s*$", "", pub.get("venue") or "").strip()
    kind = pub.get("type")
    if kind == "journal":
        tags.append(("citation_journal_title", venue))
    elif kind in ("conference", "workshop"):
        tags.append(("citation_conference_title", venue))
    elif kind == "thesis":
        tags.append(("citation_dissertation_institution", venue))
    aid = arxiv_id(pub)
    if aid:
        tags += [("citation_arxiv_id", aid), ("citation_pdf_url", f"https://arxiv.org/pdf/{aid}")]
    elif (pub.get("links") or {}).get("pdf"):
        tags.append(("citation_pdf_url", pub["links"]["pdf"]))
    d = doi(pub)
    if d:
        tags.append(("citation_doi", d))
    tags.append(("citation_abstract_html_url", canonical))
    return tags


# ---------------------------------------------------------------- JSON-LD

class Schema:
    """Builds the JSON-LD graph of each page from the same data the templates use."""

    def __init__(self, site, data, base_url, publications, areas, roster, modified, asset_size):
        self.site, self.data, self.base = site, data, base_url.rstrip("/")
        self.publications, self.areas, self.roster = publications, areas, roster
        self.modified = modified
        self.asset_size = asset_size
        self.cfg = site.get("schema") or {}
        self.lab = site.get("kind") == "lab"
        self.site_id = self.base + "/#website"
        if self.lab:
            self.owner_id = self.base + "/#organization"
            head = (data.get("people") or {}).get("head") or {}
            head_site = ((head.get("links") or {}).get("website") or "").rstrip("/")
            self.head_id = head_site + "/#person" if head_site else self.base + "/#head"
        else:
            self.owner_id = self.base + "/#person"
            lab_url = ((site.get("lab") or {}).get("url") or "").rstrip("/")
            self.lab_org_id = lab_url + "/#organization" if lab_url else None

    # -- shared bits
    def has_page(self, path: str) -> bool:
        return path in (self.site.get("page_paths") or [])

    def abs(self, path: str) -> str:
        if re.match(r"^https?://", path or ""):
            return path
        return f"{self.base}/{(path or '').lstrip('/')}"

    def image(self, path: str):
        if not path:
            return None
        node = {"@type": "ImageObject", "url": self.abs(path)}
        size = self.asset_size(path)
        if size:
            node["width"], node["height"] = size
        return node

    def website(self) -> dict:
        return {"@type": "WebSite", "@id": self.site_id, "url": self.base + "/", "name": self.site["title"],
                "description": plain(self.site["description"]), "inLanguage": "en",
                "publisher": {"@id": self.owner_id}}

    def breadcrumbs(self, canonical: str, title: str, crumbs: list) -> dict:
        items = [("Home", self.base + "/")] + [(label, self.abs(path)) for label, path in crumbs] + [(title, canonical)]
        return {"@type": "BreadcrumbList", "@id": canonical + "#breadcrumb",
                "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": name, "item": url}
                                    for i, (name, url) in enumerate(items)]}

    # -- the lab
    def university(self) -> dict:
        parent = self.cfg.get("parent") or {}
        node = {"@type": "CollegeOrUniversity", "name": parent.get("name") or (self.site.get("institution") or {}).get("name")}
        if parent.get("url"):
            node["url"] = parent["url"]
        if parent.get("same_as"):
            node["sameAs"] = parent["same_as"]
        return node

    def head_person(self, full: bool = False) -> dict:
        head = (self.data.get("people") or {}).get("head") or {}
        name = re.sub(r"^(Prof\.|Dr\.)\s*", "", head.get("name", ""))
        node = {"@type": "Person", "@id": self.head_id, "name": name}
        if head.get("name", "").startswith("Prof."):
            node["honorificPrefix"] = "Prof."
        links = head.get("links") or {}
        if links.get("website"):
            node["url"] = links["website"]
        if full:
            node["jobTitle"] = "Principal Investigator of the INSIGHT Lab"
            node["description"] = plain(head.get("role"))
            if head.get("photo"):
                node["image"] = self.abs(head["photo"])
            node["worksFor"] = [{"@id": self.owner_id}] + self.badge_orgs(head)
            same = [v for k, v in links.items() if k not in ("email", "website") and v]
            if same:
                node["sameAs"] = same
        return node

    def member_person(self, member: dict, full: bool = False) -> dict:
        path = f"team/{slugify(member['name'])}/"
        node = {"@type": "Person", "@id": self.abs(path) + "#person", "name": member["name"], "url": self.abs(path)}
        if member.get("role"):
            node["jobTitle"] = plain(member["role"])
        if full:
            if member.get("topic"):
                node["description"] = plain(member["topic"])
            if member.get("photo"):
                node["image"] = self.abs(member["photo"])
            links = member.get("links") or {}
            same = [v for k, v in links.items() if k != "email" and v]
            if same:
                node["sameAs"] = same
            node["affiliation"] = {"@id": self.owner_id}
            node["memberOf"] = {"@id": self.owner_id}
            if member.get("badges"):
                node["worksFor"] = self.badge_orgs(member)
        return node

    def badge_orgs(self, person: dict) -> list:
        """A person's other workplaces (people.yml: badges), as organisations."""
        orgs = {o["id"]: o for o in self.data.get("orgs") or []}
        out = []
        for badge in person.get("badges") or []:
            org = orgs.get(badge)
            if org:
                out.append({"@type": "Organization", "name": org["name"], "url": org.get("url")})
        return out

    def organization(self, full: bool = False) -> dict:
        site, cfg = self.site, self.cfg
        node = {"@type": "ResearchOrganization", "@id": self.owner_id, "name": site["title"], "url": self.base + "/"}
        if not full:
            return node
        names = [n for n in ([site.get("full_name")] + list(cfg.get("alternate_names") or [])) if n]
        if names:
            node["alternateName"] = names
        node["description"] = plain(site["description"])
        logo = (site.get("brand") or {}).get("mark") or (site.get("brand") or {}).get("logo")
        if logo:
            node["logo"] = self.image(logo)
        if site.get("social_image"):
            node["image"] = self.abs(site["social_image"])
        if cfg.get("founded"):
            node["foundingDate"] = str(cfg["founded"])
        node["founder"] = {"@id": self.head_id}
        node["parentOrganization"] = self.university()
        addr = cfg.get("address")
        if addr:
            node["address"] = {"@type": "PostalAddress", "streetAddress": addr.get("street"), "addressLocality": addr.get("locality"),
                               "postalCode": str(addr.get("postal_code")), "addressCountry": addr.get("country")}
        if (site.get("contact") or {}).get("email"):
            node["email"] = site["contact"]["email"]
        same = [s["url"] for s in site.get("social") or [] if s.get("url")]
        if same:
            node["sameAs"] = same
        if self.areas:
            node["knowsAbout"] = [a["title"] for a in self.areas]
        funders = [{"@type": "GovernmentOrganization", "name": s["name"], "url": s["url"]} for s in site.get("supporters") or [] if isinstance(s, dict)]
        if funders:
            node["funder"] = funders
        people = self.data.get("people") or {}
        members = [{"@id": self.head_id}] + [{"@id": self.abs(f"team/{slugify(m['name'])}/") + "#person"} for m in people.get("members") or []]
        node["member"] = members
        return node

    # -- the person (personal site)
    def org_ref(self, org_id: str) -> dict:
        orgs = {o["id"]: o for o in self.data.get("orgs") or []}
        org = orgs.get(org_id) or {"name": org_id}
        kind = {"bgu": "CollegeOrUniversity", "technion": "CollegeOrUniversity", "insight": "ResearchOrganization"}.get(org_id, "Organization")
        node = {"@type": kind, "name": org["name"]}
        if org.get("url"):
            node["url"] = org["url"]
        if org_id == "insight" and self.lab_org_id:
            node["@id"] = self.lab_org_id
        return node

    def owner_person(self, full: bool = False) -> dict:
        site, cfg = self.site, self.cfg
        profile = self.data.get("profile") or {}
        node = {"@type": "Person", "@id": self.owner_id, "name": profile.get("name") or site["title"], "url": self.base + "/"}
        if not full:
            return node
        for key, prop in (("given_name", "givenName"), ("family_name", "familyName"), ("job_title", "jobTitle"), ("honorific_prefix", "honorificPrefix")):
            if cfg.get(key):
                node[prop] = cfg[key]
        node["description"] = plain(site["description"])
        if profile.get("photo"):
            node["image"] = self.image(profile["photo"])
        if (site.get("contact") or {}).get("email"):
            node["email"] = site["contact"]["email"]
        if cfg.get("works_for"):
            node["worksFor"] = [self.org_ref(o) for o in cfg["works_for"]]
            node["affiliation"] = node["worksFor"]
        if cfg.get("alumni_of"):
            node["alumniOf"] = [self.org_ref(o) for o in cfg["alumni_of"]]
        if profile.get("interests"):
            node["knowsAbout"] = list(profile["interests"])
        awards = [plain(a.get("text")) + (f" ({a['years']})" if a.get("years") else "") for a in (self.data.get("cv") or {}).get("awards") or []]
        if awards:
            node["award"] = awards
        same = [l["url"] for l in profile.get("links") or [] if l.get("url") and not l["url"].startswith("mailto:")]
        if same:
            node["sameAs"] = same
        return node

    # -- papers
    def author_node(self, entry: dict) -> dict:
        person = entry.get("person")
        if self.lab and person:
            if person["kind"] == "head":
                return {"@type": "Person", "@id": self.head_id, "name": person["name"], "url": person.get("url")}
            if person["kind"] == "member":
                return {"@type": "Person", "@id": self.abs(person["path"]) + "#person", "name": person["name"], "url": self.abs(person["path"])}
            node = {"@type": "Person", "name": person["name"]}
            if person.get("url"):
                node["url"] = person["url"]
            return node
        if not self.lab and entry.get("bold"):
            return {"@type": "Person", "@id": self.owner_id, "name": (self.data.get("profile") or {}).get("name") or entry["name"]}
        return {"@type": "Person", "name": entry["name"]}

    def article(self, pub: dict, url: str, full: bool = True) -> dict:
        kind = {"thesis": "Thesis"}.get(pub.get("type"), "ScholarlyArticle")
        node = {"@type": kind, "@id": url + "#article", "name": pub["title"], "headline": clip(pub["title"], 110),
                "author": [self.author_node(a) for a in pub["author_list"]], "datePublished": str(pub["year"]), "url": url}
        links = pub.get("links") or {}
        same = [links[k] for k in ("arxiv", "paper", "openreview", "pdf") if links.get(k)]
        if same:
            node["sameAs"] = same
        if not full:
            return node
        node["inLanguage"] = "en"
        node["mainEntityOfPage"] = url
        venue = pub.get("venue")
        if venue and pub.get("type") in ("conference", "workshop", "journal"):
            node["isPartOf"] = {"@type": "Periodical" if pub["type"] == "journal" else "CreativeWorkSeries", "name": venue}
        text = pub.get("abstract") or pub.get("summary")
        if text:
            node["abstract"] = plain(text)
        node["description"] = pub_description(pub)
        if pub.get("image"):
            node["image"] = self.image(pub["image"])
        titles = {a["id"]: a["title"] for a in self.areas}
        keys = [titles[a] for a in pub.get("areas") or [] if a in titles]
        if keys:
            node["keywords"] = ", ".join(keys)
            node["about"] = keys
        if links.get("code"):
            node["workExample"] = {"@type": "SoftwareSourceCode", "codeRepository": links["code"]}
        if pub.get("note"):
            node["award"] = pub["note"]
        return node

    def paper_url(self, pub: dict) -> str:
        if self.lab:
            return self.abs(pub["path"])
        if pub.get("details_url"):
            return pub["details_url"]
        return pub.get("href") or self.base + "/publications/"

    # -- one page
    def page(self, path: str, title, description: str, crumbs=None, kind: str = "page", subject=None) -> dict:
        """The graph for one page. `path` is the page's address inside the site ('' for the home page)."""
        canonical = f"{self.base}/{path}"
        home = path == ""
        name = title or self.site["title"]
        types = {"about-us/": "AboutPage", "contact-us/": "ContactPage", "publications/": "CollectionPage",
                 "team/": "CollectionPage", "news-events/": "CollectionPage", "news/": "CollectionPage", "talks/": "CollectionPage"}
        page_type = "ProfilePage" if kind in ("member", "profile") else types.get(path, "WebPage")
        page = {"@type": page_type, "@id": canonical + "#webpage", "url": canonical, "name": name,
                "description": clip(plain(description), 300), "isPartOf": {"@id": self.site_id}, "inLanguage": "en"}
        if self.modified:
            page["dateModified"] = self.modified
        graph = [self.website(), page]
        if not home:
            crumb = self.breadcrumbs(canonical, name, crumbs or [])
            page["breadcrumb"] = {"@id": crumb["@id"]}
            graph.append(crumb)

        if self.lab:
            full_org = home or path in ("about-us/", "team/", "contact-us/")
            graph.append(self.organization(full=full_org))
            page["about" if not home else "mainEntity"] = {"@id": self.owner_id}
            people = self.data.get("people") or {}
            if home or path in ("about-us/", "team/"):
                graph.append(self.head_person(full=True))
            if path == "team/":
                graph += [self.member_person(m, full=True) for m in people.get("members") or []]
            elif home:
                graph += [self.member_person(m) for m in people.get("members") or []]
            if path == "publications/":
                page["mainEntity"] = {"@type": "ItemList", "name": "Publications", "numberOfItems": len(self.publications),
                                      "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": self.abs(p["path"]), "name": p["title"]}
                                                          for i, p in enumerate(self.publications)]}
            if path == "about-us/":
                faq = self.data.get("faq") or []
                if faq:
                    graph.append({"@type": "FAQPage", "@id": canonical + "#faq", "mainEntity": [
                        {"@type": "Question", "name": plain(q["q"]), "acceptedAnswer": {"@type": "Answer", "text": plain(q["a"])}} for q in faq]})
            if path == "courses-seminars/":
                for course in (self.data.get("teaching") or {}).get("courses") or []:
                    node = {"@type": "Course", "name": course["title"], "provider": self.university()}
                    if course.get("number"):
                        node["courseCode"] = str(course["number"])
                    if course.get("description"):
                        node["description"] = plain(course["description"])
                    if course.get("level"):
                        node["educationalLevel"] = course["level"]
                    graph.append(node)
            if kind == "paper" and subject:
                article = self.article(subject, canonical)
                page["mainEntity"] = {"@id": article["@id"]}
                graph.append(article)
            if kind == "member" and subject:
                person = self.member_person(subject, full=True)
                page["mainEntity"] = {"@id": person["@id"]}
                page.pop("about", None)
                graph.append(person)
        else:
            graph.append(self.owner_person(full=home or kind == "profile"))
            page["about" if not home else "mainEntity"] = {"@id": self.owner_id}
            # each list is described on the page that shows it: selected work on the home page,
            # every publication on publications/ (or on the home page of a site without that page)
            has_pub_page = self.has_page("publications/")
            listed = None
            if path == "publications/" or (home and not has_pub_page):
                listed = ("#publications", f"Publications of {self.site['title']}", self.publications)
            elif home:
                listed = ("#selected", f"Selected work of {self.site['title']}", [p for p in self.publications if p.get("featured")])
            if listed and listed[2]:
                node = {"@type": "ItemList", "@id": canonical + listed[0], "name": listed[1], "numberOfItems": len(listed[2]),
                        "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": self.article(p, self.paper_url(p), full=False)}
                                            for i, p in enumerate(listed[2])]}
                graph.append(node)
                if not home:
                    page["mainEntity"] = {"@id": node["@id"]}
                    page["about"] = {"@id": self.owner_id}
        return {"@context": SCHEMA, "@graph": graph}


# ---------------------------------------------------------------- llms.txt

def _link(label: str, url: str) -> str:
    return f"[{label}]({url})"


def _authors_text(pub: dict) -> str:
    """Authors as on the paper; lab people by their full name, as on their page."""
    return ", ".join((a["person"]["name"] if a.get("person") else a["name"]) for a in pub["author_list"])


def _pub_line(pub: dict, url: str, long: bool = False) -> str:
    line = f"- {_link(pub['title'], url)}: {_authors_text(pub)}. {pub.get('venue', pub['year'])}."
    if pub.get("note"):
        line += f" {pub['note']}."
    if pub.get("summary"):
        line += " " + plain(pub["summary"])
    if long:
        links = [f"{l['label']}: {l['url']}" for l in pub.get("link_list") or []]
        if links:
            line += " (" + "; ".join(links) + ")"
    return line


def llms_lab(site, data, base, publications, areas, schema: Schema, full: bool) -> str:
    """llms.txt (a map of the site for AI assistants) or, with full=True, llms-full.txt (its content)."""
    base = base.rstrip("/")
    people = data.get("people") or {}
    head = people.get("head") or {}
    out = [f"# {site['title']}", "", "> " + plain(site["description"]), ""]
    for para in site.get("about") or []:
        out += [plain(para), ""]

    out += ["## Key facts", ""]
    head_site = (head.get("links") or {}).get("website")
    role = re.sub(r"^Principal Investigator( \(PI\))?\.\s*", "", plain(head.get("role")))
    out.append(f"- Principal Investigator (PI): {_link(head.get('name', ''), head_site) if head_site else head.get('name', '')}. {role}".rstrip())
    if (site.get("schema") or {}).get("founded"):
        out.append(f"- Founded: {site['schema']['founded']}")
    out.append("- Where: " + ", ".join((site.get("contact") or {}).get("lines") or []))
    for g in people.get("groups") or []:
        members = [m for m in people.get("members") or [] if m.get("group") == g["id"]]
        if members:
            out.append(f"- {g['title']}: {len(members)}")
    out.append(f"- Publications listed on this site: {len(publications)}")
    backers = site.get("backers") or []
    for item in backers:
        out.append("- Supported by: " + plain(item["text"]))
    supporters = [s["name"] for s in site.get("supporters") or [] if isinstance(s, dict)]
    if supporters:
        out.append(("- Also supported by: " if backers else "- Supported by: ") + join_names(["the " + s for s in supporters]))
    if (site.get("contact") or {}).get("email"):
        out.append(f"- Contact: {site['contact']['email']}")
    out.append("")

    out += ["## Research areas", ""]
    for area in areas:
        out.append(f"- {_link(area['title'], base + '/research-areas/#' + area['id'])}: {plain(area['summary'])} ({area['count']} papers)")
    out.append("")
    if full:
        for area in areas:
            out += [f"### {area['title']}", "", plain(area["summary"]), ""]
            for sub in area.get("subtopics") or []:
                out += [f"**{sub['title']}.** {plain(sub['text'])}", ""]

    featured = [p for p in publications if p.get("featured")]
    if featured:
        out += ["## Recent work", "", "The papers shown on the home page.", ""]
        out += [_pub_line(p, base + "/" + p["path"]) for p in featured]
        out.append("")

    out += ["## People", ""]
    if head:
        out.append(f"- {_link(head['name'], head_site) if head_site else head['name']}: {plain(head.get('role'))} {plain(head.get('topic'))}")
    for g in people.get("groups") or []:
        for m in [m for m in people.get("members") or [] if m.get("group") == g["id"]]:
            line = f"- {_link(m['name'], base + '/team/' + slugify(m['name']) + '/')}: {plain(m.get('role'))}."
            if m.get("topic"):
                line += " " + plain(m["topic"])
            out.append(line)
    out.append("")

    out += ["## Pages", ""]
    pages = [("About the lab", "about-us/", "what the lab does, who leads it, where it is, common questions"),
             ("Research areas", "research-areas/", "each area with its sub-topics and recent papers"),
             ("People", "team/", "staff, students and alumni"),
             ("Publications", "publications/", "every paper, with a page for each"),
             ("News", "news-events/", "accepted papers, awards and lab events"),
             ("Teaching", "courses-seminars/", "courses taught by the lab"),
             ("Join us", "join-us/", "open positions and how to apply"),
             ("Contact", "contact-us/", "address and email")]
    out += [f"- {_link(label, base + '/' + path)}: {what}" for label, path, what in pages]
    out.append("")

    if not full:
        out += ["## Optional", "", f"- {_link('Full text of this site', base + '/llms-full.txt')}: areas in detail, every publication, news, teaching and positions", ""]
        return "\n".join(out)

    out += ["## Publications", ""]
    year = None
    for p in publications:
        if p["year"] != year:
            year = p["year"]
            out += ["", f"### {year}", ""]
        out.append(_pub_line(p, base + "/" + p["path"], long=True))
    out.append("")

    news = data.get("news") or []
    if news:
        out += ["## News", ""]
        out += [f"- {n.get('date')}: {plain(n['text'])}" for n in news]
        out.append("")

    courses = (data.get("teaching") or {}).get("courses") or []
    if courses:
        out += ["## Teaching", ""]
        for c in courses:
            line = f"- {c['title']}"
            if c.get("number"):
                line += f" ({c['number']})"
            if c.get("level"):
                line += f", {c['level'].lower()}"
            if c.get("terms"):
                line += f", {', '.join(c['terms'])}"
            if c.get("description"):
                line += ". " + plain(c["description"])
            out.append(line)
        out.append("")

    join = data.get("join") or {}
    if join:
        out += ["## Joining the lab", "", plain(join.get("intro")), ""]
        for pos in join.get("positions") or []:
            out.append(f"- {pos['title']}: " + "; ".join(plain(r) for r in pos.get("requirements") or []))
        out += ["", plain(join.get("apply")), ""]

    faq = data.get("faq") or []
    if faq:
        out += ["## Questions and answers", ""]
        for q in faq:
            out += [f"**{plain(q['q'])}** {plain(q['a'])}", ""]

    alumni = people.get("alumni") or []
    if alumni:
        out += ["## Alumni", ""]
        for a in alumni:
            line = f"- {a['name']}: {a.get('degree')}, {a.get('year')}"
            if a.get("thesis"):
                line += f". {plain(a['thesis'])}"
            if a.get("now"):
                line += f". Now {plain(a['now'])}"
            out.append(line + ".")
        out.append("")
    return "\n".join(out)


def llms_personal(site, data, base, publications, full: bool) -> str:
    base = base.rstrip("/")
    profile = data.get("profile") or {}
    cv = data.get("cv") or {}
    out = [f"# {site['title']}", "", "> " + plain(site["description"]), ""]
    if profile.get("bio_short"):
        out += [plain(profile["bio_short"]), ""]

    out += ["## Key facts", ""]
    for role in profile.get("roles") or []:
        out.append("- " + plain(role["text"]))
    for edu in (cv.get("education") or [])[:1]:
        out.append(f"- {edu['degree']}, {edu['place']} ({edu['years']}). {plain(edu.get('detail'))}".rstrip())
    if profile.get("interests"):
        out.append("- Research interests: " + ", ".join(profile["interests"]))
    for link in profile.get("links") or []:
        if not link["url"].startswith("mailto:"):
            out.append(f"- {link['label']}: {link['url']}")
    if (site.get("contact") or {}).get("email"):
        out.append(f"- Email: {site['contact']['email']}")
    out.append("")

    featured = [p for p in publications if p.get("featured")]
    if featured:
        out += ["## Selected work", ""]
        out += [_pub_line(p, p.get("details_url") or p.get("href") or base + "/") for p in featured]
        out.append("")

    pages = site.get("page_paths") or []
    out += ["## Pages", ""]
    if "publications/" in pages:
        out += [f"- {_link('Home', base + '/')}: about, selected work, latest news, recognition, students, contact",
                f"- {_link('Publications', base + '/publications/')}: all {len(publications)} publications, with links to papers, code and project pages"]
        if "news/" in pages:
            out.append(f"- {_link('News', base + '/news/')}: accepted papers, awards, talks and service")
        if "talks/" in pages:
            out.append(f"- {_link('Invited talks', base + '/talks/')}: lectures and seminars, by year")
    else:
        out.append(f"- {_link('Home', base + '/')}: about, news, selected work, all publications, recognition, invited talks, students")
    out.append(f"- {_link('CV', base + '/cv/')}: positions, education, service, teaching, talks and grants")
    if profile.get("cv_pdf"):
        out.append(f"- {_link('CV (PDF)', base + '/' + profile['cv_pdf'])}")
    lab = site.get("lab") or {}
    if lab.get("url"):
        out.append(f"- {_link(lab.get('name', 'Lab'), lab['url'])}: the research group, its people and its papers")
    out.append("")

    if not full:
        out += ["## Optional", "", f"- {_link('Full text of this site', base + '/llms-full.txt')}: biography, every publication, talks, awards and service", ""]
        return "\n".join(out)

    out += ["## About", ""]
    for para in profile.get("bio") or []:
        out += [plain(para), ""]

    def rows(title, items, fmt):
        if items:
            out.extend([f"## {title}", ""])
            out.extend("- " + fmt(i) for i in items)
            out.append("")

    rows("Positions", cv.get("positions"), lambda i: f"{i['years']}: {i['title']}, {i['place']}" + ("".join(f" {plain(d)}" for d in i["details"]) if i.get("details") else ""))
    rows("Education", cv.get("education"), lambda i: f"{i['years']}: {i['degree']}, {i['place']}. {plain(i.get('detail'))}".rstrip())
    rows("Awards and recognition", cv.get("awards"), lambda i: f"{i['years']}: {plain(i['text'])}")
    rows("Service", cv.get("service"), lambda i: f"{i['label']}: {plain(i['text'])}")
    rows("Invited talks", cv.get("talks"), lambda i: f"{i['years']}: {plain(i['title'])}. {plain(i.get('where'))}")
    rows("Teaching", cv.get("teaching"), lambda i: f"{i['title']}, {i['where']}, {i['terms']}")

    out += ["## Publications", ""]
    year = None
    for p in publications:
        if p["year"] != year:
            year = p["year"]
            out += ["", f"### {year}", ""]
        out.append(_pub_line(p, p.get("details_url") or p.get("href") or base + "/", long=True))
    out.append("")
    news = data.get("news") or []
    if news:
        out += ["## News", ""]
        out += [f"- {n.get('date')}: {plain(n['text'])}" for n in news]
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- sitemap and robots

def sitemap_xml(entries: list, modified: str) -> str:
    """entries: [{'loc': url, 'images': [url, ...]}]"""
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
    for e in entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{html.escape(e['loc'])}</loc>")
        if modified:
            lines.append(f"    <lastmod>{modified}</lastmod>")
        for img in e.get("images") or []:
            lines.append(f"    <image:image><image:loc>{html.escape(img)}</image:loc></image:image>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def robots_txt(base_url: str) -> str:
    return ("# Everyone is welcome to read this site, search engines and AI assistants alike.\n"
            f"# A plain-text map of the site for AI assistants: {base_url}/llms.txt\n"
            "User-agent: *\nAllow: /\n\n"
            f"Sitemap: {base_url}/sitemap.xml\n")
