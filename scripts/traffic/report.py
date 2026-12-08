"""Turn classified requests into the figures of the traffic report.

"Page requests" leave out the design files (stylesheets, scripts, fonts, images): a reader's
browser loads several of them for every page, a crawler none, so counting them would make
people look more numerous than they are. "Page views" are pages delivered to people.
"Visitors" are distinct pairs of network address and browser: an estimate, since one person can
use several devices and several people can share an address.
"""

from __future__ import annotations

import ipaddress
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .classify import CATEGORIES, Verdict, is_asset, is_page
from .logs import ReadStats, Request
from .names import country_name, network_name, referrer_name

import build  # scripts/build.py: the page list and addresses of the site

try:
    from zoneinfo import ZoneInfo
    LOCAL = ZoneInfo("Europe/Berlin")
    LOCAL_NAME = "Berlin time"
except Exception:  # no time zone database (rare): stay in UTC
    LOCAL = timezone.utc
    LOCAL_NAME = "UTC"

ROOT = Path(__file__).resolve().parents[2]

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@dataclass
class BotRow:
    name: str
    category: str
    requests: int
    pages: int
    robots: bool
    first: datetime
    last: datetime


@dataclass
class ClientRow:
    source: str
    network: str
    country: str
    client: str
    category: str
    reason: str
    requests: int
    pages: int
    peak: int
    last: datetime
    user_agent: str


@dataclass
class ScanRow:
    path: str
    requests: int
    sources: int
    last: datetime


@dataclass
class Report:
    site: str
    start: date
    end: date
    generated: datetime
    sample: bool = False
    timezone: str = LOCAL_NAME
    days: list[date] = field(default_factory=list)
    daily: dict[str, list[int]] = field(default_factory=dict)      # page requests per category and day
    daily_views: list[int] = field(default_factory=list)
    daily_visitors: list[int] = field(default_factory=list)
    totals: dict[str, int] = field(default_factory=dict)            # page requests per category
    requests: int = 0
    asset_requests: int = 0
    page_requests: int = 0
    page_views: int = 0
    visitors: int = 0
    pages: list[tuple[str, str, int]] = field(default_factory=list)  # label, path, views
    languages: list[tuple[str, int]] = field(default_factory=list)
    referrers: list[tuple[str, int]] = field(default_factory=list)
    countries: list[tuple[str, str, int]] = field(default_factory=list)  # name, code, visitors
    browsers: list[tuple[str, int]] = field(default_factory=list)
    devices: list[tuple[str, int]] = field(default_factory=list)
    systems: list[tuple[str, int]] = field(default_factory=list)
    heatmap: list[list[int]] = field(default_factory=list)          # [weekday][hour] page views
    bots: list[BotRow] = field(default_factory=list)
    clients: list[ClientRow] = field(default_factory=list)
    scans: list[ScanRow] = field(default_factory=list)
    scan_requests: int = 0
    scan_sources: int = 0
    scan_networks: list[tuple[str, int]] = field(default_factory=list)  # network, probes
    scan_refused: int = 0                                           # scan requests answered with an error
    not_found: list[tuple[str, int]] = field(default_factory=list)
    cache_hit_rate: float | None = None
    median_ms: float | None = None
    p95_ms: float | None = None
    bytes_served: int = 0
    client_errors: int = 0
    server_errors: int = 0
    files: int = 0
    lines: int = 0
    skipped: int = 0


def shorten_ip(ip: str) -> str:
    """An address with its last part removed: 203.0.113.x, or the /48 network for IPv6."""
    try:
        address = ipaddress.ip_address(ip.strip())
    except ValueError:
        return "unknown"
    if address.version == 4:
        return ".".join(str(address).split(".")[:3]) + ".x"
    return f"{ipaddress.ip_network(f'{address}/48', strict=False).network_address}/48"


