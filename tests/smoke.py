#!/usr/bin/env python3
"""Lightweight smoke/regression checks for the Hab Productions static site.

Verifies that every local asset referenced by index.html exists, required
SEO/social metadata is present, internal anchors resolve, media elements have
text alternatives, and the CNAME matches the production domain.

Run from the repository root:  python3 tests/smoke.py
"""

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"

LOCAL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:")


class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []          # (attr, url) for src/href/poster/srcset-candidates
        self.ids = []
        self.imgs_missing_alt = 0
        self.gallery_thumbnails = []
        self.videos_missing_label = 0
        self.metas = {}
        self.title = None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "img" and a.get("src", "").startswith("assets/gallery/"):
            self.gallery_thumbnails.append(a)
        if tag == "img" and "alt" not in a:
            self.imgs_missing_alt += 1
        if tag == "video" and not (a.get("aria-label") or a.get("aria-labelledby")):
            self.videos_missing_label += 1
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            key = a.get("property") or a.get("name")
            if key and a.get("content") is not None:
                self.metas[key] = a["content"]
        for attr in ("src", "href", "poster"):
            if a.get(attr):
                self.refs.append((attr, a[attr]))
        if a.get("srcset"):
            for candidate in a["srcset"].split(","):
                url = candidate.strip().split(" ")[0]
                if url:
                    self.refs.append(("srcset", url))

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title = (self.title or "") + data


def main():
    failures = []

    html = INDEX.read_text(encoding="utf-8")
    parser = SiteParser()
    parser.feed(html)

    # 1. Every local asset reference resolves to a file.
    missing = []
    for attr, url in parser.refs:
        if url.startswith("#") or url.startswith(LOCAL_SCHEMES):
            continue
        path = urlparse(url).path.lstrip("/")
        if not path:
            continue
        if not (ROOT / path).exists():
            missing.append(f"{attr} -> {url}")
    if missing:
        failures.append("missing asset files:\n  " + "\n  ".join(missing))

    # 2. Internal fragment links have matching ids.
    ids = set(parser.ids)
    if len(ids) != len(parser.ids):
        dupes = {i for i in ids if parser.ids.count(i) > 1}
        failures.append(f"duplicate id attributes: {sorted(dupes)}")
    for attr, url in parser.refs:
        if url.startswith("#") and url[1:] and url[1:] not in ids:
            failures.append(f"broken anchor {url} ({attr})")

    # 3. Required metadata for SEO/social sharing.
    required_meta = [
        "description",
        "og:title", "og:description", "og:url", "og:image",
        "twitter:card",
    ]
    for key in required_meta:
        if key not in parser.metas:
            failures.append(f"missing meta: {key}")
    if "canonical" not in html:
        failures.append("missing <link rel=\"canonical\">")

    # 4. Media accessibility basics.
    if parser.imgs_missing_alt:
        failures.append(f"{parser.imgs_missing_alt} <img> without alt")
    if parser.videos_missing_label:
        failures.append(f"{parser.videos_missing_label} <video> without accessible name")

    # Gallery thumbnails must start loading before visitors scroll to them.
    if len(parser.gallery_thumbnails) != 13:
        failures.append("expected all 13 gallery photographs")
    for thumb in parser.gallery_thumbnails:
        if thumb.get("loading") != "eager" or not thumb["src"].endswith("-720.webp") or thumb.get("srcset"):
            failures.append(f"gallery thumbnail not lightweight/eager: {thumb['src']}")

    # 5. CNAME matches the production domain.
    cname = (ROOT / "CNAME").read_text(encoding="utf-8").strip()
    if cname != "hab.productions":
        failures.append(f"CNAME is {cname!r}, expected 'hab.productions'")

    if failures:
        print("FAIL")
        for f in failures:
            print(f" - {f}")
        return 1

    print(f"PASS: {len(parser.refs)} asset references OK, "
          f"{len(ids)} unique ids, metadata present, CNAME={cname}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
