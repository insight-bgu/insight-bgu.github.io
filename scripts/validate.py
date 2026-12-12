#!/usr/bin/env python3
"""Check the files in data/ before building.

Run directly (python scripts/validate.py) or via `python build.py --check`.
Every message names the file and the entry, so it can be fixed without reading this script.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

PUB_TYPES = {"conference", "journal", "workshop", "preprint", "thesis", "patent"}
LINK_KEYS = {"paper", "arxiv", "pdf", "openreview", "project", "code", "data", "model", "video", "slides", "poster"}
URL = re.compile(r"^(https?://|mailto:)\S+$")
REMOTE = re.compile(r"^(https?:)?//")


def _date_ok(value) -> bool:
    if isinstance(value, dt.date):
        return True
    if isinstance(value, int):
        return 1990 <= value <= 2100
    if isinstance(value, str):
        m = re.fullmatch(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", value.strip())
        if not m:
            return False
        month = int(m.group(2)) if m.group(2) else 1
        day = int(m.group(3)) if m.group(3) else 1
        try:
            dt.date(int(m.group(1)), month, day)
        except ValueError:
            return False
        return True
    return False


def _local_file(root: Path, path, where: str, errors: list) -> None:
    if not path or not isinstance(path, str) or REMOTE.match(path):
        return
    if not (root / path.lstrip("/")).is_file():
        errors.append(f"{where}: file not found: {path}")


def _links(links, where: str, errors: list, allowed: set | None = None) -> None:
    if links is None:
        return
    if not isinstance(links, dict):
        errors.append(f"{where}: links must be a mapping like {{arxiv: https://...}}")
        return
    for key, value in links.items():
        if allowed is not None and key not in allowed:
            errors.append(f"{where}: unknown link type '{key}' (use one of: {', '.join(sorted(allowed))})")
        if not isinstance(value, str) or not URL.match(value):
            errors.append(f"{where}: link '{key}' is not a full URL: {value!r}")


def _plain_http(node, where: str, errors: list) -> None:
    """Links in data/ are written with https://, so that nobody lands on an unencrypted page."""
    if isinstance(node, str):
        for found in re.findall(r"http://[^\s)\]>\"']+", node):
            errors.append(f"{where}: {found} is a plain http link: write it with https:// "
                          f"(if that site has no https, leave the link out)")
    elif isinstance(node, dict):
        for key, value in node.items():
            _plain_http(value, f"{where}.{key}", errors)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            _plain_http(value, f"{where}[{i}]", errors)


