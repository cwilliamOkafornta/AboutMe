"""Tell people, search engines, AI crawlers, other bots, scrapers and vulnerability scans apart.

Each request first gets a source from what it asks for and how it names itself:
1. a probe for files this site never had (/.env, /wp-login.php, ...) or an unusual method is a scan;
2. a known crawler is recognised by its user agent, and the big search engines are checked against
   their own networks, so a scraper that claims to be Googlebot is caught;
3. HTTP libraries, headless browsers and empty user agents are scripts;
4. anything else that calls itself a bot, crawler or spider is another bot;
5. a normal browser is a person.
Then each "person" (one address and user agent) is checked for behaviour no reader shows: many
pages within a minute, pages without the styles and scripts a browser loads, browsing from a
cloud network without loading the page design, or reading robots.txt.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .logs import Request
from .names import DATA_CENTRES, VERIFIED_CRAWLERS, network_name

# Fixed order: it is also the colour order of every chart and the row order of every table.
CATEGORIES = (
    ("people", "People"),
    ("search", "Search engines"),
    ("ai", "AI crawlers"),
    ("bots", "Other bots"),
    ("scrapers", "Scrapers & scripts"),
    ("scans", "Vulnerability scans"),
)
CATEGORY_NAMES = dict(CATEGORIES)
CATEGORY_HELP = {
    "people": "Visitors using a normal web browser.",
    "search": "Search engine crawlers, checked against the search engine's own network where possible.",
    "ai": "Crawlers that collect pages for AI models, and AI assistants fetching a page for a user.",
    "bots": "Link previews (LinkedIn, Slack, Teams, ...), uptime and SEO tools, archives and the site's own live check.",
    "scrapers": "HTTP libraries, headless browsers, missing user agents, fake crawlers and browser look-alikes that behave like programs.",
    "scans": "Requests for files this site never had (/.env, /wp-login.php, ...) or with unusual methods: automated attacks.",
}

_KNOWN = [
    # AI crawlers and assistants
    (r"GPTBot", "OpenAI GPTBot", "ai"),
    (r"ChatGPT-User", "ChatGPT (on behalf of a user)", "ai"),
    (r"OAI-SearchBot", "OpenAI SearchBot", "ai"),
    (r"ClaudeBot", "Anthropic ClaudeBot", "ai"),
    (r"Claude-User", "Claude (on behalf of a user)", "ai"),
    (r"Claude-SearchBot", "Claude SearchBot", "ai"),
    (r"anthropic-ai|Claude-Web", "Anthropic", "ai"),
    (r"PerplexityBot", "PerplexityBot", "ai"),
    (r"Perplexity-User", "Perplexity (on behalf of a user)", "ai"),
    (r"CCBot", "Common Crawl CCBot", "ai"),
    (r"Bytespider", "ByteDance Bytespider", "ai"),
    (r"Amazonbot", "Amazonbot", "ai"),
    (r"meta-externalagent|meta-externalfetcher|FacebookBot", "Meta AI crawler", "ai"),
    (r"Google-CloudVertexBot", "Google Vertex AI", "ai"),
    (r"cohere-ai|cohere-training-data-crawler", "Cohere", "ai"),
    (r"MistralAI-User", "Mistral (on behalf of a user)", "ai"),
    (r"DuckAssistBot", "DuckDuckGo DuckAssist", "ai"),
    (r"Diffbot", "Diffbot", "ai"),
    (r"YouBot", "You.com YouBot", "ai"),
    (r"AI2Bot|Ai2Bot", "Ai2 crawler", "ai"),
    (r"Timpibot", "Timpibot", "ai"),
    (r"ImagesiftBot", "ImagesiftBot", "ai"),
    (r"omgili", "Webz.io", "ai"),
    # Search engines
    (r"Googlebot|Google-InspectionTool|Storebot-Google|AdsBot-Google", "Googlebot", "search"),
    (r"bingbot|BingPreview|msnbot", "Bingbot", "search"),
    (r"Applebot", "Applebot", "search"),
    (r"DuckDuckBot", "DuckDuckBot", "search"),
    (r"Yandex", "YandexBot", "search"),
    (r"Baiduspider", "Baiduspider", "search"),
    (r"Slurp", "Yahoo Slurp", "search"),
    (r"SeznamBot", "SeznamBot", "search"),
    (r"Qwantbot|Qwantify", "Qwantbot", "search"),
    (r"MojeekBot", "MojeekBot", "search"),
    (r"PetalBot", "Huawei PetalBot", "search"),
    (r"Sogou", "Sogou", "search"),
    # Link previews, monitors, SEO tools, archives
    (r"cv-site-check", "Live check (GitHub Actions)", "bots"),
    (r"LinkedInBot", "LinkedIn link preview", "bots"),
    (r"facebookexternalhit|Facebot", "Facebook / iMessage link preview", "bots"),
    (r"Twitterbot", "X (Twitter) link preview", "bots"),
    (r"Slackbot", "Slack link preview", "bots"),
    (r"Discordbot", "Discord link preview", "bots"),
    (r"WhatsApp", "WhatsApp link preview", "bots"),
    (r"TelegramBot", "Telegram link preview", "bots"),
    (r"SkypeUriPreview|MicrosoftPreview", "Microsoft Teams link preview", "bots"),
    (r"XING-contenttabreceiver", "XING link preview", "bots"),
    (r"Pinterest", "Pinterest", "bots"),
    (r"redditbot", "Reddit link preview", "bots"),
    (r"Mastodon", "Mastodon link preview", "bots"),
    (r"Iframely|Embedly", "Embed service", "bots"),
    (r"GoogleOther|Google-PageRenderer|Google-Read-Aloud|FeedFetcher-Google|APIs-Google", "Google (other services)", "bots"),
    (r"UptimeRobot", "UptimeRobot", "bots"),
    (r"Pingdom", "Pingdom", "bots"),
    (r"StatusCake", "StatusCake", "bots"),
    (r"Site24x7", "Site24x7", "bots"),
    (r"Better ?Uptime|BetterStack", "Better Stack", "bots"),
    (r"AhrefsBot|AhrefsSiteAudit", "AhrefsBot", "bots"),
    (r"SemrushBot|SiteAuditBot", "SemrushBot", "bots"),
    (r"MJ12bot", "Majestic MJ12bot", "bots"),
    (r"DotBot|rogerbot", "Moz", "bots"),
    (r"DataForSeoBot", "DataForSeoBot", "bots"),
    (r"BLEXBot", "BLEXBot", "bots"),
    (r"SeekportBot", "SeekportBot", "bots"),
    (r"serpstatbot", "serpstatbot", "bots"),
    (r"Barkrowler", "Barkrowler", "bots"),
    (r"Screaming Frog", "Screaming Frog", "bots"),
    (r"archive\.org_bot|ia_archiver", "Internet Archive", "bots"),
    # Internet-wide scanners and attack tools
    (r"CensysInspect", "Censys", "scans"),
    (r"Expanse", "Palo Alto Expanse", "scans"),
    (r"InternetMeasurement", "InternetMeasurement", "scans"),
    (r"zgrab|masscan|Nmap|Nuclei|sqlmap|Nikto|WPScan|Acunetix|Netsparker|dirbuster|gobuster|ffuf|feroxbuster|OpenVAS|Nessus",
     "Vulnerability scanner", "scans"),
]
KNOWN = [(re.compile(pattern, re.I), name, category) for pattern, name, category in _KNOWN]

_SCRIPTS = [
    (r"python-requests", "Python requests"),
    (r"python-urllib", "Python urllib"),
    (r"httpx", "Python httpx"),
    (r"aiohttp", "Python aiohttp"),
    (r"Scrapy", "Scrapy"),
    (r"(^|[\s(])curl/", "curl"),
    (r"Wget", "Wget"),
    (r"Go-http-client", "Go HTTP client"),
    (r"okhttp", "OkHttp"),
    (r"Apache-HttpClient", "Apache HttpClient"),
    (r"^Java/|Java-http-client", "Java HTTP client"),
    (r"node-fetch|axios|undici|^got |Node\.js", "Node.js HTTP client"),
    (r"libwww-perl|LWP::", "Perl LWP"),
    (r"PostmanRuntime", "Postman"),
    (r"insomnia", "Insomnia"),
    (r"HeadlessChrome|Headless", "Headless browser"),
    (r"PhantomJS", "PhantomJS"),
    (r"Puppeteer|Playwright|Selenium|webdriver", "Browser automation"),
    (r"GuzzleHttp|^PHP/|WordPress/", "PHP HTTP client"),
    (r"^Ruby|Faraday", "Ruby HTTP client"),
    (r"reqwest|hyper/", "Rust HTTP client"),
    (r"^Dart/", "Dart HTTP client"),
]
SCRIPTS = [(re.compile(pattern, re.I), name) for pattern, name in _SCRIPTS]
# "bot" is matched case-sensitively, so phone brands such as CUBOT in a browser user agent do not count.
BOT_WORDS = re.compile(r"(?:[a-z]bot|Bot)\b|(?i:crawl|spider|fetcher|scraper|archiver|preview|monitor|checker)")
BOT_TOKEN = re.compile(r"[A-Za-z][\w.-]*(?:bot|crawler|spider|Bot|Crawler|Spider)[\w.-]*")
BROWSER = re.compile(r"^Mozilla/5\.0 \(.+\).*(Chrome|Firefox|Safari|Edg|OPR|SamsungBrowser|Vivaldi)/", re.I)

# Files this site never had, asked for by attack tools. (/.well-known/ is a normal standard path.)
SCAN_PATH = re.compile(r"""(?ix)
    (^|/)\.(?!well-known(/|$))[^/]            # dot-files and folders: /.env, /.git/config, /.aws/credentials
  | \.(php\d?|phtml|asp|aspx|ashx|asmx|jsp|jspx|cgi|pl|cfm|do|action|env|ini|conf|cfg|bak|old|orig|backup|save|swp
       |sql|sqlite|db|mdb|log|tar|gz|tgz|zip|rar|7z|key|pem|p12|crt|yml|yaml|toml|properties|json\.bak)$
  | (^|/)(wp-[^/]*|wordpress|xmlrpc|phpmyadmin|pma|myadmin|mysql|adminer|cgi-bin|vendor|actuator|server-status
       |server-info|boaform|hnap1|owa|autodiscover|ecp|solr|console|manager|jenkins|druid|telescope|_ignition|debug
       |setup|install|shell|cmd|admin|administrator|login|signin|user|users|auth|api|graphql|remote|portal|webui
       |geoserver|cpanel|plesk|sftp-config|config|configuration|credentials|secrets?|backups?|database|dump|tmp
       |temp|uploads?|storage|containers|docker|kube|k8s|aws|s3cfg|cgi|scripts|bin|etc|var|proc|systembc|ajax
       |filemanager|elfinder|ckeditor|fckeditor|editor|jmx-console|invoker|struts|axis2|mgmt|hudson|nacos)(/|\.|$)
  | \.\./|%2e%2e|%252e|/etc/passwd|/proc/self|win\.ini|<script|%3cscript|union[\s+%20]+select|base64_decode|\$\{jndi
""")
NORMAL_METHODS = {"GET", "HEAD"}
ASSET = re.compile(r"^/(assets/|favicon\.ico$|apple-touch-icon[\w-]*\.png$)")


@dataclass(slots=True)
class Verdict:
    category: str
    name: str       # who, e.g. "Googlebot", "Python requests" or "" for people
    reason: str     # why, for scrapers and scans


def is_asset(path: str) -> bool:
    return bool(ASSET.match(path))


def is_page(request: Request) -> bool:
    """A page view: an HTML document delivered (200) or confirmed unchanged (304)."""
    return (request.status in (200, 304) and not is_asset(request.path)
            and ("text/html" in request.content_type or request.path.endswith((".html", "/"))))


def identify(request: Request) -> Verdict:
    """The source of one request, judged on its own."""
    agent = request.user_agent
    if request.method not in NORMAL_METHODS:
        return Verdict("scans", "Unusual method", f"{request.method} request (the site only answers GET and HEAD)")
    if SCAN_PATH.search(request.path):
        name = next((n for pattern, n, c in KNOWN if c == "scans" and pattern.search(agent)), "Probe")
        return Verdict("scans", name, "Asked for a file this site never had")
    for pattern, name, category in KNOWN:
        if pattern.search(agent):
            networks = VERIFIED_CRAWLERS.get(name)
            if networks and request.asn and request.asn not in networks:
                return Verdict("scrapers", f"Fake {name}", f"Claims to be {name} but comes from {network_name(request.asn)}")
            return Verdict(category, name, "Known scanning tool" if category == "scans" else "")
    if not agent:
        return Verdict("scrapers", "No user agent", "Sent no user agent")
    for pattern, name in SCRIPTS:
        if pattern.search(agent):
            return Verdict("scrapers", name, "Names itself as a program, not a browser")
    if BOT_WORDS.search(agent):
        token = BOT_TOKEN.search(agent)
        return Verdict("bots", token.group(0)[:40] if token else "Unnamed bot", "")
    if BROWSER.search(agent):
        return Verdict("people", "", "")
    return Verdict("scrapers", "Unrecognised client", "User agent of no known browser")


def classify(requests: list[Request]) -> list[Verdict]:
    """Verdicts for all requests, after the behaviour check of browser-like clients."""
    verdicts = [identify(r) for r in requests]
    clients: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, (request, verdict) in enumerate(zip(requests, verdicts)):
        if verdict.category == "people":
            clients[(request.ip, request.user_agent)].append(i)
    for indexes in clients.values():
        reason = suspicious(requests, indexes)
        if reason:
            for i in indexes:
                verdicts[i] = Verdict("scrapers", "Browser look-alike", reason)
    return verdicts


def suspicious(requests: list[Request], indexes: list[int]) -> str:
    """Why a browser-like client is probably a program, or "" if it behaves like a reader."""
    own = [requests[i] for i in indexes]
    pages = [r for r in own if not is_asset(r.path) and r.path not in ("/robots.txt", "/sitemap.xml")]
    assets = sum(1 for r in own if is_asset(r.path))
    per_minute = Counter(r.time.replace(second=0, microsecond=0) for r in pages)
    peak = max(per_minute.values(), default=0)
    if peak >= 20:
        return f"{peak} pages within one minute"
    if len(pages) >= 300:
        return f"{len(pages)} pages, far more than a reader opens"
    if any(r.path in ("/robots.txt", "/sitemap.xml") for r in own):
        return "Browser that reads robots.txt or the sitemap, as crawlers do"
    if pages and not assets:
        network = DATA_CENTRES.get(own[0].asn)
        if network:
            return f"Browser on a cloud network ({network}) that never loads the page design"
        # A returning reader may have the design cached, so only many such pages count.
        if len(pages) >= 8:
            return f"{len(pages)} pages without loading the page design"
    return ""
