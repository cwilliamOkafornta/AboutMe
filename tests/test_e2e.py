"""End-to-end tests in headless Chromium (Playwright). The local server sends
the same Content-Security-Policy as CloudFront, so anything the production
policy would block fails here too."""

import re

import pytest

from conftest import PAGE

EMAIL = "william.okafornta@gmail.com"
PHONE = {"width": 390, "height": 844}


def wait_until_greater(page, selector, value, timeout_ms=8000):
    """Poll from Python: page.wait_for_function(string) would need eval, which the CSP blocks."""
    waited = 0
    while waited < timeout_ms:
        current = int(page.inner_text(selector))
        if current > value:
            return current
        page.wait_for_timeout(100)
        waited += 100
    raise AssertionError(f"{selector} stayed at {value} for {timeout_ms} ms")


def visible_count(page, selector):
    return page.eval_on_selector_all(selector, "els => els.filter(e => e.offsetParent !== null || e.getClientRects().length).length")


# ---------- Loading, security and layout ----------

@pytest.mark.parametrize("size", [{"width": 1440, "height": 900}, PHONE], ids=["desktop", "phone"])
def test_page_loads_without_errors_or_csp_violations(open_page, base_url, size):
    page, probe = open_page(**size, reduced_motion="no-preference", wait_ms=1500)
    assert probe.response.status == 200
    assert "Okafornta" in page.title()
    assert probe.errors == []
    assert probe.csp_violations() == []
    assert probe.third_party_requests() == [], "the site must not contact third parties"


def test_all_images_and_fonts_load(open_page):
    page, _ = open_page()
    broken = page.eval_on_selector_all("img", "imgs => imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src)")
    assert broken == []
    assert page.evaluate("document.fonts.check('16px \"Public Sans\"') && document.fonts.check('600 16px Literata')")
    loaded = page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
    assert "Public Sans" in loaded and "Literata" in loaded


@pytest.mark.parametrize("width", [320, 375, 414, 768, 900, 1024, 1280, 1920])
def test_no_horizontal_overflow(open_page, width):
    page, _ = open_page(width=width, height=900)
    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 0, f"page is {overflow}px wider than a {width}px viewport"


def test_404_page(open_page):
    page, probe = open_page("does-not-exist")
    assert probe.response.status == 404
    assert "does not exist" in page.inner_text("h1")
    assert page.get_attribute("a.btn.solid", "href") == "/"
    # The only expected message is Chrome reporting the 404 status of the page itself.
    assert [e for e in probe.errors if "does-not-exist" not in e and "status of 404" not in e] == []
    page.click("a.btn.solid")
    page.wait_for_load_state("load")
    assert page.url.endswith("/")
    assert "Okafornta" in page.title()


# ---------- Navigation ----------

def test_navigation_links_reach_their_sections(open_page):
    page, _ = open_page()
    hrefs = page.eval_on_selector_all("#site-nav a", "as => as.map(a => a.getAttribute('href'))")
    assert len(hrefs) >= 10
    for href in hrefs:
        page.click(f'#site-nav a[href="{href}"]')
        page.wait_for_timeout(100)
        box = page.locator(href).bounding_box()
        assert box is not None and box["y"] < 900 and box["y"] + box["height"] > 0, f"{href} not in view"
        assert page.evaluate("location.hash") == href


def test_scrollspy_marks_current_section(open_page):
    page, _ = open_page()
    page.click('#site-nav a[href="#experience"]')
    page.wait_for_timeout(200)
    assert page.get_attribute('#site-nav a[href="#experience"]', "aria-current") == "location"
    assert page.locator('#site-nav a[aria-current]').count() == 1


def test_skip_link_moves_focus_to_main_content(open_page):
    page, _ = open_page()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.className") == "skip"
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    assert page.evaluate("document.activeElement.id") == "content"


def test_back_to_top_button(open_page):
    page, _ = open_page()
    assert not page.is_visible("#toTop")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(200)
    assert page.is_visible("#toTop")
    page.click("#toTop")
    page.wait_for_timeout(200)
    assert page.evaluate("window.pageYOffset") == 0
    assert page.evaluate("document.activeElement.id") == "content"


def test_mobile_menu_and_sticky_header(open_page):
    page, _ = open_page(**PHONE)
    assert not page.is_visible("#site-nav")
    page.click("#menuBtn")
    assert page.is_visible("#site-nav")
    assert page.get_attribute("#menuBtn", "aria-expanded") == "true"
    page.click('#site-nav a[href="#publications"]')
    page.wait_for_timeout(200)
    assert not page.is_visible("#site-nav"), "menu should close after choosing a section"
    assert page.get_attribute("#menuBtn", "aria-expanded") == "false"
    header = page.locator("header.side").bounding_box()
    heading = page.locator("#pub-h").bounding_box()
    assert abs(header["y"]) < 1, "mobile header must stay pinned to the top"
    assert heading["y"] >= header["y"] + header["height"], "section heading is hidden under the sticky header"


