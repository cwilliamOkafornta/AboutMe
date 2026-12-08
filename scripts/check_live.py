#!/usr/bin/env python3
"""Check a published copy of the site, for example right after a deploy.

    python3 scripts/check_live.py https://cv.example.org/

The test suite checks the pages themselves. This script checks what only the
real hosting can get wrong: HTTPS, status codes, redirects, security headers,
content types, both languages, and that no private file is reachable.
It prints every problem it finds and exits with status 1 if there are any.
Only the Python standard library is used.
"""

import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import LANGS, PAGES, page_path  # noqa: E402  (one list of pages for build, tests and this check)

CONTENT_TYPES = {".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2",
                 ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg"}
# Sources that must never be published (S3 answers 403 for them, CloudFront turns that into 404).
PRIVATE = (".cv-site-build", "README.md", "LICENSE", "src/strings.json", "src/base.html", "scripts/build.py",
           "infra/cloudfront-s3-site.yaml", ".git/config", ".gitignore", "requirements.txt")


TEMPLATE = Path(__file__).resolve().parent.parent / "infra" / "cloudfront-s3-site.yaml"


def expected_headers():
    """The security headers CloudFront is configured to send (infra/cloudfront-s3-site.yaml)."""
    text = TEMPLATE.read_text(encoding="utf-8")
    csp = re.search(r'^\s*ContentSecurityPolicy:\s*"([^"]+)"', text, re.M).group(1)
    permissions = re.search(r'Header: Permissions-Policy\s+(?:#.*\n\s*)*Value: "([^"]+)"', text).group(1)
    return {"Content-Security-Policy": csp, "Permissions-Policy": permissions,
            "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "strict-origin-when-cross-origin"}


def _directives(policy):
    return {part.split()[0]: " ".join(part.split()[1:]) for part in policy.split(";") if part.strip()}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # report redirects instead of following them


_OPENER = urllib.request.build_opener(_NoRedirect)


def fetch(url, attempts=3):
    """Return (status, headers, body) without following redirects; retries network errors."""
    request = urllib.request.Request(url, headers={"User-Agent": "cv-site-check"})
    for attempt in range(attempts):
        try:
            with _OPENER.open(request, timeout=20) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 * (attempt + 1))


def final_status(url, hops=3):
    """Status after following same-site redirects (e.g. /LICENSE -> /LICENSE.html -> 404)."""
    for _ in range(hops):
        status, headers, _ = fetch(url)
        location = headers.get("Location", "")
        if status not in (301, 302, 307, 308) or not location.startswith("/"):
            return status
        url = urljoin(url, location)
    return status


def check(base):
    """Return a list of problems with the site at `base` (an address ending in "/")."""
    problems = []

    def expect(ok, message):
        if not ok:
            problems.append(message)

    if not base.endswith("/"):
        base += "/"
    secure = base.startswith("https://")

    # Home page and security headers.
    status, headers, body = fetch(base)
    home = body.decode("utf-8", "replace")
    expect(status == 200, f"/ answered {status}")
    expect(b'<html lang="en-GB"' in body, "/ is not the English home page")
    # Every security header exactly as the CloudFormation template defines it, so drift is caught.
    for name, value in expected_headers().items():
        sent = headers.get(name, "")
        same = _directives(sent) == _directives(value) if name == "Content-Security-Policy" else sent == value
        expect(same, f"{name} header is {sent!r}, expected {value!r}")
    if secure:
        expect("max-age=" in headers.get("Strict-Transport-Security", ""), "Strict-Transport-Security header missing")
        plain = "http://" + base[len("https://"):]
        status, headers, _ = fetch(plain)
        expect(status in (301, 308) and headers.get("Location", "").startswith("https://"),
               f"http:// is not redirected to https:// (got {status})")

    # Every page in both languages.
    for lang in LANGS:
        for page in PAGES:
            url = urljoin(base, page_path(page, lang))
            status, headers, body = fetch(url)
            expect(status == 200, f"{url} answered {status}")
            expect(headers.get("Content-Type", "").startswith("text/html"), f"{url} is not served as HTML")
            expect(f'<html lang="{"de-DE" if lang == "de" else "en-GB"}"'.encode() in body, f"{url} is in the wrong language")

    # Folder and clean addresses (the CloudFront Function).
    for path, location in (("de", "/de/"), ("cv", "/cv.html"), ("de/skills", "/de/skills.html"),
                           ("index.html", "/"), ("de/index.html", "/de/")):
        status, headers, _ = fetch(urljoin(base, path))
        expect(status == 301 and headers.get("Location") == location,
               f"/{path} should redirect to {location} (got {status} {headers.get('Location')})")

    # Missing pages get the custom 404 page.
    status, _, body = fetch(urljoin(base, "this-page-does-not-exist.html"))
    expect(status == 404 and b'href="/de/"' in body, f"a missing page answered {status} without the site's own 404 page")

    # Files the home page loads, with the right content type.
    assets = sorted(set(re.findall(r'(?:href|src)="(assets/[^"]+)"', home)))
    expect(len(assets) >= 4, "the home page loads fewer assets than expected")
    for asset in assets:
        url = urljoin(base, asset)
        status, headers, _ = fetch(url)
        suffix = "." + urlsplit(asset).path.rsplit(".", 1)[-1]
        expect(status == 200, f"{asset} answered {status}")
        expected = CONTENT_TYPES.get(suffix)
        if expected:
            expect(headers.get("Content-Type", "").startswith(expected), f"{asset} is served as {headers.get('Content-Type')}")

    # Nothing private is reachable.
    for path in PRIVATE:
        status = final_status(urljoin(base, path))
        expect(status == 404, f"/{path} answered {status}; sources must never be published")
    return problems


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or not argv[0].startswith(("https://", "http://")):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    base = argv[0]
    try:
        problems = check(base)
    except urllib.error.URLError as error:
        print(f"Could not reach {base}: {error.reason}")
        print("If the domain or its DNS records are new, your computer may still have the old answer cached;"
              " try again later, or check with: dig +short <domain> @1.1.1.1")
        return 1
    if problems:
        print(f"{len(problems)} problem(s) on {base}:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"{base} looks right: pages, redirects, security headers and assets all check out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
