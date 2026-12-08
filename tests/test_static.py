"""Static checks on the built site, its sources and the tooling. Standard library
plus the build's own Jinja2 (html5lib and cfn-lint are optional), so these run in
a few seconds."""

import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse
from xml.etree import ElementTree

import pytest

import build
from conftest import ALL_PAGES, LANGS, PAGE_IDS, PAGES, ROOT, SRC, STRINGS, TEMPLATE, TEST_SITE_URL, page_file, production_csp

LINKEDIN = "https://www.linkedin.com/in/chukwuebuka-william-okafornta-ph-d-b6a5578b/"
EMAIL = "william.okafornta@gmail.com"


class Element:
    def __init__(self, tag, attrs, line):
        self.tag, self.attrs, self.line = tag, dict(attrs), line
        self.text = ""

    def get(self, name, default=None):
        value = self.attrs.get(name, default)
        return default if value is None else value

    def classes(self):
        return self.get("class", "").split()


class Collector(HTMLParser):
    """Flat list of elements plus comments, scripts and text."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.elements, self.comments, self.scripts, self.doctype = [], [], [], None
        self._open = []

    def handle_decl(self, decl):
        self.doctype = decl

    def handle_starttag(self, tag, attrs):
        el = Element(tag, attrs, self.getpos()[0])
        self.elements.append(el)
        if tag not in self.VOID:
            self._open.append(el)

    def handle_endtag(self, tag):
        for i in range(len(self._open) - 1, -1, -1):
            if self._open[i].tag == tag:
                el = self._open.pop(i)
                if tag == "script":
                    self.scripts.append(el)
                break

    def handle_data(self, data):
        for el in self._open:
            el.text += data

    def handle_comment(self, data):
        self.comments.append(data)


def parse(path):
    collector = Collector()
    collector.feed(Path(path).read_text(encoding="utf-8"))
    collector.close()
    return collector


def find(doc, tag=None, **attrs):
    out = []
    for el in doc.elements:
        if tag and el.tag != tag:
            continue
        if all(el.attrs.get(k.rstrip("_").replace("_", "-")) == v for k, v in attrs.items()):
            out.append(el)
    return out


def csp_directives(policy):
    return {d.strip().split()[0]: " ".join(d.strip().split()[1:]) for d in policy.split(";") if d.strip()}


def fmt(template, **values):
    return re.sub(r"\{(\w+)\}", lambda m: str(values[m.group(1)]), template)


@pytest.fixture(scope="module")
def docs(site):
    """Parsed built pages keyed by (page, lang), plus the 404 page under ('404', 'en')."""
    parsed = {(page, lang): parse(site / page_file(page, lang)) for page, lang in ALL_PAGES}
    parsed[("404", "en")] = parse(site / "404.html")
    return parsed


ALL_WITH_404 = ALL_PAGES + [("404", "en")]
IDS_WITH_404 = PAGE_IDS + ["404.html"]


# ---------- Document structure (every page, both languages) ----------

@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_document_basics(docs, key):
    page, lang = key
    doc = docs[key]
    assert doc.doctype and doc.doctype.lower() == "doctype html"
    assert find(doc, "html")[0].get("lang") == STRINGS[lang]["html_lang"]
    assert find(doc, "meta", charset="utf-8")
    viewport = find(doc, "meta", name="viewport")[0].get("content")
    assert "width=device-width" in viewport and "user-scalable=no" not in viewport and "maximum-scale" not in viewport
    title = find(doc, "title")[0].text.strip()
    assert "Okafornta" in title and 30 <= len(title) <= 90, title
    description = find(doc, "meta", name="description")[0].get("content")
    assert 70 <= len(description) <= 160, (len(description), description)


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_html_is_well_formed(site, key):
    html5lib = pytest.importorskip("html5lib")
    path = site / ("404.html" if key[0] == "404" else page_file(*key))
    parser = html5lib.HTMLParser(strict=True, namespaceHTMLElements=False)
    parser.parse(path.read_text(encoding="utf-8"))  # raises on any parse error


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_ids_unique_and_references_resolve(docs, key):
    doc = docs[key]
    ids = [el.get("id") for el in doc.elements if el.get("id")]
    assert len(ids) == len(set(ids)), {i for i in ids if ids.count(i) > 1}
    for el in doc.elements:
        href = el.get("href", "")
        if el.tag == "a" and href.startswith("#"):
            assert href[1:] in ids, f"line {el.line}: broken anchor {href}"
        for attr in ("aria-controls", "aria-describedby", "aria-labelledby", "for"):
            for ref in el.get(attr, "").split():
                assert ref in ids, f"line {el.line}: {attr}={ref} points nowhere"


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_single_h1_and_no_skipped_heading_levels(docs, key):
    headings = [int(el.tag[1]) for el in docs[key].elements if re.fullmatch(r"h[1-6]", el.tag)]
    assert headings.count(1) == 1 and headings[0] == 1, headings
    for previous, current in zip(headings, headings[1:]):
        assert current <= previous + 1, f"heading jumps from h{previous} to h{current}"


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_landmarks_sections_images_forms_and_buttons(docs, key):
    doc = docs[key]
    assert len(find(doc, "main")) == 1 and find(doc, "a", class_="skip")[0].get("href") == "#content"
    for section in find(doc, "section"):
        assert section.get("aria-labelledby"), f"section #{section.get('id')} has no accessible name"
    for img in find(doc, "img"):
        assert img.get("alt", "").strip(), f"line {img.line}: missing alt"
        assert img.get("width") and img.get("height"), f"line {img.line}: missing width/height (layout shift)"
    labelled = {el.get("for") for el in find(doc, "label")}
    for el in doc.elements:
        if el.tag in ("input", "select", "textarea"):
            assert el.get("id") in labelled or el.get("aria-label"), f"line {el.line}: unlabelled {el.tag}"
    for btn in find(doc, "button"):
        assert btn.get("type") in ("button", "submit", "reset"), f"line {btn.line}: button without type"
        assert btn.text.strip() or btn.get("aria-label"), f"line {btn.line}: button without accessible name"
    for nav in find(doc, "nav"):
        assert nav.get("aria-label"), f"line {nav.line}: unnamed navigation landmark"


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_navigation_marks_the_current_page(docs, key):
    page, lang = key
    doc = docs[key]
    current = [a for a in doc.elements if a.tag == "a" and a.get("aria-current") == "page"]
    nav_current = [a for a in current if a.text.strip() == STRINGS[lang]["pages"][page]["nav"]]
    assert len(nav_current) == 1, [a.text for a in current]
    assert len(find(doc, "a", **{"aria-current": "true"})) == 1, "the language switch marks the current language"


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_internal_links_and_assets_exist(site, docs, key):
    page_path = PurePosixPath("404.html" if key[0] == "404" else page_file(*key))
    for el in docs[key].elements:
        for attr in ("src", "href"):
            url = el.get(attr, "")
            if not url or urlparse(url).scheme or url.startswith(("#", "//")):
                continue
            target = url.split("#")[0].split("?")[0]
            resolved = PurePosixPath(target.lstrip("/")) if target.startswith("/") else page_path.parent / target
            parts = []
            for part in resolved.parts:
                if part == "..":
                    assert parts, f"{page_path} line {el.line}: {url} escapes the site root"
                    parts.pop()
                elif part != ".":
                    parts.append(part)
            file = site.joinpath(*parts) if parts else site
            if url.endswith("/") or file.is_dir():
                file = file / "index.html"
            assert file.is_file(), f"{page_path} line {el.line}: {url} does not exist"


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_internal_links_name_a_file_so_the_site_works_from_disk(docs, key):
    """A link to a folder ("./", "de/") only works through a web server; opened from disk the browser
    shows an error. Links therefore name the page file; CloudFront turns /index.html into the clean "/"."""
    for a in find(docs[key], "a"):
        href = a.get("href", "")
        if href and not urlparse(href).scheme and not href.startswith(("#", "mailto:")):
            path = href.split("#")[0].split("?")[0]
            assert path and not path.endswith("/") and path not in (".", ".."), f"line {a.line}: link to a folder {href!r}"


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_html_comments_are_only_section_markers(docs, key):
    for comment in docs[key].comments:
        assert len(comment.strip()) <= 40 and "\n" not in comment.strip(), f"unexpected comment: {comment!r}"


# ---------- English and German twins ----------

def _signature(doc, lang):
    """Structure of a page with everything language-specific removed."""
    out = []
    for el in doc.elements:
        if el.tag in ("html", "title", "meta", "link"):
            continue
        href = el.get("href", "")
        if href and not urlparse(href).scheme and not href.startswith("#"):
            href = "LOCAL"  # relative paths differ between /x.html and /de/x.html by design
        data = tuple(sorted((k, v) for k, v in el.attrs.items() if k.startswith("data-") and k not in ("data-more", "data-less")))
        out.append((el.tag, el.get("id", ""), el.get("class", ""), href, data, el.get("type", ""), el.get("for", "")))
    return out


@pytest.mark.parametrize("page", PAGES)
def test_english_passages_on_german_pages_are_marked(docs, page):
    """WCAG 3.1.2: screen readers switch pronunciation for text marked lang="en"."""
    doc = docs[(page, "de")]
    role = [el for el in doc.elements if el.tag == "p" and el.get("class") == "role"]
    assert len(role) == 1 and role[0].get("lang") == "en", "the English job title in the header"
    for el in doc.elements:
        cls = el.get("class", "")
        if cls == "pub-title":
            assert el.get("lang") == "en", f"line {el.line}: English paper title"
        if cls.startswith("badge") and el.get("lang") is None:
            parent_lang = [p.get("lang") for p in doc.elements if p.line == el.line and p.tag in ("p", "h3") and p.get("lang")]
            assert not parent_lang, f"line {el.line}: a German badge inside an English title needs lang=\"de\""
    english_titles = ("Python for Data Science", "Quantitative Bio-image Analysis", "Deep Learning for Microscopy", "AWS re/Start")
    for el in doc.elements:
        if el.tag == "h3" and el.text.startswith(english_titles):
            assert el.get("lang") == "en", f"line {el.line}: {el.text}"


@pytest.mark.parametrize("page", PAGES)
def test_german_page_mirrors_english_structure(docs, page):
    en, de = _signature(docs[(page, "en")], "en"), _signature(docs[(page, "de")], "de")
    assert len(en) == len(de), f"{page}: {len(en)} elements in English, {len(de)} in German"
    for i, (a, b) in enumerate(zip(en, de)):
        assert a == b, f"{page}: element {i} differs: {a} vs {b}"


def resolve_link(from_file, href):
    """Site-relative file a relative link points to, e.g. ('de/x.html', '../') -> 'index.html'."""
    path = posixpath.normpath(posixpath.join(posixpath.dirname(from_file), href))
    if href.endswith("/"):
        path = "index.html" if path == "." else path + "/index.html"
    return path


@pytest.mark.parametrize("page", PAGES)
def test_language_switch_links_to_the_twin_page(docs, page):
    for lang in LANGS:
        switch = [a for a in docs[(page, lang)].elements if a.tag == "a" and a.get("hreflang")]
        assert sorted(a.get("hreflang") for a in switch) == ["de", "en"]
        for a in switch:
            assert resolve_link(page_file(page, lang), a.get("href")) == page_file(page, a.get("hreflang")), (lang, a.get("href"))
            assert a.get("lang") == a.get("hreflang")


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_page_links_stay_in_the_same_language(docs, key):
    page, lang = key
    for a in find(docs[key], "a"):
        href = a.get("href", "")
        if not href or urlparse(href).scheme or href.startswith("#") or a.get("hreflang"):
            continue
        target = resolve_link(page_file(page, lang), href.split("#")[0])
        if target.endswith(".html"):
            assert target.startswith("de/") == (lang == "de"), f"{page_file(page, lang)}: {href} switches language"


ENGLISH_UI = ["Skip to main content", "opens in a new tab", "Show all details", "Email me", "Last updated",
              "Pause animation", "Showing all", "Experience and education", "Copy email address", "Back to top",
              "Search publications", "First or co-first author", "Print or save as PDF", "Let’s talk", "Bars show"]


@pytest.mark.parametrize("page", PAGES)
def test_german_pages_have_no_untranslated_interface_text(site, page):
    html = (site / page_file(page, "de")).read_text(encoding="utf-8")
    for phrase in ENGLISH_UI:
        assert phrase not in html, f"de/{page}: untranslated '{phrase}'"


def _shape(value):
    if isinstance(value, dict):
        return {k: _shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return ["list", len(value)]
    return type(value).__name__


def test_interface_strings_exist_in_both_languages():
    assert _shape(STRINGS["en"]) == _shape(STRINGS["de"])
    assert set(STRINGS["en"]["pages"]) == set(PAGES)


def test_every_english_template_has_a_german_twin():
    en = sorted(p.name for p in (SRC / "en").glob("*.html"))
    de = sorted(p.name for p in (SRC / "de").glob("*.html"))
    assert en == de
    for page in PAGES:
        assert f"{page}.html" in en


# ---------- Security ----------

@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_no_inline_code_or_styles(docs, key):
    doc = docs[key]
    for el in doc.elements:
        for name in el.attrs:
            assert not name.startswith("on"), f"line {el.line}: inline event handler {name}"
        assert "style" not in el.attrs, f"line {el.line}: inline style attribute (blocked by CSP)"
        for attr in ("href", "src", "action", "formaction"):
            assert not el.get(attr, "").strip().lower().startswith(("javascript:", "data:", "vbscript:")), f"line {el.line}"
    assert not find(doc, "style"), "inline <style> is blocked by the CSP"
    for tag in ("iframe", "object", "embed", "form", "base"):
        assert not find(doc, tag), f"unexpected <{tag}>"
    for script in doc.scripts:
        data_block = script.get("type") in ("application/ld+json", "application/json")
        assert script.get("src") or data_block, f"line {script.line}: inline script"
        if data_block:
            json.loads(script.text)  # data blocks must be valid JSON, never code
            assert "</" not in script.text, "a data block must not be able to close its <script> tag"


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_meta_csp_matches_cloudfront_policy(docs, key):
    expected = csp_directives(production_csp())
    expected.pop("frame-ancestors")  # not allowed in <meta>; sent as an HTTP header only
    meta = [el for el in docs[key].elements if el.tag == "meta" and el.get("http-equiv") == "Content-Security-Policy"]
    assert len(meta) == 1
    assert csp_directives(meta[0].get("content")) == expected


def test_production_csp_is_strict():
    policy = csp_directives(production_csp())
    assert policy["default-src"] == "'none'"
    assert policy["frame-ancestors"] == "'none'"
    for directive, value in policy.items():
        assert "'unsafe-inline'" not in value and "'unsafe-eval'" not in value and "*" not in value, directive


def test_template_hardening():
    text = TEMPLATE.read_text(encoding="utf-8")
    for required in ("BlockPublicAcls: true", "RestrictPublicBuckets: true", "SSEAlgorithm: AES256",
                     "ObjectOwnership: BucketOwnerEnforced", "ViewerProtocolPolicy: redirect-to-https",
                     "OriginAccessControlOriginType: s3", "aws:SecureTransport", "AWS:SourceArn",
                     "MinimumProtocolVersion: TLSv1.2_2021", "StrictTransportSecurity", "FrameOption: DENY",
                     "Runtime: cloudfront-js-2.0", "EventType: viewer-request"):
        assert required in text, required
    assert "WebsiteConfiguration" not in text, "public S3 website hosting must stay disabled"


def test_asset_version_is_part_of_the_cloudfront_cache_key():
    """Pages load site.css?v=<hash>; if CloudFront ignored "v", a deploy could be answered with an old file for a year."""
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "CachePolicyId: !Ref CachePolicy" in text
    assert re.search(r"QueryStringBehavior: whitelist\n\s+QueryStrings: \[v\]", text)


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_external_links_are_https_isolated_and_announced(docs, key):
    lang = key[1]
    new_tab = STRINGS[lang]["new_tab"].strip()
    for a in find(docs[key], "a"):
        href = a.get("href", "")
        if href.startswith(("http://", "https://")):
            assert href.startswith("https://"), f"line {a.line}: insecure link {href}"
            assert a.get("target") == "_blank", f"line {a.line}: external link should open in a new tab"
        if a.get("target") == "_blank":
            rel = a.get("rel", "").split()
            assert "noopener" in rel and "noreferrer" in rel, f"line {a.line}: missing rel=noopener noreferrer"
            assert new_tab in a.text, f"line {a.line}: new-tab links must say so to screen readers"


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_no_third_party_resources(docs, key):
    for el in docs[key].elements:
        if el.tag in ("script", "img", "source", "audio", "video") or (el.tag == "link" and el.get("rel") not in ("canonical", "alternate")):
            url = el.get("src") or el.get("href") or ""
            assert not urlparse(url).scheme and not url.startswith("//"), f"line {el.line}: third-party resource {url}"


@pytest.mark.parametrize("script", ["site.js", "theme.js"])
def test_javascript_avoids_dangerous_sinks(script):
    js = (ROOT / "assets/js" / script).read_text(encoding="utf-8")
    assert '"use strict"' in js
    for pattern in (r"\.innerHTML\b", r"\.outerHTML\b", r"insertAdjacentHTML", r"document\.write",
                    r"\beval\s*\(", r"new\s+Function\s*\(", r"setTimeout\s*\(\s*['\"]", r"setInterval\s*\(\s*['\"]",
                    r"setAttribute\(\s*['\"](style|on\w+|href|src)", r"sessionStorage", r"document\.cookie", r"indexedDB",
                    r"\bfetch\s*\(", r"XMLHttpRequest", r"WebSocket", r"postMessage", r"location\s*=", r"\.src\s*=",
                    r"navigator\.sendBeacon", r"importScripts"):
        assert not re.search(pattern, js), f"{script} uses {pattern}"


def test_browser_storage_holds_only_the_visitors_theme_choice():
    """The one thing the site may store is the theme the visitor picked: no cookies, no tracking.
    Every read must be validated against the two allowed values."""
    uses = []
    for script in ("site.js", "theme.js"):
        js = (ROOT / "assets/js" / script).read_text(encoding="utf-8")
        uses += [(script, m.group(1), m.group(2)) for m in re.finditer(r"localStorage\.(\w+)\(([^)]*)\)", js)]
        assert js.count("localStorage") == len(re.findall(r"localStorage\.(getItem|setItem)\(", js)), script
        if "getItem" in js:
            assert re.search(r'(value|theme) !?={2,3} "light" (&&|\|\|) \1 !?={2,3} "dark"', js), f"{script} must validate what it reads"
    assert uses, "the theme choice is stored"
    for script, method, args in uses:
        assert method in ("getItem", "setItem"), (script, method)
        assert args.startswith('"theme"'), f"{script} stores something other than the theme: {args}"


def test_css_media_blocks_are_not_duplicated():
    css = (ROOT / "assets/css/site.css").read_text(encoding="utf-8")
    queries = re.findall(r"@media\s*([^{]+)\{", css)
    duplicates = {q.strip() for q in queries if queries.count(q) > 1}
    assert not duplicates, f"@media blocks defined twice (later copy silently overrides): {duplicates}"
    sections = re.findall(r"/\* -{5,} (.+?) -{5,} \*/", css)
    assert len(sections) == len(set(sections)), "a stylesheet section appears twice"


def test_css_has_no_remote_imports_and_local_urls_exist():
    for name in ("site.css", "noscript.css"):
        css = (ROOT / "assets/css" / name).read_text(encoding="utf-8")
        assert "@import" not in css
        assert not re.search(r"url\(\s*['\"]?(https?:)?//", css), name
        for url in re.findall(r'url\("?([^")]+)"?\)', css):
            assert (ROOT / "assets/css" / url).resolve().is_file(), f"{name}: {url} does not exist"


def test_portrait_has_no_metadata():
    data = (ROOT / "assets/img/portrait.jpg").read_bytes()
    assert data[:2] == b"\xff\xd8", "not a JPEG"
    i = 2
    while i < len(data) and data[i] == 0xFF and data[i + 1] != 0xDA:
        marker, length = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        assert marker not in (0xE1, 0xED, 0xEB, 0xFE), f"metadata segment 0x{marker:02X} (EXIF/XMP/IPTC/C2PA/comment)"
        i += 2 + length


# ---------- No AI watermarks, prompts, placeholders or private data ----------

FORBIDDEN = re.compile(
    r"chat\s?gpt|openai|claude|anthropic|gemini|copilot|\bllm\b|language model|as an ai|ai[- ]generated|"
    r"generated (by|with)|prompt|lorem ipsum|placeholder text|\btodo\b|\bfixme\b|\bxxx\b|your[- ]handle|"
    r"replace this|add your own|example\.com|insert (your|name)",
    re.I,
)
HIDDEN_CHARS = re.compile("[­​-‏‪-‮⁠-⁤⁦-⁩﻿\U000e0000-\U000e007f]")
# Kinds of private detail that must never be published (home address, phone, birth date). The patterns
# are generic on purpose: this file is public, so it must not contain the real values it protects.
PRIVATE = re.compile(
    r"\b\d{5}\s+[A-ZÄÖÜ][a-zäöüß]{2,}"                     # postcode followed by a town
    r"|(?<![\w./-])\+\d{2,3}[\s/-]?\(?\d{2,5}\)?[\s/-]?\d{3,}"   # international phone number
    r"|(?<![\w./-])0\d{2,5}[\s/-]\d{4,}"                       # German phone number (not part of a DOI)
    r"|\b\w*stra(ss|ß)e\s+\d+|\bstr\.\s*\d+"                   # street address
    r"|\bbirth|\bborn on\b|\bgeboren\b|\bgeburts",            # date of birth
    re.I)


def _published_and_source_files():
    files = [ROOT / "assets/css/site.css", ROOT / "assets/css/noscript.css", ROOT / "assets/js/site.js",
             ROOT / "assets/img/favicon.svg", SRC / "strings.json", ROOT / "README.md", ROOT / "docs/architecture.svg",
             ROOT / "assets/js/theme.js"]
    files += sorted((ROOT / "assets/img").glob("architecture-*.svg"))
    files += sorted(SRC.rglob("*.html")) + sorted(SRC.glob("*.xml"))
    return files


# ---------- Colour theme ----------

def _css_tokens(block):
    return {name: value.strip() for name, value in re.findall(r"--([\w-]+):([^;]+);", block)}


def _palettes():
    css = (ROOT / "assets/css/site.css").read_text(encoding="utf-8")
    light = _css_tokens(re.search(r":root\{(.*?)\n\}", css, re.S).group(1))
    dark_block = re.search(r'@media screen\{\s*:root\[data-theme="dark"\]\{(.*?)\}', css, re.S)
    assert dark_block, "the dark palette lives in a screen-only block, so print stays light"
    return {"light": light, "dark": {**light, **_css_tokens(dark_block.group(1))}}


def _contrast(a, b):
    def luminance(hex_colour):
        r, g, b_ = (int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        channel = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b_)
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_palette_contrast_meets_wcag_aa(theme):
    colours = _palettes()[theme]
    for text in ("ink", "muted", "sage-ink", "lav-ink"):
        for background in ("bg", "surface", "mist", "lav-soft"):
            ratio = _contrast(colours[text], colours[background])
            assert ratio >= 4.5, f"{theme}: --{text} on --{background} is {ratio:.2f}:1"
    pairs = [("on-accent", "sage-ink", 4.5), ("on-accent", "sage-deep", 4.5), ("alert-ink", "flag-bg", 4.5),
             ("bg", "ink", 4.5), ("field", "surface", 3.0), ("lav-ink", "bg", 3.0)]
    for fg, bg, need in pairs:
        ratio = _contrast(colours[fg], colours[bg])
        assert ratio >= need, f"{theme}: --{fg} on --{bg} is {ratio:.2f}:1 (needs {need})"


def test_dark_palette_is_soft_not_harsh():
    dark = _palettes()["dark"]
    assert dark["bg"].upper() not in ("#000000", "#000") and _contrast(dark["bg"], "#000000") > 1.15, "not pure black"
    assert dark["ink"].upper() != "#FFFFFF" and _contrast(dark["ink"], dark["bg"]) < 15, "off-white text, not glaring"


@pytest.mark.parametrize("key", ALL_WITH_404, ids=IDS_WITH_404)
def test_theme_script_runs_in_head_before_the_stylesheet(docs, key):
    """theme.js must block rendering briefly, so the saved theme is set before anything is drawn."""
    elements = docs[key].elements
    order = [i for i, el in enumerate(elements) if el.tag == "body"]
    theme = [i for i, el in enumerate(elements) if el.tag == "script" and "js/theme.js" in el.get("src", "")]
    sheet = [i for i, el in enumerate(elements) if el.tag == "link" and el.get("rel") == "stylesheet"]
    assert len(theme) == 1 and theme[0] < sheet[0] < order[0]
    script = elements[theme[0]]
    assert "defer" not in script.attrs and "async" not in script.attrs


# ---------- Architecture diagram on the Projects page ----------

CARD_DIAGRAMS = sorted((ROOT / "assets/img").glob("architecture-*.svg"))


def test_every_card_diagram_variant_exists():
    names = {p.name for p in CARD_DIAGRAMS}
    expected = {f"architecture-{layout}-{lang}-{theme}.svg" for layout in ("wide", "narrow") for lang in LANGS for theme in ("light", "dark")}
    assert names == expected


@pytest.mark.parametrize("path", CARD_DIAGRAMS, ids=lambda p: p.name)
def test_card_diagrams_are_self_contained_and_work_under_the_csp(path):
    text = path.read_text(encoding="utf-8")
    root = ElementTree.fromstring(text)
    ns = "{http://www.w3.org/2000/svg}"
    assert root.get("role") == "img" and root.find(ns + "title").text and len(root.find(ns + "desc").text) > 200
    for el in root.iter():
        # No <style>: opened on its own, the SVG gets the site's CSP (style-src 'self'), which blocks inline styles.
        assert el.tag not in (ns + "script", ns + "style", ns + "foreignObject", ns + "image", ns + "a"), el.tag
        assert "style" not in el.attrib and not any(name.startswith("on") for name in el.attrib)
        assert not any(name.endswith("href") for name in el.attrib), "no links or external references"
    for service in ("Amazon CloudFront", "Amazon S3", "AWS Certificate Manager", "AWS STS", "IAM role"):
        assert f'data-name="{service}"' in text, service
    lang, theme = path.stem.split("-")[2:4]
    background = root.find(ns + "rect").get("fill")
    assert background == ("#FFFFFF" if theme == "light" else "#242D31"), "matches the card surface of its theme"
    german = "Besucher" in text
    assert german == (lang == "de"), "the labels are in the page's language"


@pytest.mark.parametrize("lang", LANGS)
def test_projects_page_shows_the_architecture_and_links_to_the_source(docs, lang):
    doc = docs[("projects", lang)]
    figures = find(doc, "figure", class_="proj-figure")
    assert len(figures) == 1
    sources = [el.get("srcset") for el in find(doc, "source")]
    images = [el.get("src") for el in find(doc, "img") if "architecture-" in el.get("src", "")]
    assert sorted(images) == sorted(f"assets/img/architecture-wide-{lang}-{t}.svg".replace("assets", "../assets" if lang == "de" else "assets") for t in ("light", "dark"))
    assert sorted(sources) == sorted(i.replace("-wide-", "-narrow-") for i in images)
    for media in (el.get("media") for el in find(doc, "source")):
        # The tall layout wherever the card is narrow: phones and small tablets, and laptops where the sidebar takes room.
        assert media == "(max-width: 760px), (min-width: 901px) and (max-width: 1140px)"
    repo = "https://github.com/cwilliamOkafornta/AboutMe"
    assert any(a.get("href") == repo for a in find(doc, "a")), "the Source code link points to this repository"
    remote = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    if remote:
        assert remote.removesuffix(".git").split(":")[-1].endswith("cwilliamOkafornta/AboutMe")


@pytest.mark.parametrize("lang", LANGS)
def test_cv_page_leaves_out_the_diagram(docs, lang):
    doc = docs[("cv", lang)]
    assert not find(doc, "figure", class_="proj-figure")
    assert not any("architecture-" in a.get("href", "") for a in find(doc, "a")), "a printed CV cannot follow a diagram link"
    assert any(a.get("href") == "https://github.com/cwilliamOkafornta/AboutMe" for a in find(doc, "a"))


def test_architecture_diagram_is_self_contained_accessible_and_in_the_readme():
    diagram = ROOT / "docs/architecture.svg"
    text = diagram.read_text(encoding="utf-8")
    root = ElementTree.fromstring(text)
    ns = "{http://www.w3.org/2000/svg}"
    assert root.tag == ns + "svg" and root.get("role") == "img"
    title, desc = root.find(ns + "title"), root.find(ns + "desc")
    assert title is not None and title.text and desc is not None and len(desc.text) > 200, "screen readers need a title and description"
    for el in root.iter():
        assert el.tag not in (ns + "script", ns + "foreignObject", ns + "image", ns + "a"), el.tag
        assert not any(name.startswith("on") for name in el.attrib), f"event handler on {el.tag}"
        assert not any(value.strip().startswith(("http", "//", "data:")) for name, value in el.attrib.items() if name.endswith("href"))
    assert diagram.stat().st_size < 150_000
    for service in ("Amazon CloudFront", "Amazon S3", "AWS Certificate Manager", "AWS CloudFormation", "AWS STS", "IAM role"):
        assert f'data-name="{service}"' in text, f"{service} icon missing"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    image = re.search(r"!\[([^\]]{40,})\]\(docs/architecture\.svg\)", readme)
    assert image, "the README shows the diagram with a descriptive alt text"
    assert image.start() < readme.index("## Highlights"), "the diagram comes before the Highlights section"


@pytest.mark.parametrize("path", _published_and_source_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_ai_watermarks_placeholders_or_private_details(path):
    text = path.read_text(encoding="utf-8")
    match = FORBIDDEN.search(text)
    assert not match, f"{path.name}: found '{match.group(0)}'"
    hidden = HIDDEN_CHARS.search(text)
    assert not hidden, f"{path.name}: hidden character U+{ord(hidden.group(0)):04X}"
    private = PRIVATE.search(text)
    assert not private, f"{path.name}: private detail '{private.group(0)}'"


def test_built_pages_are_free_of_watermarks(site):
    for path in list(site.rglob("*.html")) + [site / "robots.txt"]:
        text = path.read_text(encoding="utf-8")
        assert not FORBIDDEN.search(text) and not HIDDEN_CHARS.search(text), path


# ---------- Content integrity ----------

@pytest.mark.parametrize("lang", LANGS)
def test_structured_data_is_valid(docs, lang):
    blocks = [s for s in docs[("index", lang)].scripts if s.get("type") == "application/ld+json"]
    assert len(blocks) == 1
    data = json.loads(blocks[0].text)
    assert data["@type"] == "Person" and data["name"] == "Chukwuebuka William Okafornta"
    assert LINKEDIN in data["sameAs"] and all(u.startswith("https://") for u in data["sameAs"])


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_contact_details_are_consistent(docs, key):
    doc = docs[key]
    links = [a.get("href") for a in find(doc, "a") if "linkedin.com" in a.get("href", "")]
    assert links and all(href == LINKEDIN for href in links), links
    addresses = {a.get("href")[7:] for a in find(doc, "a") if a.get("href", "").startswith("mailto:")}
    assert addresses == {EMAIL}
    for btn in find(doc, "button", id="copyEmail"):
        assert btn.get("data-email") == EMAIL


@pytest.mark.parametrize("lang", LANGS)
def test_publication_dois_are_well_formed(docs, lang):
    dois = [a for a in find(docs[("publications", lang)], "a") if a.get("href", "").startswith("https://doi.org/")]
    assert len(dois) >= 5
    for a in dois:
        assert re.fullmatch(r"https://doi\.org/10\.\d{4,9}/[^\s\"<>]+", a.get("href")), a.get("href")
        label = a.text.split("(")[0].strip()
        if label.startswith("doi:"):
            assert label[4:] == a.get("href")[len("https://doi.org/"):], f"label and link disagree: {label}"


@pytest.mark.parametrize("lang", LANGS)
def test_static_counters_match_content(docs, lang):
    js = STRINGS[lang]["js"]
    pubs_doc, skills_doc, exp_doc = docs[("publications", lang)], docs[("skills", lang)], docs[("experience", lang)]
    pubs = [el for el in pubs_doc.elements if el.tag == "li" and "pub" in el.classes()]
    skills = [el for el in skills_doc.elements if "skill" in el.classes()]
    assert find(pubs_doc, "p", id="pubCount")[0].text.strip() == fmt(js["pubsAll"], n=len(pubs))
    assert find(skills_doc, "p", id="skillCount")[0].text.strip() == fmt(js["skillsAll"], n=len(skills))
    assert len([p for p in pubs if p.get("data-first") == "1"]) == 2
    extras = [el for el in exp_doc.elements if el.tag == "li" and "extra" in el.classes()]
    toggle = find(exp_doc, "button", class_="toggle")[0]
    assert f"({len(extras)} " in toggle.get("data-more") and toggle.text.strip() == toggle.get("data-more")
    chips = {el.get("data-filter") for el in skills_doc.elements if el.get("data-filter")}
    assert chips - {"all"} == {el.get("data-cat") for el in skills}, "every filter has skills and every skill a filter"


@pytest.mark.parametrize("lang", LANGS)
def test_cell_to_cloud_is_presented_as_a_proposal(docs, lang):
    text = " ".join(el.text for el in docs[("cell-to-cloud", lang)].elements if el.tag in ("p", "h1")).lower()
    words = ("proposed", "not a deployed system") if lang == "en" else ("vorschlag", "kein produktiv betriebenes system")
    for word in words:
        assert word in text, word


def test_font_licences_are_shipped():
    assert (ROOT / "assets/fonts/OFL-Literata.txt").is_file()
    assert (ROOT / "assets/fonts/OFL-PublicSans.txt").is_file()
    for font in (ROOT / "assets/fonts").glob("*.woff2"):
        assert font.read_bytes()[:4] == b"wOF2", font.name


# ---------- Build ----------

def test_build_outputs_every_page_and_no_sources(site):
    expected = {page_file(p, lang) for p, lang in ALL_PAGES} | {"404.html"}
    built = {p.relative_to(site).as_posix() for p in site.rglob("*.html")}
    assert built == expected
    assert not list(site.rglob("_*.html")) and not (site / "strings.json").exists()
    assert (site / "robots.txt").read_text() == "User-agent: *\nAllow: /\n"
    assert not (site / "sitemap.xml").exists(), "no sitemap without a public URL"


def test_assets_are_cache_busted_by_content_hash(site, docs):
    links = [el.get("href") or el.get("src") for el in docs[("index", "en")].elements
             if el.tag in ("link", "script") and "assets/" in (el.get("href") or el.get("src") or "")]
    for name in build.HASHED_ASSETS:
        expected = f"assets/{name}?v={build.content_hash(ROOT / 'assets' / name)}"
        assert expected in links, (expected, links)


def test_build_with_site_url_adds_canonical_hreflang_and_sitemap(site_with_url):
    doc = parse(site_with_url / "de/skills.html")
    links = {(el.get("rel"), el.get("hreflang")): el.get("href") for el in find(doc, "link")}
    assert links[("canonical", None)] == TEST_SITE_URL + "de/skills.html"
    assert links[("alternate", "en")] == TEST_SITE_URL + "skills.html"
    assert links[("alternate", "de")] == TEST_SITE_URL + "de/skills.html"
    assert links[("alternate", "x-default")] == TEST_SITE_URL + "skills.html"
    sitemap = ElementTree.parse(site_with_url / "sitemap.xml").getroot()
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [loc.text for loc in sitemap.findall("s:url/s:loc", ns)]
    assert len(locs) == len(PAGES) * len(LANGS) and TEST_SITE_URL in locs and TEST_SITE_URL + "de/" in locs
    assert f"Sitemap: {TEST_SITE_URL}sitemap.xml" in (site_with_url / "robots.txt").read_text()
    home = parse(site_with_url / "index.html")
    data = json.loads([s for s in home.scripts if s.get("type") == "application/ld+json"][0].text)
    assert data["url"] == TEST_SITE_URL and data["image"].startswith(TEST_SITE_URL)


@pytest.mark.parametrize("bad", [
    "http://cv.okafornta.test/", "https://cv.okafornta.test/?x=1", "https://cv.okafornta.test/?", "https://cv.okafornta.test/#top",
    "javascript:alert(1)", "cv.okafornta.test", "https://cv.okafornta.test\nDisallow: /", "https://cv.okafornta.test/a b",
    "https://user:pw@cv.okafornta.test/", "https://cv.okafornta.test:8443/", "https://cv.okafornta.test:x/", 'https://cv.okafornta.test/"',
    "https://localhost/", "https://cv.okafornta.test/\u00fc/"])
def test_build_rejects_unsafe_site_urls(tmp_path, bad):
    with pytest.raises(SystemExit):
        build.build(tmp_path / "dist", bad)


@pytest.mark.parametrize("given, expected", [
    ("https://cv.okafornta.test", "https://cv.okafornta.test/"),
    ("https://CV.Okafornta.test/cv", "https://cv.okafornta.test/cv/"),
    ("https://d111111abcdef8.cloudfront.net/", "https://d111111abcdef8.cloudfront.net/")])
def test_site_url_is_rebuilt_from_its_parts(given, expected):
    assert build.normalise_site_url(given) == expected


@pytest.mark.parametrize("target", [ROOT, ROOT / "src", ROOT / "assets", ROOT / "assets/sub", ROOT / ".git", ROOT / "scripts",
                                    ROOT / "tests", ROOT / "dist/sub", ROOT.parent])
def test_build_never_deletes_the_project(target):
    with pytest.raises(SystemExit):
        build.build(target)


def test_build_only_replaces_a_folder_that_holds_an_earlier_build(tmp_path):
    other = tmp_path / "notes"
    other.mkdir()
    (other / "todo.txt").write_text("keep me")
    with pytest.raises(SystemExit):
        build.build(other)
    assert (other / "todo.txt").read_text() == "keep me"
    # A folder that merely looks like a build (same top-level names) is not one.
    lookalike = tmp_path / "other-site"
    (lookalike / "assets/img").mkdir(parents=True)
    (lookalike / "de").mkdir()
    (lookalike / "index.html").write_text("<p>someone else's page</p>")
    (lookalike / "assets/img/original-photo.heic").write_text("private")
    (lookalike / "de/notes.md").write_text("keep me")
    with pytest.raises(SystemExit):
        build.build(lookalike)
    assert (lookalike / "de/notes.md").read_text() == "keep me"
    out = build.build(tmp_path / "site")   # a new folder
    assert (out / build.MARKER).is_file()
    build.build(out)                       # an earlier build (it holds the marker) may be replaced
    assert (out / "index.html").is_file()


def test_build_publishes_only_known_asset_types(tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    shutil.copytree(ROOT / "assets", assets)
    for stray in (".DS_Store", "img/Thumbs.db", "img/original-photo.heic", "notes.docx", "css/.hidden.css"):
        (assets / stray).write_text("private")
    monkeypatch.setattr(build, "ASSETS", assets)
    out = build.build(tmp_path / "site")
    published = {p.relative_to(out / "assets").as_posix() for p in (out / "assets").rglob("*") if p.is_file()}
    assert published == {p.relative_to(ROOT / "assets").as_posix() for p in (ROOT / "assets").rglob("*") if p.is_file()}


def test_templates_escape_interface_strings(tmp_path, monkeypatch):
    """Text from strings.json is escaped, so a stray '<' can never become markup."""
    original = build.json.loads

    def tampered(text, *a, **k):
        data = original(text, *a, **k)
        if isinstance(data, dict) and "en" in data:
            data["en"]["status"] = "<img src=x onerror=alert(1)>"
        return data

    monkeypatch.setattr(build.json, "loads", tampered)
    out = build.build(tmp_path / "dist")
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "<img src=x" not in html and "&lt;img src=x" in html


# ---------- Tooling ----------

def test_deploy_script_syntax():
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash not available")
    result = subprocess.run([bash, "-n", str(ROOT / "scripts/deploy.sh")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_deploy_dry_run_with_a_stub_aws_cli(tmp_path):
    """Run deploy.sh against a fake `aws` that only records its arguments."""
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash not available")
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    log = tmp_path / "aws.log"
    stub = stub_dir / "aws"
    # Answers the stack lookups like CloudFormation would; records every call.
    stub.write_text('#!/usr/bin/env bash\necho "$*" >> "$AWS_LOG"\n'
                    'if [[ "$1" == cloudformation ]]; then\n'
                    '  case "$*" in *BucketName*) echo stack-bucket;; *DistributionId*) echo E123TEST;; *SiteUrl*) echo "$TEST_SITE";; esac\n'
                    'fi\n')
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)

    def deploy(**extra):
        log.write_text("")
        env = {**os.environ, "PATH": f"{stub_dir}:{os.environ['PATH']}", "AWS_LOG": str(log), "TEST_SITE": TEST_SITE_URL,
               "PYTHON": shutil.which("python") or "python3", **extra}
        for name in ("BUCKET", "DISTRIBUTION_ID", "SITE_URL", "CONFIRM_PRUNE"):
            if name not in extra:
                env.pop(name, None)
        result = subprocess.run([bash, str(ROOT / "scripts/deploy.sh"), "--dry-run"], capture_output=True, text=True, env=env, cwd=tmp_path)
        assert result.returncode == 0, result.stdout + result.stderr
        return [c for c in log.read_text().splitlines() if not c.startswith("cloudformation ")], result.stderr

    calls, _ = deploy()
    assert all("--dryrun" in c for c in calls), "every call must be a dry run"
    assert not any("create-invalidation" in c for c in calls)
    assert any('--include *.html --content-type text/html; charset=utf-8 --cache-control public, max-age=300' in c for c in calls)
    assert any("sync . s3://stack-bucket --region" in c and "--delete" in c for c in calls)
    assert any("sitemap.xml --content-type application/xml" in c for c in calls)
    assert not any(" s3://stack-bucket/. " in c or "s3://stack-bucket/./" in c for c in calls), "no keys starting with ./"

    # A bucket that is not the stack's own may hold other files: upload, but never delete.
    calls, stderr = deploy(BUCKET="shared-bucket")
    assert any("s3://shared-bucket/" in c for c in calls)
    assert not any("--delete" in c for c in calls) and "CONFIRM_PRUNE=shared-bucket" in stderr
    calls, _ = deploy(BUCKET="shared-bucket", CONFIRM_PRUNE="shared-bucket")
    assert any("sync . s3://shared-bucket --region" in c and "--delete" in c for c in calls)


def test_home_page_name_is_consistent():
    """The page CloudFront serves at "/" must be the page the build writes and the deploy checks."""
    template = TEMPLATE.read_text(encoding="utf-8")
    root_default = re.search(r"^  DefaultRootObject:\n(?:    .*\n)*?    Default: (\S+)", template, re.M)
    assert root_default and root_default.group(1) == "index.html" == page_file("index", "en")
    deploy = (ROOT / "scripts/deploy.sh").read_text(encoding="utf-8")
    assert "index.html de/index.html 404.html" in deploy
    assert not list(ROOT.glob("main*.html")) and not (ROOT / "index.html").exists(), "pages are built from src/, not kept at the root"


def test_github_actions_are_pinned_and_least_privilege():
    workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    uses = re.findall(r"uses:\s*(\S+)", workflow)
    assert uses
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), f"{ref} is not pinned to a commit SHA"
    assert re.search(r"^permissions:\s*\n\s+contents: read", workflow, re.M)
    assert workflow.count("persist-credentials: false") == workflow.count("actions/checkout@")
    assert "pull_request_target" not in workflow


@pytest.mark.parametrize("workflow", sorted((ROOT / ".github/workflows").glob("*.y*ml")), ids=lambda p: p.name)
def test_no_workflow_runs_untrusted_code_with_main_branch_privileges(workflow):
    """The AWS role trusts any job on main. Triggers that run on main's ref for outside input
    (comments, forks' pull requests, other workflows) would inherit that trust, so none may be used,
    and only the deploy job in tests.yml may ask for a sign-in token."""
    text = workflow.read_text(encoding="utf-8")
    for trigger in ("pull_request_target", "issue_comment", "workflow_run", "discussion", "pull_request_review"):
        assert not re.search(rf"^\s+{trigger}:", text, re.M), f"{workflow.name} uses {trigger}"
    if workflow.name != "tests.yml":
        assert "id-token" not in text, f"{workflow.name} must not request an AWS sign-in token"


def test_dependabot_keeps_the_pinned_actions_current():
    config = (ROOT / ".github/dependabot.yml").read_text(encoding="utf-8")
    assert "package-ecosystem: github-actions" in config and "interval: weekly" in config


def test_automatic_deploy_is_gated_and_uses_no_stored_keys():
    workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    test_job, _, deploy_job = workflow.partition("\n  deploy:\n")
    assert deploy_job, "the workflow has a deploy job"
    assert "id-token" not in test_job, "only the deploy job may request an AWS sign-in token"
    assert re.search(r"^    needs: test$", deploy_job, re.M), "deploy only after every test has passed"
    condition = re.search(r"^    if: >-\n((?:      .*\n)+)", deploy_job, re.M).group(1)
    assert "github.ref == 'refs/heads/main'" in condition and "vars.AWS_DEPLOY_ROLE_ARN != ''" in condition
    assert "pull_request" not in condition, "pull requests must never deploy"
    assert re.search(r"^      id-token: write", deploy_job, re.M) and "contents: read" in deploy_job
    assert "cancel-in-progress: false" in deploy_job, "two deploys must never run at the same time"
    assert "role-to-assume: ${{ vars.AWS_DEPLOY_ROLE_ARN }}" in deploy_job
    assert "secrets." not in workflow and "aws-access-key-id" not in workflow, "no long-lived AWS keys"
    assert "scripts/deploy.sh" in deploy_job and "scripts/check_live.py" in deploy_job


def test_deploy_role_is_limited_to_main_and_to_publishing():
    text = (ROOT / "infra/github-deploy-role.yaml").read_text(encoding="utf-8")
    assert "token.actions.githubusercontent.com:aud: sts.amazonaws.com" in text
    # GitHub's immutable subject: names plus the owner and repository IDs, e.g.
    # repo:octo-org@123456/octo-repo@456789:ref:refs/heads/main
    sub = re.search(r"token\.actions\.githubusercontent\.com:sub: !Sub\n\s+- \"(.+)\"\n\s+- Owner: (.+)\n\s+Name: (.+)\n", text)
    assert sub and sub.groups() == (
        "repo:${Owner}@${GitHubOwnerId}/${Name}@${GitHubRepositoryId}:ref:refs/heads/${Branch}",
        '!Select [0, !Split ["/", !Ref GitHubRepository]]',
        '!Select [1, !Split ["/", !Ref GitHubRepository]]',
    ), "the role must trust the immutable subject of this repository's main branch"
    for name in ("GitHubOwnerId", "GitHubRepositoryId"):
        block = re.search(rf"  {name}:\n((?:    .*\n)+)", text).group(1)
        assert re.search(r'Default: "[0-9]+"', block) and 'AllowedPattern: "[0-9]+"' in block, name
    assert "*" not in "".join(sub.groups()) and "StringLike" not in text, "no wildcards in who may sign in"
    actions = re.findall(r"(?:Action:|^\s+-) ((?:[a-z0-9]+):[A-Za-z]+)$", text, re.M)
    assert sorted(set(actions)) == sorted({"sts:AssumeRoleWithWebIdentity", "cloudformation:DescribeStacks", "s3:ListBucket",
                                           "s3:PutObject", "s3:DeleteObject", "cloudfront:CreateInvalidation",
                                           "cloudfront:GetInvalidation"}), actions
    assert not re.search(r"(Action|Resource): ['\"]?\*", text), "no wildcard actions or resources"
    repo = re.search(r"GitHubRepository:\n(?:    .*\n)*?    Default: (\S+)", text).group(1)
    remote = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    if remote:
        assert remote.removesuffix(".git").endswith(repo), f"the role trusts {repo}, but this repository is {remote}"


def test_python_dependencies_are_pinned():
    for name in ("requirements.txt", "requirements-dev.txt"):
        for line in (ROOT / name).read_text().splitlines():
            line = line.split("#")[0].strip()
            if line and not line.startswith("-r"):
                assert re.fullmatch(r"[A-Za-z0-9_.-]+==[\w.]+", line), f"{name}: {line} is not pinned"


@pytest.mark.parametrize("source, lock", [("requirements.txt", "requirements.lock"), ("requirements-dev.txt", "requirements-dev.lock")])
def test_lock_files_pin_every_package_with_hashes(source, lock):
    """CI installs only from the lock files with --require-hashes, so a dependency of a dependency
    can never change underneath a build that holds AWS credentials."""
    text = (ROOT / lock).read_text(encoding="utf-8")
    entries = re.findall(r"^([A-Za-z0-9_.-]+)==([\w.]+)((?:\s*;[^\\\n]*)?)((?:\s*\\\n\s+--hash=sha256:[0-9a-f]{64})+)", text, re.M)
    assert entries, f"{lock} lists no packages"
    packages = {name.lower().replace("_", "-"): version for name, version, _, _ in entries}
    assert len(entries) == len(re.findall(r"^[A-Za-z0-9_.-]+==", text, re.M)), "every package has at least one hash"
    assert not re.search(r"^[A-Za-z0-9_.-]+(?!==)[<>~!]=", text, re.M)
    top = {}
    for name in (source, "requirements.txt"):
        for line in (ROOT / name).read_text().splitlines():
            line = line.split("#")[0].strip()
            if "==" in line:
                package, version = line.split("==")
                top[package.lower().replace("_", "-")] = version
    for package, version in top.items():
        if source == "requirements.txt" and package not in ("jinja2",):
            continue
        assert packages.get(package) == version, f"{lock} pins {package} {packages.get(package)}, {source} says {version}"
    workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    assert f"pip install --require-hashes" in workflow and lock in workflow
    assert not re.search(r"pip install (?!--require-hashes)", workflow), "every install in CI is hash-checked"




def test_gitignore_keeps_private_and_generated_files_out():
    ignored = (ROOT / ".gitignore").read_text().splitlines()
    for pattern in ("dist/", "*LinkedInDataExport*", "*.csv", "*.zip", ".env", "*.pem", ".claude/", "reports/",
                    "traffic-report*", "*.xlsx", "*.pdf"):
        assert pattern in ignored, pattern


@pytest.mark.parametrize("template", sorted((ROOT / "infra").glob("*.yaml")), ids=lambda p: p.name)
def test_cloudformation_comments_fit_aws_limits(template):
    """CloudFront rejects comments over 128 characters at deploy time; cfn-lint does not check this."""
    for line in template.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s+Comment: (.+)", line)
        if match:
            assert len(match.group(1).strip().strip('"')) <= 128, f"comment too long for AWS: {match.group(1)}"


@pytest.mark.parametrize("template", sorted((ROOT / "infra").glob("*.yaml")), ids=lambda p: p.name)
def test_cloudformation_template_lints(template):
    cfn_lint = shutil.which("cfn-lint")
    if not cfn_lint:
        pytest.skip("cfn-lint not installed")
    result = subprocess.run([cfn_lint, str(template)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
