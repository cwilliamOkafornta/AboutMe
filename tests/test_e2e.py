"""End-to-end tests in headless Chromium (Playwright). The local server sends
the same Content-Security-Policy as CloudFront and handles folder URLs like
the CloudFront Function, so anything production would block or break fails
here too."""

import re
import textwrap

import pytest

from conftest import ALL_PAGES, LANGS, NAV_PAGES, PAGE_IDS, STRINGS, TEMPLATE, page_file

EMAIL = "william.okafornta@gmail.com"
PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1440, "height": 900}


def number(page, selector):
    return int(re.sub(r"\D", "", page.inner_text(selector)) or 0)


def poll(check, timeout_ms=10000, step_ms=100, page=None):
    """Poll from Python: page.wait_for_function(string) would need eval, which the CSP blocks."""
    waited = 0
    while waited <= timeout_ms:
        value = check()
        if value:
            return value
        page.wait_for_timeout(step_ms)
        waited += step_ms
    raise AssertionError(f"condition not met within {timeout_ms} ms")


def wait_until_greater(page, selector, value, timeout_ms=10000):
    return poll(lambda: number(page, selector) > value and number(page, selector), timeout_ms, page=page)


def visible_count(page, selector):
    return page.eval_on_selector_all(selector, "els => els.filter(e => e.offsetParent !== null || e.getClientRects().length).length")


def js(lang):
    return STRINGS[lang]["js"]


def fmt(template, **values):
    return re.sub(r"\{(\w+)\}", lambda m: str(values[m.group(1)]), template)


# ---------- Loading, security and layout ----------

@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_every_page_loads_cleanly_on_desktop(open_page, key):
    page, probe = open_page(page_file(*key), **DESKTOP, reduced_motion="no-preference", wait_ms=900)
    assert probe.response.status == 200
    assert "Okafornta" in page.title()
    assert page.get_attribute("html", "lang") == STRINGS[key[1]]["html_lang"]
    assert probe.errors == []
    assert probe.csp_violations() == []
    assert probe.third_party_requests() == [], "the site must not contact third parties"


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_every_page_loads_cleanly_on_a_phone(open_page, key):
    page, probe = open_page(page_file(*key), **PHONE, wait_ms=500)
    assert probe.errors == [] and probe.csp_violations() == []


def test_all_images_and_fonts_load(open_page):
    page, _ = open_page()
    broken = page.eval_on_selector_all("img", "imgs => imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src)")
    assert broken == []
    assert page.evaluate("document.fonts.check('16px \"Public Sans\"') && document.fonts.check('600 16px Literata')")
    loaded = page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
    assert "Public Sans" in loaded and "Literata" in loaded


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_no_horizontal_overflow_at_any_width(open_page, key):
    page, _ = open_page(page_file(*key), width=320, height=800)
    for width in (320, 360, 375, 414, 600, 768, 900, 1024, 1280, 1440, 1920):
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(60)
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert overflow <= 0, f"page is {overflow}px wider than a {width}px viewport"


def test_404_page_offers_both_languages(open_page):
    page, probe = open_page("missing-page.html")
    assert probe.response.status == 404
    assert "does not exist" in page.inner_text("h1")
    hrefs = page.eval_on_selector_all(".hero-cta a.btn", "as => as.map(a => a.getAttribute('href'))")
    assert "/" in hrefs and "/de/" in hrefs
    # The only expected message is Chrome reporting the 404 status of the page itself.
    assert [e for e in probe.errors if "missing-page" not in e and "status of 404" not in e] == []
    page.click('a[href="/de/"]')
    page.wait_for_load_state("load")
    assert page.get_attribute("html", "lang") == "de-DE"


def test_folder_urls_work_like_cloudfront(open_page, base_url):
    page, probe = open_page("de")
    assert page.url == f"{base_url}/de/", "the missing slash is added by a redirect"
    assert page.get_attribute("html", "lang") == "de-DE"
    page.goto(f"{base_url}/")
    assert page.get_attribute("html", "lang") == "en-GB"
    for file, clean in (("index.html", "/"), ("de/index.html", "/de/")):
        page.goto(f"{base_url}/{file}")
        assert page.url == f"{base_url}{clean}", "links name index.html; the address bar shows the clean URL"


def test_the_built_site_also_works_opened_from_disk(browser, site):
    """Opening dist/index.html directly (file://) must work too: scripts, theme, home and language links."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    root = site.resolve().as_uri() + "/"
    page.goto(root + "skills.html")
    page.click("#themeBtn")
    assert page.get_attribute("html", "data-theme") == "dark"
    page.click('#site-nav a[href="index.html"]')
    assert page.url == root + "index.html" and page.get_attribute("html", "data-theme") == "dark"
    page.click('.lang-switch a[hreflang="de"]')
    assert page.url == root + "de/index.html" and page.get_attribute("html", "lang") == "de-DE"
    page.click(".name a")
    assert page.url == root + "de/index.html"
    page.click('.lang-switch a[hreflang="en"]')
    assert page.url == root + "index.html"
    assert errors == []
    context.close()


@pytest.mark.parametrize("clean, target", [("cv", "cv.html"), ("de/skills", "de/skills.html")])
def test_clean_page_urls_lead_to_the_page(open_page, base_url, clean, target):
    page, probe = open_page(clean)
    assert page.url == f"{base_url}/{target}"
    assert page.locator("h1").count() == 1


def test_live_site_check_passes_on_a_correct_deploy(base_url):
    """scripts/check_live.py runs after every deploy; it must accept a correct site..."""
    import check_live
    assert check_live.check(base_url + "/") == []


def test_live_site_check_explains_an_unreachable_address(monkeypatch, capsys):
    import check_live
    monkeypatch.setattr(check_live.time, "sleep", lambda seconds: None)
    assert check_live.main(["https://site.invalid/"]) == 1  # .invalid never resolves
    assert "Could not reach https://site.invalid/" in capsys.readouterr().out


def test_live_site_check_catches_a_broken_deploy(site):
    """...and report hosting mistakes: missing headers, no folder redirects, no 404 page."""
    import functools
    import http.server
    import threading
    import check_live

    class Plain(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Plain, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        problems = check_live.check(f"http://127.0.0.1:{server.server_port}/")
    finally:
        server.shutdown()
    text = "\n".join(problems)
    assert "Content-Security-Policy" in text and "/cv should redirect" in text and "404 page" in text


SITE_DOMAIN = "cv.okafornta.test"


def _cloudfront_function_code(domain):
    """The function as CloudFront runs it: the template's code with ${DomainName} filled in."""
    text = TEMPLATE.read_text(encoding="utf-8")
    block = textwrap.dedent(re.search(r"FunctionCode: !Sub \|\n((?: {8}.*\n|\n)+)", text).group(1))
    assert block.count("${") == 1, "the only substitution is ${DomainName}"
    return block.replace("${DomainName}", domain)


