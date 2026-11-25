"""Static checks on the published files. Standard library only (html5lib and
cfn-lint are optional), so these run anywhere in a fraction of a second."""

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import pytest

from conftest import PAGE, ROOT, TEMPLATE, production_csp

PUBLISHED_TEXT_FILES = [ROOT / PAGE, ROOT / "404.html", ROOT / "robots.txt",
                        ROOT / "assets/css/site.css", ROOT / "assets/css/noscript.css",
                        ROOT / "assets/js/site.js", ROOT / "assets/img/favicon.svg"]
LINKEDIN = "https://www.linkedin.com/in/chukwuebuka-william-okafornta-ph-d-b6a5578b/"
EMAIL = "william.okafornta@gmail.com"


class Element:
    def __init__(self, tag, attrs, line):
        self.tag, self.attrs, self.line = tag, dict(attrs), line
        self.text = ""

    def get(self, name, default=None):
        value = self.attrs.get(name, default)
        return default if value is None else value


class Collector(HTMLParser):
    """Flat list of elements plus comments, inline scripts and heading text."""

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
    collector.feed(path.read_text(encoding="utf-8"))
    collector.close()
    return collector


@pytest.fixture(scope="module")
def doc():
    return parse(ROOT / PAGE)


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


# ---------- Document structure ----------

def test_document_basics(doc):
    assert doc.doctype and doc.doctype.lower() == "doctype html"
    html = find(doc, "html")[0]
    assert html.get("lang") == "en-GB"
    assert find(doc, "meta", charset="utf-8")
    viewport = find(doc, "meta", name="viewport")[0].get("content")
    assert "width=device-width" in viewport and "user-scalable=no" not in viewport and "maximum-scale" not in viewport
    title = find(doc, "title")[0].text.strip()
    assert "Okafornta" in title and 30 <= len(title) <= 90
    description = find(doc, "meta", name="description")[0].get("content")
    assert 70 <= len(description) <= 160, len(description)


def test_html_is_well_formed():
    html5lib = pytest.importorskip("html5lib")
    for page in (ROOT / PAGE, ROOT / "404.html"):
        parser = html5lib.HTMLParser(strict=True, namespaceHTMLElements=False)
        parser.parse(page.read_text(encoding="utf-8"))  # raises on any parse error


def test_ids_are_unique(doc):
    ids = [el.get("id") for el in doc.elements if el.get("id")]
    duplicates = {i for i in ids if ids.count(i) > 1}
    assert not duplicates, duplicates


def test_in_page_links_and_aria_references_resolve(doc):
    ids = {el.get("id") for el in doc.elements if el.get("id")}
    for el in doc.elements:
        href = el.get("href", "")
        if el.tag == "a" and href.startswith("#"):
            assert href[1:] in ids, f"line {el.line}: broken anchor {href}"
        for attr in ("aria-controls", "aria-describedby", "aria-labelledby", "for"):
            for ref in el.get(attr, "").split():
                assert ref in ids, f"line {el.line}: {attr}={ref} points nowhere"


def test_single_h1_and_no_skipped_heading_levels(doc):
    headings = [int(el.tag[1]) for el in doc.elements if re.fullmatch(r"h[1-6]", el.tag)]
    assert headings.count(1) == 1
    assert headings[0] == 1
    for previous, current in zip(headings, headings[1:]):
        assert current <= previous + 1, f"heading jumps from h{previous} to h{current}"


def test_every_section_is_labelled_and_in_navigation(doc):
    sections = [el for el in doc.elements if el.tag == "section"]
    nav_targets = {el.get("href")[1:] for el in doc.elements if el.tag == "a" and el.get("href", "").startswith("#")}
    for section in sections:
        assert section.get("aria-labelledby"), f"section #{section.get('id')} has no accessible name"
        assert section.get("id") in nav_targets, f"section #{section.get('id')} missing from navigation"


def test_images_have_alt_text_and_dimensions(doc):
    for img in find(doc, "img"):
        assert img.get("alt", "").strip(), f"line {img.line}: missing alt"
        assert img.get("width") and img.get("height"), f"line {img.line}: missing width/height (layout shift)"


def test_form_controls_have_labels(doc):
    labelled = {el.get("for") for el in find(doc, "label")}
    for el in doc.elements:
        if el.tag in ("input", "select", "textarea"):
            assert el.get("id") in labelled or el.get("aria-label"), f"line {el.line}: unlabelled {el.tag}"


def test_buttons_have_type_and_name(doc):
    for btn in find(doc, "button"):
        assert btn.get("type") in ("button", "submit", "reset"), f"line {btn.line}: button without type"
        assert btn.text.strip() or btn.get("aria-label"), f"line {btn.line}: button without accessible name"


# ---------- Security ----------