def test_mobile_menu_closes_with_escape_and_returns_focus(open_page):
    page, _ = open_page(**PHONE)
    page.click("#menuBtn")
    page.keyboard.press("Escape")
    assert not page.is_visible("#site-nav")
    assert page.evaluate("document.activeElement.id") == "menuBtn"
    assert page.inner_text("#menuBtn") == "Menu"


def test_mobile_menu_closes_when_focus_leaves_it(open_page):
    page, _ = open_page(**PHONE)
    page.click("#menuBtn")
    page.focus('#site-nav a[href="#contact"]')
    page.keyboard.press("Tab")
    assert not page.is_visible("#site-nav"), "focus must not move behind the open menu (WCAG 2.4.11)"
    focused = page.evaluate("document.activeElement.getBoundingClientRect().top")
    header = page.locator("header.side").bounding_box()
    assert focused >= header["y"] + header["height"] - 1


def test_mobile_menu_closes_on_outside_click(open_page):
    page, _ = open_page(**PHONE)
    page.click("#menuBtn")
    page.mouse.click(200, 700)
    assert not page.is_visible("#site-nav")


# ---------- Interactive sections ----------

def test_experience_details_toggle(open_page):
    page, _ = open_page()
    toggle = page.locator(".toggle")
    extras = page.locator("#phd-list li.extra")
    assert extras.count() == 5 and not extras.first.is_visible()
    assert toggle.get_attribute("aria-expanded") == "false"
    toggle.click()
    assert extras.first.is_visible() and visible_count(page, "#phd-list li") == 7
    assert toggle.get_attribute("aria-expanded") == "true" and toggle.inner_text() == "Show fewer details"
    toggle.click()
    assert not extras.first.is_visible()
    assert toggle.inner_text() == "Show all details (5 more)"


def test_skill_filters(open_page):
    page, _ = open_page()
    total = page.locator(".skill").count()
    for chip in page.locator(".chip").all():
        category = chip.get_attribute("data-filter")
        chip.click()
        expected = total if category == "all" else page.locator(f'.skill[data-cat="{category}"]').count()
        assert expected > 0
        assert visible_count(page, ".skill") == expected, category
        assert chip.get_attribute("aria-pressed") == "true"
        assert page.locator('.chip[aria-pressed="true"]').count() == 1
        wanted = f"Showing all {total} skill groups" if expected == total else f"Showing {expected} of {total} skill groups"
        assert page.inner_text("#skillCount") == wanted


def test_publication_search_and_filter(open_page):
    page, _ = open_page()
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


def test_copy_email_button(open_page):
    page, _ = open_page(permissions=["clipboard-read", "clipboard-write"])
    page.click("#copyEmail")
    page.wait_for_selector("#toast.show")
    assert page.inner_text("#toast") == "Email address copied"
    assert page.evaluate("navigator.clipboard.readText()") == EMAIL


def test_print_view_is_a_clean_cv_and_leaves_no_state_behind(open_page):
    page, _ = open_page()
    page.evaluate("window.print = () => { window.__printed = true; }")
    page.click("#printBtn")
    assert page.evaluate("window.__printed") is True
    assert page.locator(".t-item.open").count() == 0, "printing must not change on-screen state"
    page.emulate_media(media="print")
    assert not page.is_visible("header.side")
    assert not page.is_visible("#cell-to-cloud")
    assert page.is_visible(".print-head")
    assert EMAIL in page.inner_text(".print-head")
    assert page.locator("#phd-list li.extra").first.is_visible()
    for screen_only in ("#contact", ".js-hint", ".hero-cta", ".pub-tools", ".site-footer"):
        assert not page.is_visible(screen_only), screen_only
    assert visible_count(page, ".pub") == page.locator(".pub").count()
    page.emulate_media(media="screen")
    assert not page.locator("#phd-list li.extra").first.is_visible()


# ---------- Illustrations ----------

def test_cell_size_slider(open_page):
    page, _ = open_page()
    page.locator("#cellSize").fill("60")
    assert page.inner_text("#sizeOut") == "Cell at 60% of full size."
    assert page.get_attribute("#cellSize", "aria-valuetext") == "60% of full size"
    assert float(page.get_attribute("#spindle ellipse", "rx")) == pytest.approx(168 * 0.6, abs=0.1)
    page.locator("#cellSize").fill("100")
    assert page.inner_text("#sizeOut") == "Cell at full size."