def _run_cloudfront_function(browser, domain, requests):
    """Run the function on (uri, host) pairs in a blank page and return what it answered."""
    context = browser.new_context()
    page = context.new_page()
    page.goto("about:blank")
    results = page.evaluate(
        """([code, requests]) => {
            const handler = new Function(code + '\\nreturn handler;')();
            return requests.map(([uri, host]) => {
                const r = handler({ request: { uri: uri, headers: host ? { host: { value: host } } : {} } });
                return { uri: uri, host: host, status: r.statusCode || 0, path: r.uri || '',
                         location: r.headers && r.headers.location ? r.headers.location.value : '' };
            });
        }""",
        [_cloudfront_function_code(domain), requests],
    )
    context.close()
    return results


@pytest.mark.parametrize("domain", ["", SITE_DOMAIN], ids=["cloudfront-address", "custom-domain"])
def test_cloudfront_function_rewrites_folders_and_blocks_open_redirects(browser, domain):
    uris = ["/", "/de/", "/de", "/cv", "/de/skills", "/index.html", "/de/index.html", "//index.html", "//evil", "//evil.example", "///evil.example/x",
            "/\\evil.example/x", "/\\/evil.example", "\\\\evil.example\\x", "//de/", "/de/skills.html", "/assets/css/site.css"]
    results = _run_cloudfront_function(browser, domain, [[uri, domain] for uri in uris])
    by_uri = {r["uri"]: r for r in results}
    assert len(by_uri) == len(uris)
    assert by_uri["/"]["path"] == "/index.html"
    assert by_uri["/de/"]["path"] == "/de/index.html" and by_uri["//de/"]["path"] == "/de/index.html"
    assert by_uri["/de"]["status"] == 301 and by_uri["/de"]["location"] == "/de/"
    assert by_uri["/cv"]["location"] == "/cv.html" and by_uri["/de/skills"]["location"] == "/de/skills.html"
    assert by_uri["/index.html"]["location"] == "/" and by_uri["/de/index.html"]["location"] == "/de/"
    assert by_uri["//index.html"]["location"] == "/"
    for result in results:
        if result["status"] == 301:  # every redirect must stay on this site
            location = result["location"]
            assert location.startswith("/") and not location.startswith(("//", "/\\")) and "\\" not in location, \
                f"open redirect: {result['uri']} -> {location}"
    assert by_uri["//evil"]["location"] == "/evil.html" and by_uri["///evil.example/x"]["location"] == "/evil.example/x.html"
    assert by_uri["/\\evil.example/x"]["location"] == "/evil.example/x.html"
    assert by_uri["//evil.example"]["status"] == 0, "a file-like path is passed to S3 (and answered with the 404 page)"
    assert by_uri["/de/skills.html"]["path"] == "/de/skills.html" and by_uri["/de/skills.html"]["status"] == 0
    assert by_uri["/assets/css/site.css"]["path"] == "/assets/css/site.css"


def test_cloudfront_function_sends_www_to_the_main_domain_only(browser):
    www = "www." + SITE_DOMAIN
    results = _run_cloudfront_function(browser, SITE_DOMAIN, [
        ["/", www], ["/de/skills.html", www], ["/cv", www.upper()], ["//evil.example/x", www],
        ["/", "www.evil.example"], ["/", "www." + SITE_DOMAIN + ".evil.example"], ["/", "d111111abcdef8.cloudfront.net"],
    ])
    answers = [(r["host"], r["uri"], r["status"], r["location"] or r["path"]) for r in results]
    assert answers == [
        (www, "/", 301, f"https://{SITE_DOMAIN}/"),
        (www, "/de/skills.html", 301, f"https://{SITE_DOMAIN}/de/skills.html"),
        (www.upper(), "/cv", 301, f"https://{SITE_DOMAIN}/cv"),
        (www, "//evil.example/x", 301, f"https://{SITE_DOMAIN}/evil.example/x"),
        ("www.evil.example", "/", 0, "/index.html"),  # never a redirect to a name that is not this site
        (f"www.{SITE_DOMAIN}.evil.example", "/", 0, "/index.html"),
        ("d111111abcdef8.cloudfront.net", "/", 0, "/index.html"),
    ]
    without_domain = _run_cloudfront_function(browser, "", [["/", "www."], ["/", "www.anything.example"]])
    assert all(r["status"] == 0 for r in without_domain), "no custom domain, no www redirect"


# ---------- Navigation ----------

# The current page is marked in the main menu, or in the footer for the privacy notice.
CURRENT_PAGE = '#site-nav a[aria-current="page"], .site-footer a[aria-current="page"]'


@pytest.mark.parametrize("lang", LANGS)
def test_main_navigation_reaches_every_page(open_page, lang):
    page, probe = open_page(page_file("index", lang))
    labels = STRINGS[lang]["pages"]
    for key in NAV_PAGES:
        page.click(f'#site-nav a:text-is("{labels[key]["nav"]}")')
        page.wait_for_load_state("load")
        assert page.url.endswith("/" + page_file(key, lang).replace("index.html", "")), page.url
        assert page.inner_text(CURRENT_PAGE) == labels[key]["nav"]
        assert page.locator("h1").count() == 1
    assert probe.errors == []


@pytest.mark.parametrize("lang", LANGS)
def test_footer_links_to_the_privacy_notice_on_every_page(open_page, lang):
    page, probe = open_page(page_file("skills", lang))
    label = STRINGS[lang]["pages"]["privacy"]["nav"]
    assert page.locator(f'#site-nav a:text-is("{label}")').count() == 0, "the privacy notice is not a main menu item"
    page.click(f'.site-footer a:text-is("{label}")')
    page.wait_for_load_state("load")
    assert page.url.endswith(page_file("privacy", lang))
    assert page.inner_text("h1") == label and page.inner_text(CURRENT_PAGE) == label
    assert probe.errors == []


@pytest.mark.parametrize("key", [k for k in ALL_PAGES if k[1] == "en"], ids=[p for p, _ in ALL_PAGES if _ == "en"])
def test_language_switch_round_trip(open_page, key):
    page_name = key[0]
    page, _ = open_page(page_file(page_name, "en"))
    page.click('.lang-switch a[hreflang="de"]')
    page.wait_for_load_state("load")
    assert page.get_attribute("html", "lang") == "de-DE"
    assert page.inner_text(CURRENT_PAGE) == STRINGS["de"]["pages"][page_name]["nav"]
    assert page.get_attribute('.lang-switch a[aria-current]', "hreflang") == "de"
    page.click('.lang-switch a[hreflang="en"]')
    page.wait_for_load_state("load")
    assert page.get_attribute("html", "lang") == "en-GB"
    assert page.inner_text(CURRENT_PAGE) == STRINGS["en"]["pages"][page_name]["nav"]


def test_skip_link_moves_focus_to_main_content(open_page):
    page, _ = open_page()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.className") == "skip"
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    assert page.evaluate("document.activeElement.id") == "content"