def check(data: dict, root: Path) -> list[str]:
    errors: list[str] = []
    for name, content in data.items():
        if name == "site" and isinstance(content, dict):   # its own address comes from GitHub and may be http for a while
            content = {k: v for k, v in content.items() if k not in ("url", "sites")}
        _plain_http(content, f"{name}.yml", errors)

    site = data.get("site")
    if not isinstance(site, dict):
        return ["data/site.yml is missing or empty"]
    for key in ("title", "description", "url", "kind", "nav"):
        if not site.get(key):
            errors.append(f"site.yml: '{key}' is required")
    if site.get("url") and not URL.match(str(site["url"])):
        errors.append("site.yml: 'url' must be a full URL such as https://example.github.io")

    _local_file(root, (site.get("brand") or {}).get("mark"), "site.yml: brand.mark", errors)
    _local_file(root, (site.get("brand") or {}).get("logo_compact"), "site.yml: brand.logo_compact", errors)
    _local_file(root, (site.get("footer") or {}).get("logo"), "site.yml: footer.logo", errors)
    _local_file(root, (site.get("institution") or {}).get("logo"), "site.yml: institution.logo", errors)
    _local_file(root, (site.get("institution") or {}).get("logo_negative"), "site.yml: institution.logo_negative", errors)
    institution = site.get("institution") or {}
    if institution.get("in_header") and not (institution.get("logo") and institution.get("url") and institution.get("name")):
        errors.append("site.yml: institution.in_header needs institution.name, institution.url and institution.logo")
    night = site.get("night")
    if night is not None:
        hours = [night.get("from"), night.get("until")] if isinstance(night, dict) else []
        if len(hours) != 2 or not all(isinstance(h, int) and not isinstance(h, bool) and 0 <= h <= 23 for h in hours) or hours[0] == hours[1]:
            errors.append("site.yml: night must be two different whole hours from 0 to 23, for example {from: 19, until: 7}")
    mosaic = site.get("mosaic") or {}
    if mosaic.get("tones_dark") and len(mosaic["tones_dark"]) != len(mosaic.get("tones") or []):
        errors.append("site.yml: mosaic.tones_dark must have as many colours as mosaic.tones")

    area_ids = None
    research = data.get("research")
    if research is not None:
        seen = set()
        for i, area in enumerate(research.get("areas") or []):
            where = f"research.yml: areas[{i}] ({area.get('id', '?')})"
            for key in ("id", "title", "summary"):
                if not area.get(key):
                    errors.append(f"{where}: '{key}' is required")
            if area.get("id") in seen:
                errors.append(f"{where}: duplicate id")
            seen.add(area.get("id"))
        area_ids = seen

    org_ids = None
    if data.get("orgs") is not None:
        org_ids = set()
        for i, org in enumerate(data["orgs"]):
            where = f"orgs.yml: [{i}] ({org.get('id', '?')})"
            for key in ("id", "name", "short"):
                if not org.get(key):
                    errors.append(f"{where}: '{key}' is required")
            if org.get("id") in org_ids:
                errors.append(f"{where}: duplicate id")
            org_ids.add(org.get("id"))
            _local_file(root, org.get("logo"), where, errors)
            if org.get("url") and not URL.match(org["url"]):
                errors.append(f"{where}: url is not a full URL")

    for i, item in enumerate(data.get("news") or []):
        where = f"news.yml: item {i + 1}"
        if not isinstance(item, dict):
            errors.append(f"{where}: must have 'date' and 'text'")
            continue
        if not _date_ok(item.get("date")):
            errors.append(f"{where}: date must be 2026, \"2026-02\" or 2026-02-14 (got {item.get('date')!r})")
        if not item.get("text") or not isinstance(item["text"], str):
            errors.append(f"{where}: 'text' is required")
        _local_file(root, item.get("image"), where, errors)

    seen_ids: set = set()
    for i, pub in enumerate(data.get("publications") or []):
        where = f"publications.yml: {pub.get('id', f'entry {i + 1}')}"
        for key in ("id", "title", "authors", "year", "type", "venue"):
            if not pub.get(key):
                errors.append(f"{where}: '{key}' is required")
        if pub.get("id") in seen_ids:
            errors.append(f"{where}: duplicate id")
        seen_ids.add(pub.get("id"))
        if pub.get("id") and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", str(pub["id"])):
            errors.append(f"{where}: id must be lowercase letters, digits and hyphens")
        if pub.get("authors") and not (isinstance(pub["authors"], list) and all(isinstance(a, str) for a in pub["authors"])):
            errors.append(f"{where}: authors must be a list of names")
        if pub.get("year") and not isinstance(pub["year"], int):
            errors.append(f"{where}: year must be a number")
        if pub.get("type") and pub["type"] not in PUB_TYPES:
            errors.append(f"{where}: type must be one of {', '.join(sorted(PUB_TYPES))}")
        if area_ids is not None:
            for area in pub.get("areas") or []:
                if area not in area_ids:
                    errors.append(f"{where}: unknown research area '{area}' (see research.yml)")
        _links(pub.get("links"), where, errors, LINK_KEYS)
        _local_file(root, pub.get("image"), where, errors)
        for key in ("summary", "abstract"):
            if pub.get(key) is not None and not (isinstance(pub[key], str) and pub[key].strip()):
                errors.append(f"{where}: '{key}' must be text (or leave the line out)")

    # Questions and answers on the About page: each needs a question and an answer.
    for i, item in enumerate(data.get("faq") or []):
        where = f"faq.yml: question {i + 1}"
        if not isinstance(item, dict) or not item.get("q") or not item.get("a"):
            errors.append(f"{where}: needs 'q' (the question) and 'a' (the answer)")
            continue
        if item.get("needs") not in (None, "supporters"):
            errors.append(f"{where}: 'needs' can only be 'supporters' (the question is shown only while the funders are)")
        more = item.get("more")
        if more is not None and not (isinstance(more, dict) and more.get("label") and more.get("href")):
            errors.append(f"{where}: 'more' needs 'label' and 'href'")

    # Badges and collaborators name organisations from orgs.yml; supporters need a name and a link.
    org_ids = {o.get("id") for o in data.get("orgs") or []}
    everyone = [(data.get("people") or {}).get("head") or {}] + list((data.get("people") or {}).get("members") or [])
    for person in everyone:
        for badge in person.get("badges") or []:
            if badge not in org_ids:
                errors.append(f"people.yml: {person.get('name')}: badge '{badge}' is not an id in orgs.yml")
    for org in data.get("orgs") or []:
        if org.get("wordmark"):
            _local_file(root, org["wordmark"], f"orgs.yml: {org.get('id')}: wordmark", errors)
    for item in site.get("collaborators") or []:
        if item.get("org") not in org_ids or not item.get("text"):
            errors.append(f"site.yml: collaborators: each needs 'org' (an id in orgs.yml) and 'text' ({item.get('org')!r})")
    acc = site.get("accessibility")
    if not isinstance(acc, dict):
        errors.append("site.yml: accessibility is missing (the facts of the accessibility statement)")
    else:
        for key in ("updated", "checked", "about", "visit_title", "visit", "university_statement"):
            if not str(acc.get(key) or "").strip():
                errors.append(f"site.yml: accessibility.{key} is missing")
        for key in ("updated", "checked"):
            if acc.get(key) and not re.fullmatch(r"\d{1,2} [A-Z][a-z]+ \d{4}", str(acc[key])):
                errors.append(f"site.yml: accessibility.{key} should be a date written like 10 December 2026")
    if site.get("show_supporters") not in (None, True, False):
        errors.append("site.yml: show_supporters must be true or false")
    for item in site.get("supporters") or []:
        if not isinstance(item, dict) or not item.get("name") or not item.get("url"):
            errors.append(f"site.yml: supporters: each needs 'name' and 'url' ({item!r})")
        elif item.get("logo"):
            _local_file(root, item["logo"], f"site.yml: supporters: {item['name']}", errors)

    # Two people whose names give the same author spelling would share each other's papers.
    people = data.get("people") or {}
    if people.get("members"):
        import seo
        seen_slugs: dict = {}
        claimed: dict = {}
        for person in [people.get("head") or {}] + list(people.get("members") or []):
            if not person.get("name"):
                continue
            slug = seo.slugify(person["name"])
            if slug in seen_slugs:
                errors.append(f"people.yml: {person['name']} and {seen_slugs[slug]} would get the same page address")
            seen_slugs[slug] = person["name"]
            keys = seo.person_keys(person["name"]) | {seo.author_key(a) for a in person.get("author_as") or []}
            used = {seo.author_key(a) for pub in data.get("publications") or [] for a in pub.get("authors") or []}
            for key in keys & used:
                if key in claimed and claimed[key] != person["name"]:
                    errors.append(f"people.yml: {person['name']} and {claimed[key]} both match the author name "
                                  f"'{key[0].upper()}. {key[1]}': add `author_as` to the right one and rename nothing else")
                claimed[key] = person["name"]

    gallery = data.get("gallery")
    if gallery is not None:
        autoplay = gallery.get("autoplay", 0)
        if not isinstance(autoplay, (int, float)) or isinstance(autoplay, bool) or autoplay < 0:
            errors.append("gallery.yml: autoplay must be a number of seconds (0 turns auto-advance off)")
        for i, photo in enumerate(gallery.get("photos") or []):
            where = f"gallery.yml: photos[{i}] ({photo.get('caption', '?')})"
            for key in ("image", "alt", "caption"):
                if not photo.get(key):
                    errors.append(f"{where}: missing `{key}`")
            if photo.get("date") is not None and not _date_ok(photo["date"]):
                errors.append(f"{where}: date must be YYYY, YYYY-MM or YYYY-MM-DD")
            _local_file(root, photo.get("image"), where, errors)

    people = data.get("people")
    if people is not None:
        group_ids = {g.get("id") for g in people.get("groups") or []}
        for i, person in enumerate(people.get("members") or []):
            where = f"people.yml: members[{i}] ({person.get('name', '?')})"
            if not person.get("name"):
                errors.append(f"{where}: 'name' is required")
            if person.get("group") not in group_ids:
                errors.append(f"{where}: group must be one of {', '.join(sorted(g for g in group_ids if g))}")
            _links(person.get("links"), where, errors)
            _local_file(root, person.get("photo"), where, errors)
        for i, person in enumerate(people.get("alumni") or []):
            where = f"people.yml: alumni[{i}] ({person.get('name', '?')})"
            for key in ("name", "degree", "year"):
                if not person.get(key):
                    errors.append(f"{where}: '{key}' is required")
            if person.get("url") and not URL.match(person["url"]):
                errors.append(f"{where}: url is not a full URL")

    cv = data.get("cv")
    if cv is not None:
        for i, pos in enumerate(cv.get("positions") or []):
            where = f"cv.yml: positions[{i}] ({pos.get('title', '?')})"
            for key in ("title", "place", "years"):
                if not pos.get(key):
                    errors.append(f"{where}: '{key}' is required")
            if pos.get("org") and org_ids is not None and pos["org"] not in org_ids:
                errors.append(f"{where}: unknown org '{pos['org']}' (see orgs.yml)")
        for i, edu in enumerate(cv.get("education") or []):
            where = f"cv.yml: education[{i}]"
            for key in ("degree", "place", "years"):
                if not edu.get(key):
                    errors.append(f"{where}: '{key}' is required")
            if edu.get("org") and org_ids is not None and edu["org"] not in org_ids:
                errors.append(f"{where}: unknown org '{edu['org']}' (see orgs.yml)")

    profile = data.get("profile")
    if profile is not None:
        _local_file(root, profile.get("photo"), "profile.yml: photo", errors)
        _local_file(root, profile.get("cv_pdf"), "profile.yml: cv_pdf", errors)
        for i, role in enumerate(profile.get("roles") or []):
            if role.get("org") and org_ids is not None and role["org"] not in org_ids:
                errors.append(f"profile.yml: roles[{i}]: unknown org '{role['org']}' (see orgs.yml)")
        for i, link in enumerate(profile.get("links") or []):
            if not link.get("label") or not URL.match(str(link.get("url", ""))):
                errors.append(f"profile.yml: links[{i}]: needs a label and a full URL")

    return errors


if __name__ == "__main__":
    import yaml

    root = Path(__file__).resolve().parent.parent
    loaded = {}
    for path in sorted((root / "data").glob("*.yml")):
        loaded[path.stem] = yaml.safe_load(path.read_text(encoding="utf-8"))
    found = check(loaded, root)
    for line in found:
        print("- " + line)
    print("Data is valid." if not found else f"{len(found)} problem(s).")
    sys.exit(1 if found else 0)