def page_labels() -> dict[str, str]:
    """Public path of every page -> readable label, e.g. "/de/cv.html" -> "CV (German)"."""
    strings = json.loads((ROOT / "src" / "strings.json").read_text(encoding="utf-8"))
    labels = {}
    for lang in build.LANGS:
        for page in build.PAGES:
            name = strings["en"]["pages"][page]["nav"]
            labels["/" + build.page_path(page, lang)] = f"{name} ({'German' if lang == 'de' else 'English'})"
    return labels


def browser_family(agent: str) -> str:
    for needle, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser", "Samsung Internet"),
                         ("Vivaldi", "Vivaldi"), ("Firefox/", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"),
                         ("Chrome/", "Chrome"), ("Safari/", "Safari")):
        if needle in agent:
            return name
    return "Other"


def device_type(agent: str) -> str:
    if "iPad" in agent or "Tablet" in agent or ("Android" in agent and "Mobile" not in agent):
        return "Tablet"
    if "Mobi" in agent or "iPhone" in agent:
        return "Phone"
    return "Desktop"


def operating_system(agent: str) -> str:
    for needle, name in (("Windows", "Windows"), ("iPhone", "iOS"), ("iPad", "iPadOS"), ("Android", "Android"),
                         ("CrOS", "ChromeOS"), ("Mac OS X", "macOS"), ("Macintosh", "macOS"), ("Linux", "Linux")):
        if needle in agent:
            return name
    return "Other"


def client_name(verdict: Verdict, agent: str) -> str:
    """What a scraper calls itself; browser look-alikes by the browser they imitate."""
    if verdict.name != "Browser look-alike":
        return verdict.name
    return f"Looks like {browser_family(agent)} on {operating_system(agent)}"


def _ranked(counter: Counter, limit: int | None = None) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def own_hosts(site: str) -> set[str]:
    host = (urlsplit(site).hostname or site).lower()
    return {host, "www." + host} if host else set()