def test_back_to_top_button(open_page):
    page, _ = open_page("experience.html")
    assert not page.is_visible("#toTop")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(200)
    assert page.is_visible("#toTop")
    page.click("#toTop")
    page.wait_for_timeout(200)
    assert page.evaluate("window.pageYOffset") == 0
    assert page.evaluate("document.activeElement.id") == "content"


def test_back_to_top_never_hides_the_focused_element(open_page):
    page, _ = open_page("experience.html", **PHONE)
    page.evaluate("window.scrollTo(0, 2000)")
    page.wait_for_timeout(200)
    assert page.is_visible("#toTop")
    # Put a focusable control exactly where the floating button sits (CSSOM edits are allowed by the CSP).
    page.evaluate("""() => {
        const b = document.getElementById('toTop').getBoundingClientRect();
        const probe = document.createElement('button');
        probe.type = 'button'; probe.id = 'probe'; probe.textContent = 'probe';
        Object.assign(probe.style, { position: 'fixed', left: b.left + 'px', top: b.top + 'px', width: b.width + 'px', height: b.height + 'px' });
        document.querySelector('main').appendChild(probe);
    }""")
    page.focus("#probe")
    page.wait_for_timeout(250)
    assert not page.is_visible("#toTop"), "the floating button covers the focused control (WCAG 2.4.11)"
    page.focus("#content")
    page.wait_for_timeout(250)
    assert page.is_visible("#toTop")


def test_mobile_menu_and_sticky_header(open_page):
    page, _ = open_page("experience.html", **PHONE)
    assert not page.is_visible("#site-nav")
    page.click("#menuBtn")
    assert page.is_visible("#site-nav")
    assert page.get_attribute("#menuBtn", "aria-expanded") == "true"
    page.click("#menuBtn")
    assert not page.is_visible("#site-nav")
    page.click('.on-page a[href="#education"]')
    page.wait_for_timeout(300)
    header = page.locator("header.side").bounding_box()
    heading = page.locator("#edu-h").bounding_box()
    assert abs(header["y"]) < 1, "mobile header must stay pinned to the top"
    assert heading["y"] >= header["y"] + header["height"], "section heading is hidden under the sticky header"
    page.click("#menuBtn")
    page.click('#site-nav a:text-is("Skills")')
    page.wait_for_load_state("load")
    assert page.url.endswith("/skills.html") and not page.is_visible("#site-nav")


@pytest.mark.parametrize("lang", LANGS)
def test_mobile_menu_closes_with_escape_and_returns_focus(open_page, lang):
    page, _ = open_page(page_file("experience", lang), **PHONE)
    page.click("#menuBtn")
    assert page.inner_text("#menuBtn") == js(lang)["close"]
    page.keyboard.press("Escape")
    assert not page.is_visible("#site-nav")
    assert page.evaluate("document.activeElement.id") == "menuBtn"
    assert page.inner_text("#menuBtn") == js(lang)["menu"]


def test_mobile_menu_closes_when_focus_leaves_it(open_page):
    page, _ = open_page("experience.html", **PHONE)
    page.click("#menuBtn")
    page.focus('#site-nav li:last-child a')
    page.keyboard.press("Tab")
    assert not page.is_visible("#site-nav"), "focus must not move behind the open menu (WCAG 2.4.11)"
    focused = page.evaluate("document.activeElement.getBoundingClientRect().top")
    header = page.locator("header.side").bounding_box()
    assert focused >= header["y"] + header["height"] - 1


def test_mobile_menu_closes_on_outside_click(open_page):
    page, _ = open_page("experience.html", **PHONE)
    page.click("#menuBtn")
    page.mouse.click(200, 700)
    assert not page.is_visible("#site-nav")


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", [320, 390, 412, 430])
def test_phone_header_keeps_the_name_whole(open_page, lang, width):
    page, _ = open_page(page_file("experience", lang), width=width, height=800)
    split = page.evaluate("""() => {
        const a = document.querySelector('.name a');
        const node = a.firstChild, text = node.textContent, broken = [];
        let i = 0;
        for (const word of text.split(' ')) {
            const r = document.createRange();
            r.setStart(node, i); r.setEnd(node, i + word.length);
            const lines = new Set([...r.getClientRects()].map(q => Math.round(q.top)));
            if (lines.size > 1) broken.push(word);
            i += word.length + 1;
        }
        return broken;
    }""")
    assert split == [], f"words broken across lines: {split}"
    assert page.is_visible(f'.lang-switch a[hreflang="{"en" if lang == "de" else "de"}"]')
    assert page.locator("header.side").bounding_box()["height"] < 80


NEXT_FRAME = "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"


@pytest.mark.parametrize("lang", LANGS)
def test_sticky_header_stays_one_line_and_is_measured_at_every_width(open_page, lang):
    """The bar must stay compact from 320 to 900 px, and --header-h (which keeps anchored headings
    clear of it) must match its real height, also after the web fonts have loaded."""
    page, _ = open_page(page_file("experience", lang), width=320, height=800)
    page.evaluate("() => document.fonts.ready.then(() => true)")
    problems = []
    for width in [*range(320, 900, 6), 900]:
        page.set_viewport_size({"width": width, "height": 800})
        page.evaluate(NEXT_FRAME)
        height, offset = page.evaluate("""() => [document.querySelector('header.side').offsetHeight,
            parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'))]""")
        if height > 72 or abs(offset - height) > 1:
            problems.append((width, height, offset))
    assert problems == []


# ---------- Interactive sections ----------

@pytest.mark.parametrize("lang", LANGS)
def test_experience_details_toggle(open_page, lang):
    page, _ = open_page(page_file("experience", lang))
    toggle = page.locator(".toggle")
    extras = page.locator("#phd-list li.extra")
    more, less = toggle.get_attribute("data-more"), toggle.get_attribute("data-less")
    assert extras.count() == 8 and not extras.first.is_visible()
    assert toggle.get_attribute("aria-expanded") == "false"
    toggle.click()
    assert extras.first.is_visible() and visible_count(page, "#phd-list li") == 10
    assert toggle.get_attribute("aria-expanded") == "true" and toggle.inner_text() == less
    toggle.click()
    assert not extras.first.is_visible() and toggle.inner_text() == more


@pytest.mark.parametrize("lang", LANGS)
def test_skill_filters(open_page, lang):
    page, _ = open_page(page_file("skills", lang))
    total = page.locator(".skill").count()
    for chip in page.locator(".chip").all():
        category = chip.get_attribute("data-filter")
        chip.click()
        expected = total if category == "all" else page.locator(f'.skill[data-cat="{category}"]').count()
        assert expected > 0
        assert visible_count(page, ".skill") == expected, category
        assert chip.get_attribute("aria-pressed") == "true"
        assert page.locator('.chip[aria-pressed="true"]').count() == 1
        wanted = fmt(js(lang)["skillsAll"], n=total) if expected == total else fmt(js(lang)["skillsSome"], shown=expected, n=total)
        assert page.inner_text("#skillCount") == wanted


