"""Realistic sample logs, for previewing the report and for the tests.

Every address comes from the ranges reserved for documentation (RFC 5737 and RFC 3849), so the
sample holds no real person's data. Reports built from it are labelled "Sample data".
"""

from __future__ import annotations

import gzip
import json
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
AGENTS = [  # (user agent, weight)
    (CHROME, 34),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15", 14),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1", 14),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0", 12),
    ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36", 10),
    ("Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0", 8),
    ("Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36", 3),
    ("Mozilla/5.0 (iPad; CPU OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1", 3),
]
COUNTRIES = [("DE", 3320, 40), ("DE", 3209, 12), ("NG", 29465, 9), ("US", 7922, 8), ("GB", 2856, 6), ("NL", 1103, 5),
             ("CH", 3303, 4), ("AT", 8447, 3), ("FR", 3215, 3), ("IN", 9829, 3), ("PL", 5617, 2), ("DE", 680, 5)]
REFERRERS = [("", 30), ("https://www.linkedin.com/", 30), ("https://www.google.com/", 14), ("https://github.com/", 6),
             ("https://chatgpt.com/", 3), ("https://www.xing.com/", 3), ("https://scholar.google.com/", 2),
             ("https://www.stepstone.de/", 3), ("https://teams.microsoft.com/", 3), ("https://duckduckgo.com/", 2),
             ("https://orcid.org/", 3), ("https://www.bing.com/", 1)]
PAGES = [("index", 30), ("experience", 18), ("projects", 14), ("cv", 12), ("skills", 9), ("publications", 8),
         ("cell-to-cloud", 6), ("privacy", 3)]
ASSETS = ["/assets/css/site.css", "/assets/js/theme.js", "/assets/js/site.js", "/assets/fonts/public-sans-latin-wght-normal.woff2",
          "/assets/fonts/literata-latin-wght-normal.woff2", "/assets/img/portrait.jpg", "/assets/img/favicon.svg"]
SCAN_PATHS = ["/.env", "/wp-login.php", "/.git/config", "/xmlrpc.php", "/phpmyadmin/index.php", "/admin", "/.aws/credentials",
              "/vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php", "/cgi-bin/luci", "/server-status", "/config.php",
              "/wp-content/plugins/", "/backup.zip", "/.DS_Store", "/api/v1/users", "/boaform/admin/formLogin"]


def _pick(rng: random.Random, weighted):
    items, weights = zip(*[(item[:-1] if len(item) > 2 else item[0], item[-1]) for item in weighted])
    return rng.choices(items, weights=weights)[0]


def _ip(rng: random.Random) -> str:
    if rng.random() < 0.15:
        return f"2001:db8:{rng.randrange(1, 0xffff):x}:{rng.randrange(0, 0xffff):x}::{rng.randrange(1, 0xffff):x}"
    return f"{rng.choice(('192.0.2', '198.51.100', '203.0.113'))}.{rng.randrange(1, 255)}"


def _record(when: datetime, ip: str, country: str, asn: int, path: str, agent: str, *, status=200, method="GET",
            referrer="", content_type=None, size=None, result="Hit", seconds=None, host="chukwuebukaokafornta.com"):
    if content_type is None:
        content_type = ("text/css" if path.endswith(".css") else "text/javascript" if path.endswith(".js")
                        else "font/woff2" if path.endswith(".woff2") else "image/jpeg" if path.endswith(".jpg")
                        else "image/svg+xml" if path.endswith(".svg") else "text/plain" if path.endswith(".txt")
                        else "application/xml" if path.endswith(".xml") else "text/html")
    return {
        "date": when.strftime("%Y-%m-%d"), "time": when.strftime("%H:%M:%S"), "c-ip": ip, "c-country": country,
        "asn": str(asn), "cs-method": method, "x-host-header": host, "cs-uri-stem": path, "sc-status": str(status),
        "sc-content-type": content_type, "sc-bytes": str(size if size is not None else 9000),
        "time-taken": f"{seconds if seconds is not None else 0.012:.3f}", "x-edge-result-type": result,
        "cs(Referer)": referrer or "-", "cs(User-Agent)": quote(agent, safe="/;:()+,._-") if agent else "-",
    }


