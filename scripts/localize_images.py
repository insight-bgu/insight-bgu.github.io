#!/usr/bin/env python3
"""Copy remote images into the repository so the site no longer depends on another server.

Some entries in data/ point at images on the previous website (photo:, image:, logo: fields
holding a full URL). This script downloads each one into assets/img/ and rewrites the data
file to use the local copy. Run it once before the old site is switched off.

    python scripts/localize_images.py --dry-run    list what would be downloaded
    python scripts/localize_images.py              download and rewrite data/*.yml
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
FOLDERS = {"photo": "assets/img/people", "image": "assets/img/pubs", "logo": "assets/img/logos"}
REMOTE = re.compile(r"^https?://")


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"^(prof|dr)\.?\s+", "", text.strip().lower())
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "image"


def find(node, found: list) -> None:
    """Collect (field, url, label) for every remote photo/image/logo in a YAML tree."""
    if isinstance(node, dict):
        for key in FOLDERS:
            value = node.get(key)
            if isinstance(value, str) and REMOTE.match(value):
                label = node.get("id") or node.get("name") or node.get("title") or Path(urlparse(value).path).stem
                found.append((key, value, str(label)))
        for value in node.values():
            find(value, found)
    elif isinstance(node, list):
        for value in node:
            find(value, found)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    args = parser.parse_args()

    failures = 0
    total = 0
    for path in sorted(DATA.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        found: list = []
        find(yaml.safe_load(text), found)
        changed = False
        for field, url, label in found:
            total += 1
            ext = Path(urlparse(url).path).suffix.lower() or ".jpg"
            local = f"{FOLDERS[field]}/{slugify(label)}{ext}"
            print(f"{path.name}: {url}\n    -> {local}")
            if args.dry_run:
                continue
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (site image import)"})
                with urllib.request.urlopen(request, timeout=30) as response:
                    payload = response.read()
                if not payload:
                    raise ValueError("empty response")
            except Exception as exc:  # keep going; report at the end
                failures += 1
                print(f"    FAILED: {exc}")
                continue
            target = ROOT / local
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            text = text.replace(url, local, 1)
            changed = True
        if changed:
            path.write_text(text, encoding="utf-8")

    if total == 0:
        print("No remote images found. Everything is already local.")
    elif args.dry_run:
        print(f"\n{total} image(s) would be downloaded.")
    else:
        print(f"\n{total - failures} of {total} image(s) copied into assets/img/." + (f" {failures} failed and still point at the old address." if failures else ""))
        print("Run `python build.py` and check the result before committing.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