def test_publication_search_and_filter(open_page):
    page, _ = open_page("publications.html")
    total = page.locator(".pub").count()
    search = page.locator("#pubSearch")

    search.fill("nature communications")
    assert visible_count(page, ".pub") == 1
    assert page.inner_text("#pubCount") == f"Showing 1 of {total} papers"

    # Link labels ("doi", "preprint", "opens in a new tab") must not count as matches.
    for term in ("doi", "preprint", "opens"):
        search.fill(term)
        assert visible_count(page, ".pub") == 0, term
    assert page.is_visible("#pubEmpty")

    # Accent-insensitive author search: "Muller" finds "Müller-Reichert".
    with_umlaut = page.eval_on_selector_all(".pub", "ps => ps.filter(p => p.querySelector('.pub-meta').textContent.includes('Müller')).length")
    search.fill("muller")
    assert visible_count(page, ".pub") == with_umlaut > 0

    search.fill("2023")
    assert visible_count(page, ".pub") == 1

    search.fill("")
    page.check("#firstOnly")
    assert visible_count(page, ".pub") == 2
    page.uncheck("#firstOnly")
    assert visible_count(page, ".pub") == total
    assert page.inner_text("#pubCount") == f"Showing all {total} peer-reviewed papers"
    assert not page.is_visible("#pubEmpty")


def test_publication_counter_is_german_on_german_page(open_page):
    page, _ = open_page("de/publications.html")
    page.locator("#pubSearch").fill("plos")
    assert page.inner_text("#pubCount") == fmt(js("de")["pubsSome"], shown=1, n=5)


@pytest.mark.parametrize("lang", LANGS)
def test_copy_email_button(open_page, lang):
    page, _ = open_page(page_file("index", lang), permissions=["clipboard-read", "clipboard-write"])
    page.click("#copyEmail")
    page.wait_for_selector("#toast.show")
    assert page.inner_text("#toast") == js(lang)["copied"]
    assert page.evaluate("navigator.clipboard.readText()") == EMAIL


@pytest.mark.parametrize("lang", LANGS)
def test_cv_page_prints_a_complete_cv(open_page, lang):
    page, _ = open_page(page_file("cv", lang))
    page.evaluate("window.print = () => { window.__printed = true; }")
    page.click("#printBtn")
    assert page.evaluate("window.__printed") is True
    assert page.locator(".t-item.open").count() == 0, "printing must not change on-screen state"
    page.emulate_media(media="print")
    assert not page.is_visible("header.side") and not page.is_visible(".site-footer")
    assert page.is_visible(".cv-head") and EMAIL in page.inner_text(".cv-head")
    assert page.locator("#phd-list li.extra").first.is_visible()
    for screen_only in (".toggle", ".cv-actions", ".page-head h1", ".to-top"):
        assert not page.is_visible(screen_only), screen_only
    assert visible_count(page, ".pub") == page.locator(".pub").count() == 5
    assert visible_count(page, ".skill") == page.locator(".skill").count()
    assert visible_count(page, ".project") == page.locator(".project").count()
    printed = page.eval_on_selector_all(".proj-links a, .cert a", "as => as.map(a => getComputedStyle(a, '::after').content)")
    assert printed and all("https://" in c for c in printed), "printed links must show their address"
    page.emulate_media(media="screen")
    assert page.locator("#phd-list li.extra").first.is_visible(), "the CV page shows every detail on screen too"


def test_other_pages_print_without_navigation(open_page):
    page, _ = open_page("cell-to-cloud.html")
    page.emulate_media(media="print")
    assert not page.is_visible("header.side") and not page.is_visible(".flow-card")
    assert page.is_visible("#flowSteps") and page.is_visible("h1")


# ---------- Home illustration ----------

@pytest.mark.parametrize("lang", LANGS)
def test_cell_size_slider(open_page, lang):
    page, _ = open_page(page_file("index", lang))
    assert page.get_attribute("#cellSize", "aria-valuetext") == fmt(js(lang)["cellValue"], v=100)
    page.locator("#cellSize").fill("60")
    assert page.inner_text("#sizeOut") == fmt(js(lang)["cellPct"], v=60)
    assert page.get_attribute("#cellSize", "aria-valuetext") == fmt(js(lang)["cellValue"], v=60)
    assert float(page.get_attribute("#spindle ellipse", "rx")) == pytest.approx(168 * 0.6, abs=0.1)
    page.locator("#cellSize").fill("100")
    assert page.inner_text("#sizeOut") == js(lang)["cellFull"]


def test_cell_division_replays(open_page):
    page, _ = open_page(reduced_motion="no-preference")
    poles = "Array.from(document.querySelectorAll('#spindle circle')).map(c => +c.getAttribute('cx'))"
    page.click("#replay")
    page.wait_for_timeout(150)
    start = page.evaluate(poles)
    page.wait_for_timeout(2000)
    later = page.evaluate(poles)
    assert max(later) - min(later) > max(start) - min(start) + 20, "spindle should elongate during the replay"


# ---------- Cell to cloud ----------

FLOW = "cell-to-cloud.html"


def test_flow_structure_on_desktop(open_page):
    page, _ = open_page(FLOW)
    assert page.get_attribute("#flow", "viewBox") == "0 0 1074 330"
    keys = page.eval_on_selector_all("#flow .node", "ns => ns.map(n => n.getAttribute('data-key'))")
    assert keys == ["mic", "zarr", "s3", "lambda", "sqs", "table", "db", "cluster", "dash", "ml", "auto", "render"]
    assert page.locator("#flow .box").count() == 8, "eight worker slots"
    steps = page.eval_on_selector_all("#flowSteps li", "ls => ls.map(l => +l.getAttribute('data-step'))")
    assert steps == list(range(1, 9))
    assert page.is_disabled("#workers"), "the slider only applies when auto-scaling is off"
    rows = page.locator("#featureRows tr").count()
    assert 1 <= rows <= 5, "the warm-up fills the results table"
    assert not page.is_visible(".nojs-note")
    assert "split" not in page.get_attribute(".flow-card", "class")


