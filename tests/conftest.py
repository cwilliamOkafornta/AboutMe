"""Shared fixtures: a local server that behaves like the CloudFront deployment,
and Playwright helpers that record every console error, failed request and
Content-Security-Policy violation on a page."""

import functools
import http.server
import re
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAGE = "index.html"
TEMPLATE = ROOT / "infra" / "cloudfront-s3-site.yaml"


def production_csp() -> str:
    """The Content-Security-Policy that CloudFront sends (single source of truth)."""
    match = re.search(r'^\s*ContentSecurityPolicy:\s*"([^"]+)"', TEMPLATE.read_text(encoding="utf-8"), re.M)
    assert match, "ContentSecurityPolicy value not found in the CloudFormation template"
    return match.group(1)


class CloudFrontLikeHandler(http.server.SimpleHTTPRequestHandler):
    """Static handler with the production security headers, a default root
    object and S3/CloudFront-style 404 handling (no directory listings)."""

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".woff2": "font/woff2",
        ".svg": "image/svg+xml",
        ".js": "text/javascript",
        ".css": "text/css",
        ".html": "text/html; charset=utf-8",
    }
    csp = ""

    def log_message(self, *args):  # keep test output clean
        pass

    def end_headers(self):
        self.send_header("Content-Security-Policy", self.csp)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/":
            self.path = "/" + PAGE
        super().do_GET()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def send_error(self, code, message=None, explain=None):
        page = ROOT / "404.html"
        if code in (403, 404) and page.exists():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        super().send_error(code, message, explain)


@pytest.fixture(scope="session")
def base_url():
    handler = type("Handler", (CloudFrontLikeHandler,), {"csp": production_csp()})
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(handler, directory=str(ROOT)))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(scope="session")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api", reason="pip install -r requirements-dev.txt")
    with sync_api.sync_playwright() as pw:
        try:
            instance = pw.chromium.launch()
        except Exception as exc:  # browser binary not installed
            pytest.skip(f"Chromium unavailable ({exc}); run: python -m playwright install chromium")
        yield instance
        instance.close()


class Probe:
    """Collects everything that should never happen on a healthy page."""

    def __init__(self, page, origin):
        self.page = page
        self.origin = origin
        self.errors = []
        self.requests = []
        page.on("console", self._on_console)
        page.on("pageerror", lambda exc: self.errors.append(f"uncaught exception: {exc}"))
        page.on("requestfailed", lambda req: self.errors.append(f"request failed: {req.url} ({req.failure})"))
        page.on("request", lambda req: self.requests.append(req.url))
        page.on("response", self._on_response)
        page.add_init_script(
            "window.__cspViolations = [];"
            "document.addEventListener('securitypolicyviolation', function (e) {"
            "  window.__cspViolations.push(e.violatedDirective + ' blocked ' + e.blockedURI);"
            "});"
        )

    def _on_console(self, msg):
        if msg.type in ("error", "warning"):
            self.errors.append(f"console {msg.type}: {msg.text}")

    def _on_response(self, response):
        if response.status >= 400 and not response.url.rstrip("/").endswith(("does-not-exist", "missing-page")):
            self.errors.append(f"HTTP {response.status}: {response.url}")

    def csp_violations(self):
        return self.page.evaluate("window.__cspViolations || []")

    def third_party_requests(self):
        return [u for u in self.requests if not u.startswith(self.origin) and not u.startswith("data:")]


@pytest.fixture
def open_page(browser, base_url):
    """open_page(path='index.html', width=1440, height=900, **context_options) -> (page, probe)."""
    contexts = []

    def _open(path=PAGE, width=1440, height=900, wait_ms=300, **context_options):
        context_options.setdefault("reduced_motion", "reduce")
        context = browser.new_context(viewport={"width": width, "height": height}, **context_options)
        contexts.append(context)
        page = context.new_page()
        probe = Probe(page, base_url)
        response = page.goto(f"{base_url}/{path.lstrip('/')}", wait_until="load")
        page.evaluate("document.fonts ? document.fonts.ready.then(() => true) : true")
        page.wait_for_timeout(wait_ms)
        probe.response = response
        return page, probe

    yield _open
    for context in contexts:
        context.close()
