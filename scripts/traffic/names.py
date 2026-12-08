"""Readable names for country codes, networks (ASNs) and referring sites."""

from __future__ import annotations

_COUNTRIES = """
AD Andorra|AE United Arab Emirates|AF Afghanistan|AG Antigua and Barbuda|AL Albania|AM Armenia|AO Angola|AR Argentina|AT Austria|AU Australia|AZ Azerbaijan
BA Bosnia and Herzegovina|BB Barbados|BD Bangladesh|BE Belgium|BF Burkina Faso|BG Bulgaria|BH Bahrain|BI Burundi|BJ Benin|BN Brunei|BO Bolivia|BR Brazil|BS Bahamas|BT Bhutan|BW Botswana|BY Belarus|BZ Belize
CA Canada|CD DR Congo|CF Central African Republic|CG Congo|CH Switzerland|CI Côte d’Ivoire|CL Chile|CM Cameroon|CN China|CO Colombia|CR Costa Rica|CU Cuba|CV Cabo Verde|CY Cyprus|CZ Czechia
DE Germany|DJ Djibouti|DK Denmark|DM Dominica|DO Dominican Republic|DZ Algeria|EC Ecuador|EE Estonia|EG Egypt|ER Eritrea|ES Spain|ET Ethiopia
FI Finland|FJ Fiji|FR France|GA Gabon|GB United Kingdom|GD Grenada|GE Georgia|GH Ghana|GM Gambia|GN Guinea|GQ Equatorial Guinea|GR Greece|GT Guatemala|GW Guinea-Bissau|GY Guyana
HK Hong Kong|HN Honduras|HR Croatia|HT Haiti|HU Hungary|ID Indonesia|IE Ireland|IL Israel|IN India|IQ Iraq|IR Iran|IS Iceland|IT Italy
JM Jamaica|JO Jordan|JP Japan|KE Kenya|KG Kyrgyzstan|KH Cambodia|KM Comoros|KR South Korea|KW Kuwait|KZ Kazakhstan
LA Laos|LB Lebanon|LI Liechtenstein|LK Sri Lanka|LR Liberia|LS Lesotho|LT Lithuania|LU Luxembourg|LV Latvia|LY Libya
MA Morocco|MC Monaco|MD Moldova|ME Montenegro|MG Madagascar|MK North Macedonia|ML Mali|MM Myanmar|MN Mongolia|MO Macao|MR Mauritania|MT Malta|MU Mauritius|MV Maldives|MW Malawi|MX Mexico|MY Malaysia|MZ Mozambique
NA Namibia|NE Niger|NG Nigeria|NI Nicaragua|NL Netherlands|NO Norway|NP Nepal|NZ New Zealand|OM Oman
PA Panama|PE Peru|PG Papua New Guinea|PH Philippines|PK Pakistan|PL Poland|PR Puerto Rico|PS Palestine|PT Portugal|PY Paraguay|QA Qatar
RO Romania|RS Serbia|RU Russia|RW Rwanda|SA Saudi Arabia|SC Seychelles|SD Sudan|SE Sweden|SG Singapore|SI Slovenia|SK Slovakia|SL Sierra Leone|SN Senegal|SO Somalia|SS South Sudan|SV El Salvador|SY Syria|SZ Eswatini
TD Chad|TG Togo|TH Thailand|TJ Tajikistan|TN Tunisia|TR Türkiye|TT Trinidad and Tobago|TW Taiwan|TZ Tanzania
UA Ukraine|UG Uganda|US United States|UY Uruguay|UZ Uzbekistan|VE Venezuela|VN Vietnam|YE Yemen|ZA South Africa|ZM Zambia|ZW Zimbabwe
"""
COUNTRIES = dict(item.split(" ", 1) for line in _COUNTRIES.strip().splitlines() for item in line.split("|"))