@pytest.mark.parametrize("width", [320, 390])
def test_flow_switches_to_vertical_layout_on_phones(open_page, width):
    page, _ = open_page(FLOW, width=width, height=800)
    assert page.get_attribute("#flow", "viewBox") == "0 0 340 872"
    assert "is-vertical" in page.get_attribute("#flow", "class")
    assert "split" not in page.get_attribute(".flow-card", "class")
    assert visible_count(page, ".feature-table th") == 6, "phones keep every column; the table scrolls sideways"
    assert page.evaluate("(() => { const w = document.querySelector('.table-wrap'); return w.scrollWidth > w.clientWidth; })()")


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", [768, 1024, 1180])
def test_flow_controls_stay_beside_the_diagram_on_tablets_and_small_laptops(open_page, lang, width):
    page, _ = open_page(page_file("cell-to-cloud", lang), width=width, height=800)
    assert "split" in page.get_attribute(".flow-card", "class")
    svg, panel = page.locator("#flow").bounding_box(), page.locator(".flow-panel").bounding_box()
    assert panel["x"] >= svg["x"] + svg["width"], "the controls sit to the right of the diagram"
    # Scroll to the bottom of the tall diagram: the controls and live numbers must still be in view.
    page.evaluate("document.getElementById('flow').scrollIntoView({block: 'end', behavior: 'instant'})")
    page.wait_for_timeout(100)
    panel = page.locator(".flow-panel").bounding_box()
    assert 0 <= panel["y"] and panel["y"] + panel["height"] <= 800
    page.click('[data-workload="screen"]')
    assert page.get_attribute('[data-workload="screen"]', "aria-pressed") == "true"


@pytest.mark.parametrize("width", [1280, 1366, 1440])
def test_wide_flow_text_stays_readable_on_laptops(open_page, width):
    page, _ = open_page(FLOW, width=width, height=800)
    assert page.get_attribute("#flow", "viewBox") == "0 0 1074 330"
    sizes = page.evaluate("""() => {
        const svg = document.getElementById('flow'), k = svg.getBoundingClientRect().width / 1074, out = {};
        for (const cls of ['label', 'sublabel', 'zone-label']) {
            out[cls] = Math.min(...[...svg.querySelectorAll('text.' + cls)].map(t => parseFloat(getComputedStyle(t).fontSize) * k));
        }
        return out;
    }""")
    assert sizes["label"] >= 12 and sizes["sublabel"] >= 10.5 and sizes["zone-label"] >= 9.5, sizes


LABEL_CHECK = """() => {
    const svg = document.getElementById('flow');
    const box = el => el.getBoundingClientRect();
    const labels = [...svg.querySelectorAll('text.label, text.sublabel, text.zone-label')].map(t => ({ t: t.textContent, b: box(t) }));
    const zones = [...svg.querySelectorAll('rect.zone, rect.zone-vpc')].map(box);
    const icons = [...svg.querySelectorAll('.node-bg')].map(box);
    const frame = box(svg);
    const hit = (a, b, m) => a.left < b.right - m && b.left < a.right - m && a.top < b.bottom - m && b.top < a.bottom - m;
    const inside = (a, z) => a.left >= z.left - 0.5 && a.top >= z.top - 0.5 && a.right <= z.right + 0.5 && a.bottom <= z.bottom + 0.5;
    const problems = [];
    labels.forEach((a, i) => {
        if (!inside(a.b, frame)) problems.push('outside the diagram: ' + a.t);
        labels.slice(i + 1).forEach(b => { if (hit(a.b, b.b, 0.5)) problems.push('overlap: ' + a.t + ' / ' + b.t); });
        zones.forEach(z => { if (hit(a.b, z, 0.5) && !inside(a.b, z)) problems.push('crosses a zone border: ' + a.t); });
        icons.forEach(z => { if (hit(a.b, z, 0.5)) problems.push('covers an icon: ' + a.t); });
    });
    return problems;
}"""


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", [900, 1024, 1180, 1280, 1366, 1920, 320, 390, 768])
def test_flow_labels_never_overlap_or_cross_borders(open_page, lang, width):
    page, _ = open_page(page_file("cell-to-cloud", lang), width=width, height=900)
    page.wait_for_timeout(200)
    assert page.evaluate(LABEL_CHECK) == []