def test_no_inline_code_or_styles(doc):
    for el in doc.elements:
        for name in el.attrs:
            assert not name.startswith("on"), f"line {el.line}: inline event handler {name}"
        assert "style" not in el.attrs, f"line {el.line}: inline style attribute (blocked by CSP)"
        for attr in ("href", "src", "action"):
            assert not el.get(attr, "").strip().lower().startswith(("javascript:", "data:text/html")), f"line {el.line}"
    assert not find(doc, "style"), "inline <style> is blocked by the CSP"
    for tag in ("iframe", "object", "embed", "form", "base"):
        assert not find(doc, tag), f"unexpected <{tag}>"
    for script in doc.scripts:
        assert script.get("src") or script.get("type") == "application/ld+json", f"line {script.line}: inline script"


def test_meta_csp_matches_cloudfront_policy():
    expected = csp_directives(production_csp())
    expected.pop("frame-ancestors")  # not allowed in <meta>; sent as an HTTP header only
    for page in (ROOT / PAGE, ROOT / "404.html"):
        meta = [el for el in parse(page).elements if el.tag == "meta" and el.get("http-equiv") == "Content-Security-Policy"]
        assert len(meta) == 1, page.name
        assert csp_directives(meta[0].get("content")) == expected, page.name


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
                     "MinimumProtocolVersion: TLSv1.2_2021", "StrictTransportSecurity", "FrameOption: DENY"):
        assert required in text, required
    assert "WebsiteConfiguration" not in text, "public S3 website hosting must stay disabled"


def test_external_links_are_https_and_isolated(doc):
    for a in find(doc, "a"):
        href = a.get("href", "")
        if href.startswith(("http://", "https://")):
            assert href.startswith("https://"), f"line {a.line}: insecure link {href}"
            assert a.get("target") == "_blank", f"line {a.line}: external link should open in a new tab"
        if a.get("target") == "_blank":
            rel = a.get("rel", "").split()
            assert "noopener" in rel and "noreferrer" in rel, f"line {a.line}: missing rel=noopener noreferrer"
            assert "opens in a new tab" in a.text, f"line {a.line}: new-tab links must say so to screen readers"


def test_no_third_party_resources(doc):
    for el in doc.elements:
        if el.tag in ("script", "img", "source") or (el.tag == "link" and el.get("rel") != "canonical"):
            url = el.get("src") or el.get("href") or ""
            assert not urlparse(url).scheme and not url.startswith("//"), f"line {el.line}: third-party resource {url}"


def test_local_references_exist(doc):
    for page in (ROOT / PAGE, ROOT / "404.html"):
        for el in parse(page).elements:
            for attr in ("src", "href"):
                url = el.get(attr, "")
                if not url or urlparse(url).scheme or url.startswith(("#", "//")) or url == "/":
                    continue
                target = ROOT / url.lstrip("/").split("#")[0].split("?")[0]
                assert target.is_file(), f"{page.name} line {el.line}: {url} does not exist"
    css = (ROOT / "assets/css/site.css").read_text(encoding="utf-8")
    for url in re.findall(r'url\("?([^")]+)"?\)', css):
        assert (ROOT / "assets/css" / url).resolve().is_file(), f"site.css: {url} does not exist"


def test_javascript_avoids_dangerous_sinks():
    js = (ROOT / "assets/js/site.js").read_text(encoding="utf-8")
    assert '"use strict"' in js
    for pattern in (r"\.innerHTML\b", r"\.outerHTML\b", r"insertAdjacentHTML", r"document\.write",
                    r"\beval\s*\(", r"new\s+Function\s*\(", r"setTimeout\s*\(\s*['\"]", r"setInterval\s*\(\s*['\"]",
                    r"setAttribute\(\s*['\"]style", r"localStorage", r"\bfetch\s*\(", r"XMLHttpRequest"):
        assert not re.search(pattern, js), f"site.js uses {pattern}"


def test_css_media_blocks_are_not_duplicated():
    css = (ROOT / "assets/css/site.css").read_text(encoding="utf-8")
    queries = re.findall(r"@media\s*([^{]+)\{", css)
    duplicates = {q.strip() for q in queries if queries.count(q) > 1}
    assert not duplicates, f"@media blocks defined twice (later copy silently overrides): {duplicates}"
    sections = re.findall(r"/\* -{5,} (.+?) -{5,} \*/", css)
    assert len(sections) == len(set(sections)), "a stylesheet section appears twice"


def test_css_has_no_remote_imports():
    for name in ("site.css", "noscript.css"):
        css = (ROOT / "assets/css" / name).read_text(encoding="utf-8")
        assert "@import" not in css
        assert not re.search(r"url\(\s*['\"]?(https?:)?//", css), name


def test_portrait_has_no_metadata():
    data = (ROOT / "assets/img/portrait.jpg").read_bytes()
    assert data[:2] == b"\xff\xd8", "not a JPEG"
    i = 2
    while i < len(data) and data[i] == 0xFF and data[i + 1] != 0xDA:
        marker, length = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        assert marker not in (0xE1, 0xED, 0xEB, 0xFE), f"metadata segment 0x{marker:02X} (EXIF/XMP/IPTC/C2PA/comment)"
        i += 2 + length


