"""Print the HTML report to an A4 PDF with Chromium.

Uses Playwright's Chromium when the playwright package is installed (it is for the tests), and
otherwise a Chrome, Chromium or Edge found on the PATH. The page loads nothing from the network,
and every request that is not the report file itself is refused. Without either browser the
PDF is skipped: the HTML page prints to the same A4 layout from any browser.
"""

from __future__ import annotations

import html
import shutil
import subprocess
import tempfile
from pathlib import Path

BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "msedge", "microsoft-edge")
HINT = ("install Playwright (pip install playwright, then python -m playwright install chromium) or Chrome, "
        "or open the HTML report and print it to PDF")


class PdfUnavailable(RuntimeError):
    pass


def footer(title: str) -> str:
    return ('<div style="width:100%;padding:0 11mm;font:8px -apple-system,\'Segoe UI\',Helvetica,Arial,sans-serif;'
            'color:#5D6C71;display:flex;justify-content:space-between">'
            f'<span>{html.escape(title)}</span><span>Page <span class="pageNumber"></span> of '
            '<span class="totalPages"></span></span></div>')


def print_page(browser, source: Path, target: Path, title: str) -> None:
    """Print with a Playwright Chromium browser that is already running."""
    page_uri = source.resolve().as_uri()
    context = browser.new_context(color_scheme="light")
    try:
        page = context.new_page()
        page.route("**/*", lambda route: route.continue_() if route.request.url == page_uri else route.abort())
        page.emulate_media(media="print", color_scheme="light")
        page.goto(page_uri, wait_until="load")
        page.pdf(path=str(target), format="A4", print_background=True, prefer_css_page_size=True,
                 display_header_footer=True, header_template="<span></span>", footer_template=footer(title))
    finally:
        context.close()


def with_playwright(source: Path, target: Path, title: str) -> bool:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                print_page(browser, source, target, title)
            finally:
                browser.close()
    except Error:
        return False  # e.g. the browser itself is not installed: try a system browser
    return True


def with_browser(source: Path, target: Path) -> bool:
    executable = next((path for path in map(shutil.which, BROWSERS) if path), None)
    if not executable:
        return False
    with tempfile.TemporaryDirectory() as profile:
        command = [executable, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                   f"--user-data-dir={profile}", "--no-pdf-header-footer", f"--print-to-pdf={target}",
                   source.resolve().as_uri()]
        try:
            subprocess.run(command, check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return False
    return True


def write_pdf(source: Path, target: Path, title: str = "Traffic report", browser=None) -> Path:
    """Print `source` (the HTML report) to `target`; PdfUnavailable if no browser could do it.

    `browser` is an already running Playwright Chromium to print with (the tests pass theirs).
    """
    source, target = Path(source), Path(target)
    target.unlink(missing_ok=True)
    if browser is not None:
        print_page(browser, source, target, title)
        return target
    for attempt in (lambda: with_playwright(source, target, title), lambda: with_browser(source, target)):
        if attempt() and target.is_file() and target.read_bytes()[:5] == b"%PDF-":
            return target
        target.unlink(missing_ok=True)
    raise PdfUnavailable(f"No PDF made: {HINT}.")