# Cloud and hosting networks: a browser-like client from one of these is often automated.
DATA_CENTRES = {
    16509: "Amazon AWS", 14618: "Amazon AWS", 396982: "Google Cloud", 14061: "DigitalOcean",
    24940: "Hetzner", 213230: "Hetzner Cloud", 16276: "OVHcloud", 63949: "Akamai Linode",
    20473: "Vultr", 51167: "Contabo", 40021: "Contabo", 45102: "Alibaba Cloud", 37963: "Alibaba Cloud",
    132203: "Tencent Cloud", 45090: "Tencent Cloud", 31898: "Oracle Cloud", 12876: "Scaleway",
    60781: "Leaseweb", 28753: "Leaseweb", 36352: "ColoCrossing", 53667: "FranTech", 197540: "netcup",
    8100: "QuadraNet", 46606: "Unified Layer", 135377: "UCloud", 55990: "Huawei Cloud", 136907: "Huawei Cloud",
}
NETWORKS = {
    **DATA_CENTRES,
    15169: "Google", 8075: "Microsoft", 714: "Apple", 32934: "Meta", 13238: "Yandex", 55967: "Baidu",
    13335: "Cloudflare", 3320: "Deutsche Telekom", 3209: "Vodafone Germany", 6805: "Telefónica Germany",
    8881: "1&1 Versatel", 6830: "Liberty Global", 31334: "Vodafone Kabel Deutschland", 680: "DFN (German research network)",
    2200: "RENATER", 786: "Jisc", 1103: "SURF", 3303: "Swisscom", 8447: "A1 Telekom Austria",
    5089: "Virgin Media", 2856: "BT", 7922: "Comcast", 7018: "AT&T", 701: "Verizon", 20115: "Charter",
    29465: "MTN Nigeria", 36873: "Airtel Nigeria", 37148: "Globacom", 37282: "MainOne", 328309: "Spectranet",
    9009: "M247", 212238: "Datacamp", 60068: "Datacamp", 174: "Cogent",
    4134: "China Telecom", 4837: "China Unicom", 9808: "China Mobile", 4766: "Korea Telecom", 49505: "Selectel",
    6939: "Hurricane Electric", 398324: "Censys", 211298: "Driftnet", 202425: "IP Volume", 204428: "SS-Net",
}
VERIFIED_CRAWLERS = {"Googlebot": {15169}, "Bingbot": {8075}, "Applebot": {714}}

REFERRER_NAMES = (
    (("linkedin.com", "lnkd.in", "com.linkedin.android"), "LinkedIn"),
    (("scholar.google.",), "Google Scholar"),
    (("mail.google.com",), "Gmail"),
    (("google.", "com.google.android.googlequicksearchbox", "com.google.android.gm"), "Google"),
    (("bing.com",), "Bing"),
    (("duckduckgo.com",), "DuckDuckGo"),
    (("ecosia.org",), "Ecosia"),
    (("yahoo.",), "Yahoo"),
    (("yandex.",), "Yandex"),
    (("github.com", "github.io"), "GitHub"),
    (("orcid.org",), "ORCID"),
    (("researchgate.net",), "ResearchGate"),
    (("xing.com",), "XING"),
    (("chatgpt.com", "chat.openai.com"), "ChatGPT"),
    (("perplexity.ai",), "Perplexity"),
    (("claude.ai",), "Claude"),
    (("gemini.google.com",), "Gemini"),
    (("copilot.microsoft.com",), "Microsoft Copilot"),
    (("teams.microsoft.com", "teams.live.com"), "Microsoft Teams"),
    (("outlook.", "office.com", "office365.com"), "Outlook"),
    (("t.co", "x.com", "twitter.com"), "X (Twitter)"),
    (("facebook.com", "fb.com"), "Facebook"),
    (("instagram.com",), "Instagram"),
    (("reddit.com",), "Reddit"),
    (("stepstone.", "indeed.", "glassdoor.", "monster.", "arbeitsagentur.de", "academicpositions.", "euraxess."), "Job portal"),
)


def country_name(code: str) -> str:
    return COUNTRIES.get(code, code or "Unknown")


def network_name(asn: int) -> str:
    if not asn:
        return "Unknown network"
    name = NETWORKS.get(asn)
    return f"AS{asn} {name}" if name else f"AS{asn}"


def referrer_name(host: str) -> str:
    """A friendly name for a referring host (already lower-case, without "www.")."""
    for needles, name in REFERRER_NAMES:
        for needle in needles:
            if needle.endswith(".") and (host.startswith(needle) or f".{needle}" in host):
                return name
            if host == needle or host.endswith("." + needle):
                return name
    return host