def build_report(requests: list[Request], verdicts: list[Verdict], *, site: str, start: date, end: date,
                 generated: datetime | None = None, stats: ReadStats | None = None, sample: bool = False) -> Report:
    report = Report(site=(urlsplit(site).hostname or site).lower(), start=start, end=end,
                    generated=generated or datetime.now(timezone.utc), sample=sample)
    if stats:
        report.files, report.lines, report.skipped = stats.files, stats.lines, stats.skipped
    report.days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    day_index = {d: i for i, d in enumerate(report.days)}
    keys = [key for key, _ in CATEGORIES]
    report.daily = {key: [0] * len(report.days) for key in keys}
    report.daily_views = [0] * len(report.days)
    daily_visitors = [set() for _ in report.days]
    report.totals = dict.fromkeys(keys, 0)
    report.heatmap = [[0] * 24 for _ in WEEKDAYS]
    labels = page_labels()
    hosts = own_hosts(site)

    pages, languages, referrers, not_found = Counter(), Counter(), Counter(), Counter()
    visitors: dict[tuple[str, str], Request] = {}
    bots: dict[tuple[str, str], dict] = {}
    clients: dict[tuple[str, str], dict] = {}
    scans: dict[str, dict] = {}
    scan_sources: set[str] = set()
    scan_networks = Counter()
    cache, durations = Counter(), []

    for request, verdict in zip(requests, verdicts):
        local = request.time.astimezone(LOCAL)
        i = day_index.get(local.date())
        if i is None:
            continue
        report.requests += 1
        report.bytes_served += request.size
        if 400 <= request.status < 500:
            report.client_errors += 1
        elif request.status >= 500:
            report.server_errors += 1
        if request.edge_result in ("Hit", "RefreshHit", "Miss"):
            cache["hit" if request.edge_result != "Miss" else "miss"] += 1
        asset = is_asset(request.path)
        if asset:
            report.asset_requests += 1
        else:
            report.page_requests += 1
            report.daily[verdict.category][i] += 1
            report.totals[verdict.category] += 1
        category = verdict.category

        if category == "people":
            key = (request.ip, request.user_agent)
            visitors.setdefault(key, request)
            daily_visitors[i].add(key)
            if is_page(request):
                report.page_views += 1
                report.daily_views[i] += 1
                report.heatmap[local.weekday()][local.hour] += 1
                pages[request.path] += 1
                languages["German" if request.path.startswith("/de/") else "English"] += 1
                durations.append(request.seconds * 1000)
                ref = urlsplit(request.referrer).hostname if request.referrer else None
                ref = (ref or "").lower().removeprefix("www.")
                if ref and ref not in hosts and "www." + ref not in hosts and not ref.endswith(".cloudfront.net"):
                    referrers[referrer_name(ref)] += 1
                elif not ref:
                    referrers["Direct or unknown"] += 1
            elif request.status == 404:
                not_found[request.path[:120]] += 1

        if category in ("search", "ai", "bots"):
            row = bots.setdefault((verdict.name, category), {"requests": 0, "pages": 0, "robots": False,
                                                             "first": request.time, "last": request.time})
            row["requests"] += 1
            row["pages"] += 0 if asset else 1
            row["robots"] |= request.path == "/robots.txt"
            row["last"] = request.time

        if category == "scrapers":
            key = (request.ip, request.user_agent)
            row = clients.setdefault(key, {"request": request, "verdict": verdict, "requests": 0, "pages": 0,
                                           "minutes": Counter(), "last": request.time})
            row["requests"] += 1
            if not asset:
                row["pages"] += 1
                row["minutes"][request.time.replace(second=0, microsecond=0)] += 1
            row["last"] = request.time

        if category == "scans":
            report.scan_requests += 1
            report.scan_refused += request.status >= 400
            source = shorten_ip(request.ip)
            scan_sources.add(source)
            scan_networks[network_name(request.asn)] += 1
            path = request.path[:120] if request.method in ("GET", "HEAD") else f"{request.method} {request.path[:110]}"
            row = scans.setdefault(path, {"requests": 0, "sources": set(), "last": request.time})
            row["requests"] += 1
            row["sources"].add(source)
            row["last"] = request.time

    report.daily_visitors = [len(s) for s in daily_visitors]
    report.visitors = len(visitors)
    report.pages = [(labels.get(path, path), path, n) for path, n in _ranked(pages)]
    report.languages = _ranked(languages)
    report.referrers = _ranked(referrers)
    report.not_found = _ranked(not_found)
    countries = Counter(r.country for r in visitors.values())
    report.countries = [(country_name(code), code, n) for code, n in _ranked(countries)]
    report.browsers = _ranked(Counter(browser_family(r.user_agent) for r in visitors.values()))
    report.devices = _ranked(Counter(device_type(r.user_agent) for r in visitors.values()))
    report.systems = _ranked(Counter(operating_system(r.user_agent) for r in visitors.values()))
    report.bots = sorted((BotRow(name, category, v["requests"], v["pages"], v["robots"], v["first"], v["last"])
                          for (name, category), v in bots.items()), key=lambda b: (-b.requests, b.name))
    report.clients = sorted((ClientRow(source=shorten_ip(ip), network=network_name(v["request"].asn),
                                       country=country_name(v["request"].country), client=client_name(v["verdict"], agent),
                                       category="scrapers", reason=v["verdict"].reason, requests=v["requests"],
                                       pages=v["pages"], peak=max(v["minutes"].values(), default=0), last=v["last"],
                                       user_agent=agent)
                             for (ip, agent), v in clients.items()), key=lambda c: (-c.requests, c.source))
    report.scans = sorted((ScanRow(path, v["requests"], len(v["sources"]), v["last"]) for path, v in scans.items()),
                          key=lambda s: (-s.requests, s.path))
    report.scan_sources = len(scan_sources)
    report.scan_networks = _ranked(scan_networks)
    if cache:
        report.cache_hit_rate = cache["hit"] / (cache["hit"] + cache["miss"])
    if durations:
        report.median_ms = statistics.median(durations)
        report.p95_ms = _percentile(durations, 0.95)
    return report