def test_cell_division_replays(open_page):
    page, _ = open_page(reduced_motion="no-preference")
    poles = "Array.from(document.querySelectorAll('#spindle circle')).map(c => +c.getAttribute('cx'))"
    page.click("#replay")
    page.wait_for_timeout(150)
    start = page.evaluate(poles)
    page.wait_for_timeout(2000)
    later = page.evaluate(poles)
    assert max(later) - min(later) > max(start) - min(start) + 20, "spindle should elongate during the replay"


def test_pipeline_diagram_structure_and_workers(open_page):
    page, _ = open_page()
    assert page.get_attribute("#flow", "viewBox") == "0 0 880 300"
    assert page.locator("#flow .node").count() == 6
    assert page.locator("#flow .box").count() == 3
    for workers, label in ((6, "6 workers"), (1, "1 worker"), (4, "4 workers")):
        page.locator("#workers").fill(str(workers))
        assert page.locator("#flow .box").count() == workers
        assert page.inner_text("#workersOut") == label


def test_pipeline_switches_to_vertical_layout_on_phones(open_page):
    page, _ = open_page(**PHONE)
    assert page.get_attribute("#flow", "viewBox") == "0 0 380 620"
    assert "is-vertical" in page.get_attribute("#flow", "class")


def test_pipeline_animates_and_can_be_paused(open_page):
    page, _ = open_page(reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    page.locator("#workers").fill("6")
    start = int(page.inner_text("#doneOut"))
    wait_until_greater(page, "#doneOut", start)
    page.click("#flowToggle")
    assert page.inner_text("#flowToggle") == "Play animation"
    paused = page.inner_text("#doneOut")
    page.wait_for_timeout(1500)
    assert page.inner_text("#doneOut") == paused, "animation must stop when paused (WCAG 2.2.2)"
    page.click("#flowToggle")
    assert page.inner_text("#flowToggle") == "Pause animation"
    wait_until_greater(page, "#doneOut", int(paused))


def test_pipeline_respects_reduced_motion(open_page):
    page, _ = open_page(reduced_motion="reduce")
    page.locator("#flow").scroll_into_view_if_needed()
    assert page.inner_text("#flowToggle") == "Play animation"
    assert page.locator("#flow rect.pk-pixel, #flow rect.pk-feature, #flow rect.pk-sample").count() > 0, "static snapshot should show data"
    before = page.inner_text("#doneOut")
    page.wait_for_timeout(1200)
    assert page.inner_text("#doneOut") == before


def test_pipeline_steps_highlight_matching_diagram_stage(open_page):
    page, _ = open_page()
    page.hover('#flowSteps li[data-step="3"]')
    assert "is-active" in page.get_attribute('#flow .node[data-step="3"]', "class")
    page.mouse.move(0, 0)
    assert "is-active" not in page.get_attribute('#flow .node[data-step="3"]', "class")


def _flow_packets(page):
    return page.eval_on_selector_all(
        "#flow rect.pk-sample, #flow rect.pk-pixel, #flow rect.pk-feature",
        "els => els.filter(e => e.getAttribute('visibility') !== 'hidden').map(e => ({"
        " x: +e.getAttribute('x') + +e.getAttribute('width') / 2,"
        " y: +e.getAttribute('y') + +e.getAttribute('height') / 2 }))",
    )


def test_pipeline_reroutes_packets_when_workers_change(open_page):
    page, _ = open_page(reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    page.locator("#workers").fill("6")
    page.wait_for_timeout(2500)
    for workers in (1, 6, 2):
        page.locator("#workers").fill(str(workers))
        page.wait_for_timeout(120)
        boxes = page.eval_on_selector_all("#flow .box", "bs => bs.map(b => ({x: +b.getAttribute('x'), y: +b.getAttribute('y'),"
                                          " w: +b.getAttribute('width'), h: +b.getAttribute('height')}))")
        assert len(boxes) == workers
        left, right = min(b["x"] for b in boxes), max(b["x"] + b["w"] for b in boxes)
        for pk in _flow_packets(page):
            if left + 4 < pk["x"] < right - 4:  # inside the worker column: must sit in a box
                assert any(b["y"] - 1 <= pk["y"] <= b["y"] + b["h"] + 1 for b in boxes), (workers, pk, boxes)
        for i, busy in enumerate(page.eval_on_selector_all("#flow .box", "bs => bs.map(b => b.classList.contains('busy'))")):
            if busy:
                b = boxes[i]
                assert any(b["x"] <= pk["x"] <= b["x"] + b["w"] and b["y"] <= pk["y"] <= b["y"] + b["h"] for pk in _flow_packets(page))


def test_pipeline_backlog_waits_in_s3_not_over_lambda(open_page):
    page, _ = open_page(reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    page.locator("#workers").fill("1")
    page.wait_for_timeout(6000)
    lam = page.eval_on_selector('#flow .node[data-step="4"] .node-bg', "r => ({x: +r.getAttribute('x'), y: +r.getAttribute('y'),"
                                " w: +r.getAttribute('width'), h: +r.getAttribute('height')})")
    first = _flow_packets(page)
    page.wait_for_timeout(400)
    second = _flow_packets(page)
    parked = [p for p in first if p in second
              and lam["x"] <= p["x"] <= lam["x"] + lam["w"] and lam["y"] <= p["y"] <= lam["y"] + lam["h"]]
    assert parked == [], "queued packets should not pile up over the Lambda stage"
    assert int(page.inner_text("#queueOut")) > 0, "one worker should leave a visible backlog"


def test_pipeline_counter_not_inflated_by_resizing(open_page):
    page, _ = open_page()
    page.locator("#flow").scroll_into_view_if_needed()
    before = page.inner_text("#doneOut")
    for width in (600, 1440, 600, 1440, 600, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(80)
    assert page.inner_text("#doneOut") == before


def test_animations_stop_when_reduced_motion_is_switched_on(open_page):
    page, _ = open_page(reduced_motion="no-preference")
    page.locator("#flow").scroll_into_view_if_needed()
    assert page.inner_text("#flowToggle") == "Pause animation"
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_timeout(100)
    assert page.inner_text("#flowToggle") == "Play animation"
    before = page.inner_text("#doneOut")
    page.wait_for_timeout(1200)
    assert page.inner_text("#doneOut") == before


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
    page, _ = open_page()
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


@pytest.mark.parametrize("size", [{"width": 1440, "height": 900}, PHONE], ids=["desktop", "phone"])
def test_accessibility_axe(open_page, size):
    # bypass_csp only lets the axe-core test script run; the page itself is unchanged.
    page, _ = open_page(**size, bypass_csp=True)
    assert _axe_violations(page) == []


def test_accessibility_axe_with_menu_open_and_details_expanded(open_page):
    page, _ = open_page(**PHONE, bypass_csp=True)
    page.click("#menuBtn")
    page.click(".toggle")
    assert _axe_violations(page) == []


def test_keyboard_users_can_reach_every_control(open_page):
    page, _ = open_page()
    expected = set(page.eval_on_selector_all(
        "a[href], button, input",
        "els => els.filter(e => e.offsetParent !== null && !e.disabled && e.tabIndex >= 0"
        " && getComputedStyle(e).visibility !== 'hidden').map(e => e.id || e.outerHTML.slice(0, 160))",
    ))
    reached = set()
    for _ in range(len(expected) + 10):
        page.keyboard.press("Tab")
        key = page.evaluate(
            "(() => { const e = document.activeElement;"
            " return e.matches('a[href], button, input') ? (e.id || e.outerHTML.slice(0, 160)) : null; })()"
        )
        if key:
            reached.add(key)
    missing = expected - reached
    assert not missing, f"not reachable with Tab: {sorted(missing)[:5]}"


# ---------- Progressive enhancement ----------

def test_page_is_complete_without_javascript(open_page):
    page, probe = open_page(**PHONE, java_script_enabled=False)
    assert probe.errors == []
    assert page.is_visible("#site-nav"), "navigation must be usable without JavaScript"
    assert page.evaluate("getComputedStyle(document.querySelector('header.side')).position") == "static"
    page.click('#site-nav a[href="#publications"]')
    page.wait_for_timeout(100)
    header = page.locator("header.side").bounding_box()
    heading = page.locator("#pub-h").bounding_box()
    assert heading["y"] >= 0 and heading["y"] >= header["y"] + header["height"], "heading covered by the header"
    assert page.locator("#phd-list li.extra").first.is_visible()
    assert visible_count(page, ".pub") == page.locator(".pub").count()
    for hidden in (".toggle", ".js-hint", ".filters", ".pub-tools", "#copyEmail", ".flow-card", ".cell-card", "#menuBtn"):
        assert not page.is_visible(hidden), hidden
    assert re.search(r"william\.okafornta@gmail\.com", page.inner_text("#contact"))