def test_flow_animates_and_can_be_paused(open_page):
    page, _ = open_page(FLOW, reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    start = number(page, "#doneOut")
    wait_until_greater(page, "#doneOut", start)
    page.click("#flowToggle")
    assert page.inner_text("#flowToggle") == js("en")["flow"]["play"]
    paused = page.inner_text("#flowStats")
    page.wait_for_timeout(1500)
    assert page.inner_text("#flowStats") == paused, "animation must stop when paused (WCAG 2.2.2)"
    page.click("#flowToggle")
    assert page.inner_text("#flowToggle") == js("en")["flow"]["pause"]
    wait_until_greater(page, "#doneOut", number(page, "#doneOut"))


def _workers(page):
    return number(page, "#workersOut")


def test_large_screen_burst_scales_workers_out(open_page):
    page, _ = open_page(FLOW, reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    before = _workers(page)
    page.click('[data-workload="screen"]')
    assert page.get_attribute('[data-workload="screen"]', "aria-pressed") == "true"
    assert page.get_attribute('[data-workload="daily"]', "aria-pressed") == "false"
    peak_queue = 0

    def scaled():
        nonlocal peak_queue
        peak_queue = max(peak_queue, number(page, "#queueOut"))
        return _workers(page) >= 6

    poll(scaled, 12000, page=page)
    assert _workers(page) > before
    assert peak_queue >= 5, "a burst must build a visible queue in SQS"
    busy = "bs => bs.filter(b => b.getAttribute('class').includes('busy')).length"
    poll(lambda: page.eval_on_selector_all("#flow .box", busy) >= 4, 6000, page=page)
    # While images wait in the queue, no running worker may be drawn as idle.
    for _ in range(20):
        queued, idle = page.evaluate("""() => [parseInt(document.getElementById('queueOut').textContent.replace(/\\D/g, ''), 10),
            [...document.querySelectorAll('#flow .box')].filter(b => b.getAttribute('class').split(' ').includes('idle')).length]""")
        assert not (queued > 0 and idle > 0), f"{idle} idle worker(s) drawn while {queued} images wait"
        page.wait_for_timeout(120)


def test_turning_auto_scale_off_keeps_the_running_workers(open_page):
    page, _ = open_page(FLOW, reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    page.click('[data-workload="screen"]')
    poll(lambda: _workers(page) >= 6, 12000, page=page)
    assert page.get_attribute("#workers", "aria-valuetext") == page.inner_text("#workersOut"), \
        "while auto-scaling, the disabled slider reports the running workers"
    page.click("#flowToggle")  # pause, so the count cannot change on its own
    running = _workers(page)
    page.uncheck("#autoScale")
    assert page.input_value("#workers") == str(running)
    assert _workers(page) == running, "switching to manual must not jump to an old slider value"


def test_raising_the_worker_target_keeps_workers_that_were_shutting_down(open_page):
    page, _ = open_page(FLOW, reduced_motion="reduce")
    page.locator("#flow").scroll_into_view_if_needed()
    page.click('[data-workload="screen"]')
    page.uncheck("#autoScale")
    page.locator("#workers").fill("8")
    page.locator("#workers").fill("1")
    page.locator("#workers").fill("8")
    assert page.locator("#flow .box.draining").count() == 0
    assert page.locator("#flow .box.off").count() == 0


def test_flow_keeps_running_while_only_its_controls_and_table_are_on_screen(open_page):
    page, _ = open_page(FLOW, **PHONE, reduced_motion="no-preference")
    page.click('[data-workload="screen"]')
    page.evaluate("document.querySelector('.table-wrap').scrollIntoView({block: 'start', behavior: 'instant'})")
    page.wait_for_timeout(100)
    svg = page.locator("#flow").bounding_box()
    assert svg["y"] + svg["height"] < 0, "the diagram is scrolled out of view"
    wait_until_greater(page, "#doneOut", number(page, "#doneOut"), timeout_ms=8000)


def test_results_reach_dynamodb_and_every_output(open_page):
    page, _ = open_page(FLOW, reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    stored = number(page, "#storedOut")
    page.click('[data-workload="screen"]')
    wait_until_greater(page, "#storedOut", stored + 3, timeout_ms=15000)
    wait_until_greater(page, "#predOut", 0, timeout_ms=15000)
    assert number(page, "#alertOut") >= 1
    rows = page.locator("#featureRows tr")
    assert 1 <= rows.count() <= 5
    cells = rows.first.locator("td").all_inner_texts()
    assert len(cells) == 6 and cells[2] in js("en")["flow"]["phases"] and cells[5] in ("Pass", "Flag")
    bars = page.eval_on_selector_all('#flow g[data-key="dash"] rect:not(.node-bg)', "rs => rs.map(r => +r.getAttribute('height'))")
    assert len(bars) == 4 and max(bars) > 0, "the dashboard chart reflects the stored rows"
    packets = page.eval_on_selector_all("#flow rect[class^='pk-']", "rs => rs.filter(r => r.getAttribute('visibility') !== 'hidden').map(r => r.getAttribute('class'))")
    assert {"pk-pixel", "pk-row"} <= set(packets)


@pytest.mark.parametrize("lang", LANGS)
def test_manual_workers_follow_the_slider(open_page, lang):
    page, _ = open_page(page_file("cell-to-cloud", lang), reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    page.uncheck("#autoScale")
    assert not page.is_disabled("#workers")
    flow = js(lang)["flow"]
    for value in (1, 8, 2):
        page.locator("#workers").fill(str(value))
        expected = fmt(flow["worker1"] if value == 1 else flow["workerN"], n=value)
        assert page.get_attribute("#workers", "aria-valuetext") == expected
        poll(lambda: page.inner_text("#workersOut") == expected, 8000, page=page)
    page.check("#autoScale")
    assert page.is_disabled("#workers")


def test_flow_respects_reduced_motion_but_controls_still_work(open_page):
    page, _ = open_page(FLOW, reduced_motion="reduce")
    page.locator("#flow").scroll_into_view_if_needed()
    assert page.inner_text("#flowToggle") == js("en")["flow"]["play"]
    assert page.locator("#flow rect[class^='pk-']").count() > 0, "the still frame shows data in transit"
    before = page.inner_text("#flowStats")
    page.wait_for_timeout(1200)
    assert page.inner_text("#flowStats") == before
    page.click('[data-workload="screen"]')
    assert number(page, "#queueOut") > 0, "a control change shows its effect as a new still frame"
    after = page.inner_text("#flowStats")
    page.wait_for_timeout(1000)
    assert page.inner_text("#flowStats") == after
    page.uncheck("#autoScale")
    for value in (8, 1):
        page.locator("#workers").fill(str(value))
        assert page.locator("#flow .box.starting").count() == 0, "new workers finish booting in the still frame"
        assert page.inner_text("#workersOut") == page.get_attribute("#workers", "aria-valuetext")
        assert page.locator("#flow .box:not(.off):not(.draining)").count() == value


def test_flow_counters_not_changed_by_resizing(open_page):
    page, _ = open_page(FLOW)
    page.locator("#flow").scroll_into_view_if_needed()
    before = page.inner_text("#flowStats")
    for width in (600, 1440, 600, 1440, 390, 1920):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(80)
    assert page.inner_text("#flowStats") == before
    assert page.get_attribute("#flow", "viewBox") == "0 0 1074 330"


def test_animation_stops_when_reduced_motion_is_switched_on(open_page):
    page, _ = open_page(FLOW, reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    assert page.inner_text("#flowToggle") == js("en")["flow"]["pause"]
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_timeout(100)
    assert page.inner_text("#flowToggle") == js("en")["flow"]["play"]
    before = page.inner_text("#flowStats")
    page.wait_for_timeout(1200)
    assert page.inner_text("#flowStats") == before


def test_flow_steps_highlight_matching_diagram_stages(open_page):
    page, _ = open_page(FLOW)
    page.hover('#flowSteps li[data-step="8"]')
    active = page.eval_on_selector_all("#flow .node.is-active", "ns => ns.map(n => n.getAttribute('data-key'))")
    assert sorted(active) == ["auto", "dash", "ml", "render"]
    page.hover('#flowSteps li[data-step="4"]')
    active = page.eval_on_selector_all("#flow .node.is-active", "ns => ns.map(n => n.getAttribute('data-key'))")
    assert sorted(active) == ["lambda", "sqs"]
    page.mouse.move(0, 0)
    assert page.locator("#flow .node.is-active").count() == 0


def test_flow_is_translated_on_the_german_page(open_page):
    page, _ = open_page("de/cell-to-cloud.html")
    flow = js("de")["flow"]
    labels = page.eval_on_selector_all("#flow text.label", "ts => ts.map(t => t.textContent)")
    assert flow["nodes"]["auto"][0] in labels and flow["nodes"]["sqs"][0] in labels
    assert "Worker" in page.inner_text("#workersOut")
    qc = set(page.locator("#featureRows td:last-child").all_inner_texts())
    assert qc and qc <= {flow["pass"], flow["flag"]}
    assert re.search(r"\d,\d", " ".join(page.locator("#featureRows td:nth-child(4)").all_inner_texts())), "German decimal comma"


# ---------- Colour theme ----------

LIGHT_BG, DARK_BG = "rgb(245, 247, 246)", "rgb(28, 35, 38)"  # --bg in the light and dark palettes


def _theme(page):
    return page.get_attribute("html", "data-theme"), page.evaluate("getComputedStyle(document.body).backgroundColor")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_theme_follows_the_system_setting_until_the_visitor_chooses(open_page, scheme):
    page, probe = open_page(color_scheme=scheme)
    assert _theme(page) == (scheme, DARK_BG if scheme == "dark" else LIGHT_BG)
    label = js("en")["toLight" if scheme == "dark" else "toDark"]
    assert page.get_attribute("#themeBtn", "title") == label
    assert page.text_content("#themeBtn .theme-label") == label, "the button tells screen readers what it will do"
    assert page.evaluate("localStorage.getItem('theme')") is None, "nothing is stored until the visitor chooses"
    bar = page.get_attribute('meta[name="theme-color"]', "content")
    assert bar == ("#20292C" if scheme == "dark" else "#EAF2EF"), "the phone's browser bar matches the theme"
    assert probe.errors == [] and probe.csp_violations() == []


@pytest.mark.parametrize("lang", LANGS)
def test_theme_button_switches_and_the_choice_carries_across_pages(open_page, lang):
    page, probe = open_page(page_file("index", lang), color_scheme="light")
    page.click("#themeBtn")
    assert _theme(page) == ("dark", DARK_BG)
    assert page.evaluate("localStorage.getItem('theme')") == "dark"
    assert page.get_attribute("#themeBtn", "title") == js(lang)["toLight"]
    other = "de" if lang == "en" else "en"
    page.click(f'.lang-switch a[hreflang="{other}"]')
    page.wait_for_load_state()
    assert page.get_attribute("html", "lang").startswith(other) and _theme(page) == ("dark", DARK_BG)
    page.click('#site-nav a[href$="skills.html"]')
    page.wait_for_load_state()
    assert _theme(page) == ("dark", DARK_BG)
    page.click("#themeBtn")
    assert _theme(page) == ("light", LIGHT_BG) and page.evaluate("localStorage.getItem('theme')") == "light"
    assert probe.errors == [] and probe.csp_violations() == []


def test_a_choice_made_in_one_tab_applies_to_the_others(open_page):
    page, _ = open_page(color_scheme="light")
    other = page.context.new_page()
    other.goto(page.url.replace("index.html", "") + "skills.html")
    assert _theme(other)[0] == "light"
    page.click("#themeBtn")
    poll(lambda: _theme(other) == ("dark", DARK_BG), 3000, page=other)
    assert other.get_attribute("#themeBtn", "title") == js("en")["toLight"]
    assert other.get_attribute('meta[name="theme-color"]', "content") == "#20292C"


def test_the_visitors_choice_beats_the_system_setting_and_survives_a_reload(open_page):
    page, _ = open_page(color_scheme="dark")
    page.click("#themeBtn")
    page.reload()
    assert _theme(page) == ("light", LIGHT_BG)


def test_theme_is_set_before_the_page_is_drawn(open_page):
    """theme.js runs in <head>, so a returning dark-mode visitor never sees a white flash."""
    page, _ = open_page(color_scheme="light")
    page.click("#themeBtn")
    page.add_init_script("""
        window.__themeAtBody = 'body not seen';
        new MutationObserver(function (records, observer) {
            if (document.body) { window.__themeAtBody = document.documentElement.getAttribute('data-theme'); observer.disconnect(); }
        }).observe(document, { childList: true, subtree: true });
    """)
    page.goto(page.url.replace("index.html", "") + "experience.html")
    assert page.evaluate("window.__themeAtBody") == "dark"


def test_a_tampered_stored_theme_is_ignored(open_page):
    page, probe = open_page(color_scheme="light")
    page.evaluate("""localStorage.setItem('theme', '"><img src=x onerror=alert(1)>')""")
    page.reload()
    assert _theme(page) == ("light", LIGHT_BG), "only 'light' and 'dark' are ever applied"
    assert page.locator('img[src="x"]').count() == 0 and probe.errors == []


def test_theme_button_still_works_when_browser_storage_is_blocked(open_page):
    page, probe = open_page(color_scheme="dark")
    page.add_init_script("""Object.defineProperty(window, 'localStorage', { get: function () {
        throw new DOMException('The operation is insecure.', 'SecurityError'); } });""")
    page.reload()
    assert _theme(page) == ("dark", DARK_BG), "falls back to the system setting"
    page.click("#themeBtn")
    assert _theme(page) == ("light", LIGHT_BG)
    assert probe.errors == []


def test_dark_mode_still_prints_with_the_light_palette(open_page):
    page, _ = open_page(page_file("cv", "en"), color_scheme="dark")
    assert _theme(page)[0] == "dark"
    page.emulate_media(media="print")
    colours = page.evaluate("""() => [getComputedStyle(document.body).backgroundColor, getComputedStyle(document.body).color,
        getComputedStyle(document.querySelector('main h2')).color]""")
    assert colours == ["rgb(255, 255, 255)", "rgb(0, 0, 0)", "rgb(47, 59, 64)"]


def test_illustrations_follow_the_theme(open_page):
    page, _ = open_page(color_scheme="dark")
    cell = "getComputedStyle(document.querySelector('#spindle .sp-cell')).fill"
    assert page.evaluate(cell) == "rgb(44, 42, 66)"
    page.click("#themeBtn")
    assert page.evaluate(cell) == "rgb(241, 239, 252)"
    page.goto(page.url.replace("index.html", "") + "cell-to-cloud.html")
    page.click("#themeBtn")
    assert page.evaluate("getComputedStyle(document.querySelector('#flow .zone-cloud')).fill") == "rgb(31, 45, 42)"


# ---------- Architecture diagram on the Projects page ----------

def _shown_diagrams(page):
    return page.evaluate("""() => [...document.querySelectorAll('.proj-figure img')]
        .filter(img => img.offsetParent !== null)
        .map(img => [img.currentSrc.split('/').pop().split('?')[0], img.complete && img.naturalWidth > 0])""")


@pytest.mark.parametrize("lang", LANGS)
def test_project_card_shows_the_diagram_for_the_theme_and_screen(open_page, lang):
    page, probe = open_page(page_file("projects", lang), color_scheme="light")
    page.locator(".proj-figure").scroll_into_view_if_needed()
    poll(lambda: _shown_diagrams(page) == [[f"architecture-wide-{lang}-light.svg", True]], page=page)
    page.click("#themeBtn")
    page.locator(".proj-figure").scroll_into_view_if_needed()
    poll(lambda: _shown_diagrams(page) == [[f"architecture-wide-{lang}-dark.svg", True]], page=page)
    page.set_viewport_size(PHONE)
    page.locator(".proj-figure").scroll_into_view_if_needed()
    poll(lambda: _shown_diagrams(page) == [[f"architecture-narrow-{lang}-dark.svg", True]], page=page)
    caption = page.inner_text(".proj-figure figcaption")
    assert "1–3" in caption and "A–D" in caption
    assert probe.errors == [] and probe.csp_violations() == []


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_full_size_diagram_opens_in_the_theme_shown_under_the_security_policy(open_page, lang, scheme):
    page, probe = open_page(page_file("projects", lang), color_scheme=scheme)
    page.click(f".project .proj-links a.only-{scheme}")
    page.wait_for_load_state()
    assert page.url.endswith(f"architecture-wide-{lang}-{scheme}.svg")
    sizes = page.evaluate("[...document.querySelectorAll('text')].map(t => getComputedStyle(t).fontSize)")
    assert sizes and set(sizes) <= {"15px", "13px", "12.5px", "12px"}, "text is styled without a stylesheet the CSP would block"
    assert probe.errors == [] and probe.csp_violations() == []


@pytest.mark.parametrize("width", [320, 390, 600, 700, 760, 761, 900, 901, 1024, 1140, 1141, 1280, 1920])
def test_project_diagram_is_drawn_at_a_readable_size_at_every_width(open_page, width):
    """The wide layout needs about 700px; where the card is narrower the tall layout is used, so the
    diagram's text never shrinks below about 80% of its design size."""
    page, _ = open_page("projects.html", width=width, height=900)
    page.locator(".proj-figure").scroll_into_view_if_needed()
    poll(lambda: _shown_diagrams(page) and _shown_diagrams(page)[0][1], 4000, page=page)
    layout, scale, height = page.evaluate("""() => {
        const img = [...document.querySelectorAll('.proj-figure img')].find(i => i.offsetParent !== null);
        const wide = img.currentSrc.includes('-wide-'), box = img.getBoundingClientRect();
        return [wide ? 'wide' : 'narrow', box.width / (wide ? 820 : 360), box.height]; }""")
    assert scale >= 0.79, f"{layout} diagram drawn at {scale:.2f} of its size"
    assert height <= 800, f"{layout} diagram is {height:.0f}px tall"


# ---------- Accessibility ----------

def _contrast(page, fg_css, bg_css):
    return page.evaluate(
        r"""([a, b]) => {
            const lum = s => { const v = s.match(/\d+(\.\d+)?/g).slice(0, 3).map(Number).map(c => c / 255)
              .map(c => c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
              return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
            const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
            return (hi + 0.05) / (lo + 0.05); }""",
        [fg_css, bg_css],
    )


def test_search_field_boundary_and_focus_are_visible(open_page):
    page, _ = open_page("publications.html")
    border = page.evaluate("getComputedStyle(document.getElementById('pubSearch')).borderTopColor")
    page_bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert _contrast(page, border, page_bg) >= 3, "text field outline needs 3:1 (WCAG 1.4.11)"
    page.focus("#pubSearch")
    style = page.evaluate("(() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, s.outlineColor, s.outlineWidth]; })()")
    assert style[0] == "solid" and float(style[2].rstrip("px")) >= 2
    assert _contrast(page, style[1], "rgb(255, 255, 255)") >= 3, "focus indicator needs 3:1"


def _axe_violations(page):
    axe_module = pytest.importorskip("axe_playwright_python.sync_playwright")
    results = axe_module.Axe().run(page)
    return [(v["id"], v["impact"], [n["target"] for n in v["nodes"]][:3]) for v in results.response["violations"]]


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_accessibility_axe_desktop(open_page, key):
    # bypass_csp only lets the axe-core test script run; the page itself is unchanged.
    page, _ = open_page(page_file(*key), **DESKTOP, bypass_csp=True)
    assert _axe_violations(page) == []


@pytest.mark.parametrize("key", ALL_PAGES, ids=PAGE_IDS)
def test_accessibility_axe_desktop_dark_mode(open_page, key):
    """Includes axe's colour-contrast rule, so every text in the dark palette is checked."""
    page, _ = open_page(page_file(*key), **DESKTOP, bypass_csp=True, color_scheme="dark")
    assert page.get_attribute("html", "data-theme") == "dark"
    assert _axe_violations(page) == []


@pytest.mark.parametrize("key", [("index", "de"), ("projects", "en"), ("cell-to-cloud", "en"), ("publications", "de")],
                         ids=["de/index", "projects", "cell-to-cloud", "de/publications"])
def test_accessibility_axe_phone_dark_mode_with_menu_open(open_page, key):
    page, _ = open_page(page_file(*key), **PHONE, bypass_csp=True, color_scheme="dark")
    assert _axe_violations(page) == []
    page.click("#menuBtn")
    assert _axe_violations(page) == []


@pytest.mark.parametrize("key", [("index", "en"), ("experience", "de"), ("cell-to-cloud", "en"), ("cell-to-cloud", "de"), ("cv", "de")],
                         ids=["index", "de/experience", "cell-to-cloud", "de/cell-to-cloud", "de/cv"])
def test_accessibility_axe_phone(open_page, key):
    page, _ = open_page(page_file(*key), **PHONE, bypass_csp=True)
    assert _axe_violations(page) == []


def test_accessibility_axe_with_menu_open_and_details_expanded(open_page):
    page, _ = open_page("experience.html", **PHONE, bypass_csp=True)
    page.click("#menuBtn")
    page.click(".toggle")
    assert _axe_violations(page) == []


def test_accessibility_axe_with_manual_workers_and_burst(open_page):
    page, _ = open_page(FLOW, **DESKTOP, bypass_csp=True)
    page.uncheck("#autoScale")
    page.click('[data-workload="screen"]')
    assert _axe_violations(page) == []


@pytest.mark.parametrize("path", ["index.html", "cell-to-cloud.html", "de/experience.html", "de/publications.html"])
def test_keyboard_users_can_reach_every_control(open_page, path):
    page, _ = open_page(path)
    expected = set(page.eval_on_selector_all(
        "a[href], button, input, [tabindex='0']",
        "els => els.filter(e => e.offsetParent !== null && !e.disabled && e.tabIndex >= 0"
        " && getComputedStyle(e).visibility !== 'hidden').map(e => e.id || e.outerHTML.slice(0, 160))",
    ))
    reached = set()
    for _ in range(len(expected) + 15):
        page.keyboard.press("Tab")
        key = page.evaluate(
            "(() => { const e = document.activeElement;"
            " return e.matches('a[href], button, input, [tabindex=\"0\"]') ? (e.id || e.outerHTML.slice(0, 160)) : null; })()"
        )
        if key:
            reached.add(key)
    missing = expected - reached
    assert not missing, f"not reachable with Tab: {sorted(missing)[:5]}"


# ---------- Progressive enhancement ----------

@pytest.mark.parametrize("lang", LANGS)
def test_pages_are_complete_without_javascript(open_page, lang):
    page, probe = open_page(page_file("experience", lang), **PHONE, java_script_enabled=False)
    assert probe.errors == []
    assert page.is_visible("#site-nav"), "navigation must be usable without JavaScript"
    assert page.evaluate("getComputedStyle(document.querySelector('header.side')).position") == "static"
    page.click('.on-page a[href="#certifications"]')
    page.wait_for_timeout(100)
    header = page.locator("header.side").bounding_box()
    heading = page.locator("#cert-h").bounding_box()
    assert heading["y"] >= 0 and heading["y"] >= header["y"] + header["height"], "heading covered by the header"
    assert page.locator("#phd-list li.extra").first.is_visible()
    for hidden in (".toggle", ".js-hint", "#menuBtn", "#themeBtn", "#toTop"):
        assert not page.is_visible(hidden), hidden


def test_cell_to_cloud_without_javascript_shows_the_steps(open_page):
    page, probe = open_page(FLOW, java_script_enabled=False)
    assert probe.errors == []
    assert not page.is_visible(".flow-card")
    assert page.is_visible(".nojs-note"), "the empty 'See it run' section explains itself"
    assert visible_count(page, "#flowSteps li") == 8 and page.is_visible(".why")