# ---------- No AI watermarks, prompts or placeholders ----------

FORBIDDEN = re.compile(
    r"chat\s?gpt|openai|claude|anthropic|gemini|copilot|\bllm\b|language model|as an ai|ai[- ]generated|"
    r"generated (by|with)|prompt|lorem ipsum|placeholder text|\btodo\b|\bfixme\b|\bxxx\b|your[- ]handle|"
    r"replace this|add your own|example\.com|insert (your|name)",
    re.I,
)
HIDDEN_CHARS = re.compile("[­​-‏‪-‮⁠-⁤⁦-⁩﻿\U000e0000-\U000e007f]")


@pytest.mark.parametrize("path", PUBLISHED_TEXT_FILES, ids=lambda p: p.name)
def test_no_ai_watermarks_or_placeholders(path):
    text = path.read_text(encoding="utf-8")
    match = FORBIDDEN.search(text)
    assert not match, f"{path.name}: found '{match.group(0)}'"
    hidden = HIDDEN_CHARS.search(text)
    assert not hidden, f"{path.name}: hidden character U+{ord(hidden.group(0)):04X}"


def test_html_comments_are_only_section_markers(doc):
    for comment in doc.comments:
        assert len(comment.strip()) <= 40 and "\n" not in comment.strip(), f"unexpected comment: {comment!r}"


# ---------- Content integrity ----------

def test_structured_data_is_valid(doc):
    blocks = [s for s in doc.scripts if s.get("type") == "application/ld+json"]
    assert len(blocks) == 1
    data = json.loads(blocks[0].text)
    assert data["@type"] == "Person" and data["name"] == "Chukwuebuka William Okafornta"
    assert LINKEDIN in data["sameAs"] and all(u.startswith("https://") for u in data["sameAs"])


def test_linkedin_points_to_the_real_profile(doc):
    links = [a.get("href") for a in find(doc, "a") if "linkedin.com" in a.get("href", "")]
    assert links and all(href == LINKEDIN for href in links), links


def test_email_is_consistent(doc):
    addresses = {a.get("href")[7:] for a in find(doc, "a") if a.get("href", "").startswith("mailto:")}
    assert addresses == {EMAIL}
    assert find(doc, "button", id="copyEmail")[0].get("data-email") == EMAIL


def test_publication_dois_are_well_formed(doc):
    dois = [a for a in find(doc, "a") if a.get("href", "").startswith("https://doi.org/")]
    assert len(dois) >= 5
    for a in dois:
        assert re.fullmatch(r"https://doi\.org/10\.\d{4,9}/[^\s\"<>]+", a.get("href")), a.get("href")
        label = a.text.split(" (opens in a new tab)")[0].strip()
        if label.startswith("doi:"):
            assert label[4:] == a.get("href")[len("https://doi.org/"):], f"label and link disagree: {label}"


def test_static_counters_match_content(doc):
    pubs = [el for el in doc.elements if el.tag == "li" and "pub" in el.get("class", "").split()]
    skills = [el for el in doc.elements if "skill" in el.get("class", "").split()]
    assert find(doc, "p", id="pubCount")[0].text.strip() == f"Showing all {len(pubs)} peer-reviewed papers"
    assert find(doc, "p", id="skillCount")[0].text.strip() == f"Showing all {len(skills)} skill groups"
    first = [p for p in pubs if p.get("data-first") == "1"]
    assert len(first) == 2


def test_font_licences_are_shipped():
    assert (ROOT / "assets/fonts/OFL-Literata.txt").is_file()
    assert (ROOT / "assets/fonts/OFL-PublicSans.txt").is_file()
    for font in (ROOT / "assets/fonts").glob("*.woff2"):
        assert font.read_bytes()[:4] == b"wOF2", font.name


# ---------- Tooling ----------

def test_deploy_script_syntax():
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash not available")
    result = subprocess.run([bash, "-n", str(ROOT / "scripts/deploy.sh")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_home_page_name_is_consistent():
    """The page CloudFront serves at "/" must be the page the deploy script uploads and the tests check."""
    assert PAGE == "index.html"
    template = TEMPLATE.read_text(encoding="utf-8")
    root_default = re.search(r"^  DefaultRootObject:\n(?:    .*\n)*?    Default: (\S+)", template, re.M)
    assert root_default and root_default.group(1) == PAGE
    deploy = (ROOT / "scripts/deploy.sh").read_text(encoding="utf-8")
    assert deploy.count(f"for page in {PAGE} 404.html; do") == 2
    assert not list(ROOT.glob("main_v*.html")), "versioned page names belong in Git history, not in file names"


def test_cloudformation_template_lints():
    cfn_lint = shutil.which("cfn-lint")
    if not cfn_lint:
        pytest.skip("cfn-lint not installed")
    result = subprocess.run([cfn_lint, str(TEMPLATE)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