def page_path(page: str, german: bool) -> str:
    folder = "/de/" if german else "/"
    return folder if page == "index" else f"{folder}{page}.html"


def generate(end: date, days: int = 30, seed: int = 7) -> list[dict]:
    """Sample log records for the `days` days up to and including `end`, oldest first."""
    rng = random.Random(seed)
    records: list[dict] = []
    start = end - timedelta(days=days - 1)
    for offset in range(days):
        day = start + timedelta(days=offset)
        weekday = day.weekday()
        base = datetime.combine(day, time(0, 0), tzinfo=timezone.utc)

        def at(hour_weights=None, *, rng=rng, base=base):
            hour = rng.choices(range(24), weights=hour_weights or [1] * 24)[0]
            return base + timedelta(hours=hour, minutes=rng.randrange(60), seconds=rng.randrange(60))

        office = [1, 1, 1, 1, 1, 2, 4, 7, 10, 11, 10, 9, 8, 9, 10, 9, 8, 6, 5, 5, 4, 3, 2, 1]
        # People: more on weekdays, mostly during working hours (Berlin is UTC+1 in winter).
        for _ in range(rng.randint(14, 24) if weekday < 5 else rng.randint(5, 10)):
            when = at(office)
            ip, agent = _ip(rng), _pick(rng, AGENTS)
            country, asn = _pick(rng, COUNTRIES)
            german = country in ("DE", "AT", "CH") and rng.random() < 0.45
            referrer = _pick(rng, REFERRERS)
            for asset in ASSETS:
                records.append(_record(when + timedelta(milliseconds=300), ip, country, asn, asset, agent,
                                       referrer="https://chukwuebukaokafornta.com/"))
            for step in range(rng.choices((1, 2, 3, 4, 6), weights=(30, 25, 20, 15, 10))[0]):
                page = "index" if step == 0 and rng.random() < 0.6 else _pick(rng, PAGES)
                records.append(_record(when, ip, country, asn, page_path(page, german), agent, referrer=referrer,
                                       seconds=rng.uniform(0.004, 0.09), result=rng.choice(("Hit", "Hit", "Hit", "Miss"))))
                referrer, when = "https://chukwuebukaokafornta.com/", when + timedelta(seconds=rng.randint(20, 240))
            if rng.random() < 0.04:
                records.append(_record(when, ip, country, asn, "/en/", agent, status=404))

        # Search engines: daily, reading robots.txt first.
        for agent, asn, visits in (("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", 15169, 8),
                                   ("Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)", 8075, 5),
                                   ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/13.1.1 Safari/605.1.15 (Applebot/0.1; +http://www.apple.com/go/applebot)", 714, 1),
                                   ("DuckDuckBot/1.1; (+http://duckduckgo.com/duckduckbot.html)", 16509, 1)):
            ip, when = _ip(rng), at()
            records.append(_record(when, ip, "US", asn, "/robots.txt", agent))
            for _ in range(rng.randint(max(1, visits - 3), visits + 2)):
                when += timedelta(minutes=rng.randint(1, 50))
                records.append(_record(when, ip, "US", asn, page_path(_pick(rng, PAGES), rng.random() < 0.4), agent))

        # AI crawlers: in bursts.
        ai = (("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)", 8075, 3),
              ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)", 16509, 5),
              ("Mozilla/5.0 (compatible; Bytespider; spider-feedback@bytedance.com)", 396982, 2),
              ("CCBot/2.0 (https://commoncrawl.org/faq/)", 16509, 9),
              ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)", 16509, 6),
              ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot", 8075, 4))
        for agent, asn, every in ai:
            if offset % every == seed % every:
                ip, when = _ip(rng), at()
                records.append(_record(when, ip, "US", asn, "/robots.txt", agent))
                for page, _ in PAGES[: rng.randint(3, len(PAGES))]:
                    for german in (False, True):
                        when += timedelta(seconds=rng.randint(2, 30))
                        records.append(_record(when, ip, "US", asn, page_path(page, german), agent))

        # Link previews when the site is shared, and the live check after each deploy.
        for agent, chance in (("LinkedInBot/1.0 (compatible; Mozilla/5.0; Apache-HttpClient +http://www.linkedin.com)", 0.5),
                              ("Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)", 0.15),
                              ("Mozilla/5.0 (Windows NT 6.1; WOW64) SkypeUriPreview Preview/0.5 skype-url-preview@microsoft.com", 0.2),
                              ("Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)", 0.25),
                              ("Mozilla/5.0 (compatible; archive.org_bot +http://archive.org/details/archive.org_bot)", 0.05)):
            if rng.random() < chance:
                records.append(_record(at(office), _ip(rng), "US", 16509, "/", agent))
        if offset % 2 == 0:
            ip, when = _ip(rng), at(office)
            for lang in (False, True):
                for page, _ in PAGES:
                    records.append(_record(when, ip, "US", 16509, page_path(page, lang), "cv-site-check"))

        # Scrapers and scripts.
        if offset % 6 == 2:
            ip, when = _ip(rng), at()
            for page, _ in PAGES:
                for german in (False, True):
                    when += timedelta(seconds=1)
                    records.append(_record(when, ip, "SG", 14061, page_path(page, german), "python-requests/2.32.3"))
        if offset % 9 == 4:
            ip, when = _ip(rng), at()
            for _ in range(42):  # a browser look-alike on a cloud server, far too fast for a reader
                when += timedelta(seconds=1)
                records.append(_record(when, ip, "FI", 24940, page_path(_pick(rng, PAGES), rng.random() < 0.5), CHROME))
        if offset % 7 == 1:
            records.append(_record(at(), _ip(rng), "NL", 14061, "/", "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"))
            records.append(_record(at(), _ip(rng), "US", 16509, "/cv.html",
                                   "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0.0.0 Safari/537.36"))
        if rng.random() < 0.5:
            records.append(_record(at(), _ip(rng), "US", 16276, "/", "curl/8.5.0"))
        if rng.random() < 0.3:
            records.append(_record(at(), _ip(rng), "CN", 4134, "/", ""))

        # Vulnerability scans: a steady background of probes, answered with the 404 page.
        for _ in range(rng.randint(8, 30)):
            ip, when = _ip(rng), at()
            country, asn = rng.choice((("US", 14061), ("NL", 60781), ("DE", 24940), ("CN", 4134), ("RU", 49505), ("US", 16509)))
            agent = rng.choice((CHROME, "Mozilla/5.0 zgrab/0.x", "", "Mozilla/5.0 (compatible; CensysInspect/1.1; +https://about.censys.io/)"))
            for path in rng.sample(SCAN_PATHS, rng.randint(1, 4)):
                records.append(_record(when, ip, country, asn, path, agent, status=404, result="Error"))
        if rng.random() < 0.3:
            records.append(_record(at(), _ip(rng), "US", 14061, "/", CHROME, method="POST", status=403, result="Error"))

    records.sort(key=lambda r: (r["date"], r["time"]))
    return records


def write_sample(folder: Path, end: date, days: int = 30, seed: int = 7) -> Path:
    """Write sample logs as one gzip-compressed JSON-lines file per day, like CloudFront does."""
    folder = Path(folder) / "AWSLogs" / "000000000000" / "CloudFront"
    folder.mkdir(parents=True, exist_ok=True)
    by_day: dict[str, list[dict]] = {}
    for record in generate(end, days, seed):
        by_day.setdefault(record["date"], []).append(record)
    for day, records in by_day.items():
        payload = "\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n"
        (folder / f"EXAMPLE123.{day}.sample.gz").write_bytes(gzip.compress(payload.encode("utf-8"), mtime=0))
    return folder
