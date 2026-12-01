#!/usr/bin/env python3
"""Build the bilingual static site from src/ into dist/.

    python3 scripts/build.py                                  # local preview and tests
    python3 scripts/build.py --site-url https://cv.example.org/   # adds canonical, hreflang and sitemap

Pages are Jinja2 templates: src/base.html holds the shared layout (head,
header, menu, footer); src/en/*.html and src/de/*.html hold the content of
each page, and files starting with "_" are partials included by several pages
(for example the roles appear on the Experience page and on the CV).
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
ASSETS = ROOT / "assets"
DIST = ROOT / "dist"
LANGS = ("en", "de")
# Order of the main navigation. "cv" is reached from the CV button as well.
PAGES = ("index", "experience", "projects", "cell-to-cloud", "skills", "publications", "cv")
HASHED_ASSETS = ("css/site.css", "css/noscript.css", "js/site.js")
# Only these file types are published from assets/. Anything else (notes, an
# unstripped photo, .DS_Store, Thumbs.db) stays private.
ASSET_TYPES = (".css", ".js", ".woff2", ".txt", ".svg", ".png", ".jpg")
HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")
SAFE_PATH = re.compile(r"/[A-Za-z0-9._~/-]*")


def content_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def page_path(page: str, lang: str) -> str:
    """Site-relative path of a page, e.g. 'de/skills.html' or '' for the English home page."""
    folder = "de/" if lang == "de" else ""
    return folder if page == "index" else f"{folder}{page}.html"


def relative_link(from_lang: str, page: str, lang: str) -> str:
    """Link from any page of `from_lang` to `page` in `lang` (pages of one language share a folder)."""
    target = page_path(page, lang)
    if from_lang == "de":
        return (target[3:] or "./") if target.startswith("de/") else "../" + target
    return target or "./"


def normalise_site_url(url: str) -> str:
    """Return the public address as https://host/path/, rebuilt from its parts.

    The value ends up in robots.txt, the sitemap and every page, so anything
    unusual (whitespace, credentials, ports, queries, odd characters) is refused.
    """
    if not url:
        return ""
    error = SystemExit(f"--site-url must be a plain https:// address such as https://cv.example.org/, got {url!r}")
    if any(c.isspace() or not c.isprintable() for c in url):
        raise error
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise error from None
    host = parts.hostname or ""
    path = parts.path or "/"
    if (parts.scheme != "https" or parts.username is not None or parts.password is not None or port is not None
            or parts.query or parts.fragment or url.endswith(("?", "#"))
            or not HOST.fullmatch(host) or parts.netloc.lower() != host or not SAFE_PATH.fullmatch(path)):
        raise error
    return f"https://{host}{path if path.endswith('/') else path + '/'}"


def looks_like_a_build(folder: Path) -> bool:
    """True for an empty folder or one that holds only what this script writes."""
    expected = {f"{page}.html" for page in PAGES} | {"404.html", "robots.txt", "sitemap.xml", "assets"}
    expected |= {lang for lang in LANGS if lang != "en"}
    names = {child.name for child in folder.iterdir()}
    return not names or ("index.html" in names and names <= expected)


def safe_to_replace(out: Path) -> bool:
    """Only ever delete dist/ or a folder that holds nothing but an earlier build.

    Never the project, anything above it or anything else inside it.
    """
    out = out.resolve()
    if out == DIST and not DIST.is_symlink():
        return True
    if out == ROOT or out in ROOT.parents or ROOT in out.parents:
        return False
    if not out.exists():
        return True
    return out.is_dir() and not out.is_symlink() and looks_like_a_build(out)


def copy_assets(dest: Path) -> None:
    def ignore(folder, names):
        return [name for name in names if name.startswith(".") or
                (not Path(folder, name).is_dir() and Path(name).suffix.lower() not in ASSET_TYPES)]
    shutil.copytree(ASSETS, dest, ignore=ignore)


def build(out: Path = DIST, site_url: str = "") -> Path:
    site_url = normalise_site_url(site_url)
    out = Path(out)
    if not safe_to_replace(out):
        raise SystemExit(f"Refusing to replace {out}: use dist/, a new folder, or a folder that holds only an earlier build")
    if out.exists():
        shutil.rmtree(out)
    copy_assets(out / "assets")

    hashes = {name: content_hash(ASSETS / name) for name in HASHED_ASSETS}
    strings = json.loads((SRC / "strings.json").read_text(encoding="utf-8"))
    env = Environment(
        loader=FileSystemLoader(str(SRC)),
        autoescape=select_autoescape(["html", "xml"]),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )

    for lang in LANGS:
        root = "../" if lang == "de" else ""
        other = "de" if lang == "en" else "en"

        def asset(name, root=root):
            suffix = f"?v={hashes[name]}" if name in hashes else ""
            return f"{root}assets/{name}{suffix}"

        for page in PAGES:
            context = {
                "lang": lang,
                "other_lang": other,
                "page": page,
                "pages": PAGES,
                "s": strings[lang],
                "s_other": strings[other],
                "site_url": site_url,
                "asset": asset,
                "href": lambda target, target_lang=None, lang=lang: relative_link(lang, target, target_lang or lang),
                "absolute": lambda target, target_lang: site_url + page_path(target, target_lang),
            }
            context["m"] = env.get_template("_macros.html").make_module(context)
            html = env.get_template(f"{lang}/{page}.html").render(**context)
            rel = page_path(page, lang)
            dest = out / (rel + "index.html" if rel in ("", "de/") else rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(html, encoding="utf-8")

    def absolute_asset(name):
        suffix = f"?v={hashes[name]}" if name in hashes else ""
        return f"/assets/{name}{suffix}"

    not_found = env.get_template("404.html").render(asset=absolute_asset, en=strings["en"], de=strings["de"])
    (out / "404.html").write_text(not_found, encoding="utf-8")

    robots = "User-agent: *\nAllow: /\n"
    if site_url:
        robots += f"\nSitemap: {site_url}sitemap.xml\n"
        sitemap = env.get_template("sitemap.xml").render(
            pages=PAGES, langs=LANGS, url=lambda page, lang: site_url + page_path(page, lang))
        (out / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (out / "robots.txt").write_text(robots, encoding="utf-8")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=str(DIST), help="output folder (default: dist/); outside the project it must be new, empty or an earlier build")
    parser.add_argument("--site-url", default="", help="public https:// address, used for canonical links and the sitemap")
    args = parser.parse_args(argv)
    out = build(Path(args.out), args.site_url)
    pages = sorted(p.relative_to(out).as_posix() for p in out.rglob("*.html"))
    print(f"Built {len(pages)} pages into {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
