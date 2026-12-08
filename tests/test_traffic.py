"""Tests of the traffic report: the log infrastructure, reading and sorting the logs, and the
HTML page, spreadsheet and PDF made from them (scripts/traffic_report.py, scripts/traffic/)."""

import base64
import gzip
import hashlib
import json
import os
import re
import subprocess
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest

from conftest import ROOT, STRINGS, TEMPLATE

import traffic_report  # scripts/ is on the import path (conftest.py)
from traffic.classify import CATEGORIES, classify, identify
from traffic.dashboard import nice_scale, render
from traffic.logs import Request, parse_record, read_logs
from traffic.pdf import PdfUnavailable, write_pdf
from traffic.report import build_report, shorten_ip
from traffic.sample import write_sample
from traffic.workbook import text as xml_text, write_workbook

LOGGING = ROOT / "infra" / "cloudfront-access-logs.yaml"
SITE = "https://chukwuebukaokafornta.com/"
END = date(2026, 12, 7)
NOON = datetime(2026, 12, 1, 11, 0, tzinfo=timezone.utc)
CHROME = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/131.0.0.0 Safari/537.36")
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
SHEETS = ["Summary", "Daily", "Pages", "Referrers", "Countries", "Technology", "Hours", "Crawlers", "Scrapers", "Probes",
          "Probe networks", "Missing pages"]
MAIN = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def block(text, name, indent=2):
    """The lines under `name:` at the given indentation of a CloudFormation template."""
    lines = text.splitlines()
    start = lines.index(" " * indent + name + ":")
    body = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(line)
    return "\n".join(body)


def request(path="/", agent=CHROME, ip="203.0.113.7", asn=3320, status=200, method="GET", when=NOON, referrer="",
            content_type="text/html"):
    return Request(time=when, ip=ip, country="DE", asn=asn, method=method, host="chukwuebukaokafornta.com", path=path,
                   status=status, content_type=content_type, size=2000, seconds=0.04, edge_result="Hit",
                   referrer=referrer, user_agent=agent)


def report_of(requests, **options):
    return build_report(requests, classify(requests), site=SITE, start=date(2026, 12, 1), end=date(2026, 12, 1),
                        generated=NOON, **options)


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    logs = tmp_path_factory.mktemp("logs")
    write_sample(logs, END, 30)
    requests, stats = read_logs(logs)
    report = build_report(requests, classify(requests), site=SITE, start=END - timedelta(days=29), end=END, stats=stats,
                          sample=True, generated=datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc))
    folder = tmp_path_factory.mktemp("report")
    html = render(report, {"xlsx": "report.xlsx", "pdf": "report.pdf"})
    (folder / "report.html").write_text(html, encoding="utf-8")
    write_workbook(report, folder / "report.xlsx")
    return SimpleNamespace(requests=requests, report=report, html=html, folder=folder)


def workbook_parts(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name).decode("utf-8") for name in archive.namelist()}


# ---------- Infrastructure ----------

def test_log_bucket_is_private_encrypted_and_deletes_logs_after_30_days():
    bucket = block(TEMPLATE.read_text(encoding="utf-8"), "LogBucket")
    for setting in ("BlockPublicAcls: true", "BlockPublicPolicy: true", "IgnorePublicAcls: true",
                    "RestrictPublicBuckets: true", "SSEAlgorithm: AES256", "ObjectOwnership: BucketOwnerEnforced",
                    "Status: Enabled", f"ExpirationInDays: {traffic_report.RETENTION_DAYS}", "DeletionPolicy: Retain"):
        assert setting in bucket, setting
    assert "VersioningConfiguration" not in bucket, "a deleted log must be gone, not kept as an old version"
    assert "!Ref LogBucket" in block(TEMPLATE.read_text(encoding="utf-8"), "LogBucketName"), "the script reads this output"


def test_only_this_accounts_cloudfront_log_delivery_may_write_logs():
    policy = block(TEMPLATE.read_text(encoding="utf-8"), "LogBucketPolicy")
    statements = {s.split("\n", 1)[0]: s for s in re.split(r"\n          - Sid: ", policy)[1:]}
    assert set(statements) == {"AWSLogDeliveryWrite", "AWSLogDeliveryAclCheck", "DenyInsecureTransport"}
    for sid in ("AWSLogDeliveryWrite", "AWSLogDeliveryAclCheck"):
        statement = statements[sid]
        assert "Effect: Allow" in statement and "Service: delivery.logs.amazonaws.com" in statement
        assert "aws:SourceAccount: !Ref AWS::AccountId" in statement
        assert ':logs:us-east-1:${AWS::AccountId}:delivery-source:*"' in statement
    write = statements["AWSLogDeliveryWrite"]
    assert "Action: s3:PutObject" in write and "s3:x-amz-acl: bucket-owner-full-control" in write
    assert '"${LogBucket.Arn}/AWSLogs/${AWS::AccountId}/*"' in write, "writes only below the account's log folder"
    deny = statements["DenyInsecureTransport"]
    assert "Effect: Deny" in deny and 'aws:SecureTransport: "false"' in deny
    assert not re.search(r"Effect: Allow\n\s+Principal: \"?\*", policy), "nobody else may read or write"


def test_log_delivery_is_created_in_us_east_1_and_logs_only_what_the_report_reads():
    text = LOGGING.read_text(encoding="utf-8")
    assert 'Assert: !Equals [!Ref "AWS::Region", us-east-1]' in text
    assert "LogType: ACCESS_LOGS" in text and "OutputFormat: json" in text
    fields = re.findall(r"^        - (\S+)$", block(text, "Delivery"), re.M)
    assert fields == ["date", "time", "c-ip", "c-country", "asn", "cs-method", "x-host-header", "cs-uri-stem", "sc-status",
                      "sc-content-type", "sc-bytes", "time-taken", "x-edge-result-type", "cs(Referer)", "cs(User-Agent)"]
    for private in ("cs-uri-query", "cs(Cookie)", "x-forwarded-for", "c-port"):
        assert private not in text, f"{private} must not be logged"
    reader = (ROOT / "scripts/traffic/logs.py").read_text(encoding="utf-8")
    assert set(re.findall(r"record\.get\(['\"]([^'\"]+)['\"]", reader)) == set(fields), "every logged field is used"


def test_retention_is_the_same_in_the_bucket_the_script_and_the_privacy_notice():
    days = traffic_report.RETENTION_DAYS
    assert days == 30
    assert f"ExpirationInDays: {days}\n" in TEMPLATE.read_text(encoding="utf-8")
    assert f"after {days} days" in STRINGS["en"]["footer_privacy"]
    assert f"nach {days} Tagen" in STRINGS["de"]["footer_privacy"]
    assert f"after {days} days" in (ROOT / "src/en/privacy.html").read_text(encoding="utf-8")
    assert f"nach {days} Tagen" in (ROOT / "src/de/privacy.html").read_text(encoding="utf-8")


# ---------- Reading and sorting the logs ----------

def test_addresses_are_shortened_to_their_network():
    assert shorten_ip("203.0.113.77") == "203.0.113.x"
    assert shorten_ip("2001:db8:4fa2:7:1:2:3:4") == "2001:db8:4fa2::/48"
    assert shorten_ip("<script>") == "unknown"


def test_log_values_are_cleaned_and_bounded():
    record = {"date": "2026-12-01", "time": "10:00:00", "c-ip": "203.0.113.7", "cs-uri-stem": "/cv.html?token=secret",
              "cs(User-Agent)": "Mozilla/5.0%20%E2%80%AEevil\x07" + "A" * 1000, "cs(Referer)": "-",
              "sc-status": "200", "time-taken": "nan", "sc-bytes": "-5"}
    parsed = parse_record(record)
    assert parsed.path == "/cv.html", "query strings are dropped"
    assert parsed.user_agent.startswith("Mozilla/5.0 evil") and len(parsed.user_agent) <= 400
    assert "‮" not in parsed.user_agent and "\x07" not in parsed.user_agent, "control and bidi characters go"
    assert parsed.referrer == "" and parsed.seconds == 0.0 and parsed.size == 0
    assert parse_record({"date": "yesterday", "time": "noon"}) is None


def test_reader_takes_gzip_and_plain_files_and_skips_broken_lines_hidden_files_and_links(tmp_path):
    line = json.dumps({"date": "2026-12-01", "time": "10:00:00", "c-ip": "203.0.113.7", "cs-uri-stem": "/"})
    logs, elsewhere = tmp_path / "logs", tmp_path / "elsewhere"
    logs.mkdir()
    elsewhere.mkdir()
    (logs / "a.gz").write_bytes(gzip.compress((line + "\n").encode()))
    (logs / "b.json").write_text(f"{line}\nnot json\n# comment\n[1, 2]\n", encoding="utf-8")
    (logs / ".hidden").write_text(line + "\n", encoding="utf-8")
    (elsewhere / "c.json").write_text(line + "\n", encoding="utf-8")
    (logs / "link.json").symlink_to(elsewhere / "c.json")
    (logs / "folder-link").symlink_to(elsewhere, target_is_directory=True)
    requests, stats = read_logs(logs)
    assert len(requests) == 2 and stats.files == 2 and stats.skipped == 2


@pytest.mark.parametrize("overrides, category, name", [
    ({}, "people", ""),
    ({"agent": "Mozilla/5.0 (Linux; Android 13; CUBOT P80) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 "
               "Mobile Safari/537.36"}, "people", ""),
    ({"path": "/.well-known/security.txt"}, "people", ""),
    ({"agent": GOOGLEBOT, "asn": 15169}, "search", "Googlebot"),
    ({"agent": GOOGLEBOT, "asn": 14061}, "scrapers", "Fake Googlebot"),
    ({"agent": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2)"}, "ai", "OpenAI GPTBot"),
    ({"agent": "LinkedInBot/1.0 (compatible; Mozilla/5.0; Apache-HttpClient +http://www.linkedin.com)"}, "bots",
     "LinkedIn link preview"),
    ({"agent": "cv-site-check"}, "bots", "Live check (GitHub Actions)"),
    ({"agent": "python-requests/2.32.3"}, "scrapers", "Python requests"),
    ({"agent": ""}, "scrapers", "No user agent"),
    ({"path": "/.env"}, "scans", "Probe"),
    ({"path": "/wp-login.php"}, "scans", "Probe"),
    ({"method": "POST"}, "scans", "Unusual method"),
], ids=["browser", "phone-named-cubot", "security-txt", "googlebot", "fake-googlebot", "ai-crawler", "link-preview",
        "live-check", "http-library", "no-agent", "dotfile", "wordpress", "post"])
def test_each_request_gets_its_source(overrides, category, name):
    verdict = identify(request(**overrides))
    assert (verdict.category, verdict.name) == (category, name)


def test_browsers_that_behave_like_programs_count_as_scrapers():
    burst = [request(path=f"/p{i}.html", ip="198.51.100.9", when=NOON + timedelta(seconds=2 * i)) for i in range(25)]
    cloud = [request(path=path, ip="192.0.2.4", asn=14061, when=NOON + timedelta(minutes=i))
             for i, path in enumerate(("/", "/cv.html"))]
    reader = [request(path=path, ip="203.0.113.5", when=NOON + timedelta(seconds=30 * i))
              for i, path in enumerate(("/", "/assets/css/site.css", "/cv.html", "/assets/js/site.js"))]
    verdicts = classify(burst + cloud + reader)
    assert {(v.category, v.name) for v in verdicts[:27]} == {("scrapers", "Browser look-alike")}
    assert "25 pages within one minute" in verdicts[0].reason and "cloud network" in verdicts[25].reason
    assert {v.category for v in verdicts[27:]} == {"people"}


def test_report_figures_add_up(sample):
    report = sample.report
    assert len(report.days) == 30 and 0.9 * len(sample.requests) < report.requests <= len(sample.requests)
    assert report.page_requests + report.asset_requests == report.requests
    assert sum(report.totals.values()) == report.page_requests
    assert all(sum(report.daily[key]) == report.totals[key] > 0 for key, _ in CATEGORIES), "every source appears"
    assert sum(report.daily_views) == sum(map(sum, report.heatmap)) == report.page_views <= report.totals["people"]
    assert 0 < report.visitors < report.page_views
    assert report.scan_refused == report.scan_requests > 0
    assert any(client.client == "Fake Googlebot" for client in report.clients)
    assert all(re.fullmatch(r"[\d.]+\.x|[0-9a-f:]+/48|unknown", client.source) for client in report.clients)


# ---------- The HTML page ----------

def test_report_page_runs_no_code_and_allows_only_its_own_stylesheet(sample):
    html = sample.html
    csp = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html).group(1)
    styles = re.findall(r"<style>(.*?)</style>", html, re.S)
    assert len(styles) == 1
    digest = base64.b64encode(hashlib.sha256(styles[0].encode("utf-8")).digest()).decode()
    assert csp.startswith("default-src 'none';") and f"style-src 'sha256-{digest}'" in csp and "script" not in csp
    assert "<script" not in html.lower() and not re.search(r"\son[a-z]+=", html) and " style=" not in html
    assert not re.search(r'(?:src|href)="(?:https?:)?//', html), "nothing is loaded from the network"
    assert 'href="report.pdf" download' in html and 'href="report.xlsx" download' in html
    assert "Sample data." in html


def test_hostile_log_values_are_escaped_in_the_page_and_stay_text_in_the_spreadsheet(tmp_path):
    script, attribute = "<script>alert(1)</script>", '"><svg onload=alert(2)>'
    formula = '=HYPERLINK("https://evil.test","open")'
    requests = [
        request(path=f"/{script}.php", agent="curl/8.5"),
        request(path=f"/gone{attribute}", status=404, ip="203.0.113.8"),
        request(path="/", referrer=f"https://a{attribute}.test/", ip="203.0.113.9"),
        request(agent=formula + attribute, ip="198.51.100.2"),
    ]
    report = report_of(requests)
    html = render(report, {"xlsx": f"x{attribute}.xlsx"})
    for raw in (script, attribute, "<svg onload", "<script"):
        assert raw not in html
    assert "&lt;script&gt;" in html and "&quot;&gt;&lt;svg onload=alert(2)&gt;" in html
    parts = workbook_parts(write_workbook(report, tmp_path / "x.xlsx"))
    for name, xml in parts.items():
        ElementTree.fromstring(xml)  # well-formed
        assert "<f>" not in xml and "<f " not in xml, f"{name} has a formula"
    scrapers = parts["xl/worksheets/sheet9.xml"]
    assert re.search(r't="inlineStr"[^>]*><is><t xml:space="preserve">=HYPERLINK\(', scrapers), "kept as text"


def test_the_page_survives_an_empty_period():
    html = render(report_of([]))
    assert "No page views yet." in html and "No probes in this period." in html


@pytest.mark.parametrize("peak", [0, 1, 3, 7, 49, 210, 1000, 12345])
def test_chart_axes_use_round_whole_numbers(peak):
    top, step = nice_scale(peak)
    assert isinstance(step, int) and step >= 1 and top >= peak and top % step == 0 and top // step <= 5
    assert re.fullmatch(r"(1|2|25|5)0*", str(step)), step


def test_reports_never_hold_a_full_ip_address(sample):
    addresses = {r.ip for r in sample.requests}
    texts = [sample.html, *workbook_parts(sample.folder / "report.xlsx").values()]
    for text in texts:
        leaked = [address for address in addresses if address in text]
        assert not leaked, leaked[:3]


def test_report_page_loads_cleanly_from_disk_in_light_and_dark_mode(browser, sample):
    page_uri = (sample.folder / "report.html").as_uri()
    for scheme, card in (("light", "rgb(255, 255, 255)"), ("dark", "rgb(36, 45, 49)")):
        for width in (1280, 390):
            context = browser.new_context(viewport={"width": width, "height": 900}, color_scheme=scheme)
            page = context.new_page()
            errors, urls = [], []
            page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: urls.append(r.url))
            page.add_init_script("window.__csp = []; document.addEventListener('securitypolicyviolation',"
                                 " e => window.__csp.push(e.violatedDirective));")
            page.goto(page_uri, wait_until="load")
            assert errors == [] and urls == [page_uri] and page.evaluate("window.__csp") == []
            assert page.evaluate("document.fonts.check('16px \"Public Sans\"')"), "the embedded font is used"
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), f"overflow at {width}px"
            assert page.evaluate("getComputedStyle(document.querySelector('.card')).backgroundColor") == card
            assert page.locator(".plot .col").count() == 30 and page.locator(".cells rect").count() == 7 * 24
            context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_report_page_passes_an_accessibility_audit(browser, sample, scheme):
    axe = pytest.importorskip("axe_playwright_python.sync_playwright")
    context = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme, bypass_csp=True)
    page = context.new_page()
    page.goto((sample.folder / "report.html").as_uri())
    violations = axe.Axe().run(page).response["violations"]
    context.close()
    assert [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in violations] == []


# ---------- Spreadsheet and PDF ----------

def test_spreadsheet_has_a_filterable_sheet_per_list_and_real_numbers_and_dates(sample):
    parts = workbook_parts(sample.folder / "report.xlsx")
    book = ElementTree.fromstring(parts["xl/workbook.xml"])
    assert [s.get("name") for s in book.find("m:sheets", MAIN)] == SHEETS
    filters = [d.get("localSheetId") for d in book.find("m:definedNames", MAIN)]
    assert filters == [str(i) for i in range(1, len(SHEETS))], "every list but the summary can be filtered"
    daily = ElementTree.fromstring(parts["xl/worksheets/sheet2.xml"])
    assert daily.find("m:sheetViews/m:sheetView/m:pane", MAIN).get("state") == "frozen"
    rows = daily.find("m:sheetData", MAIN)
    assert len(rows) == 31
    first = {c.get("r"): c for c in rows[1]}
    assert first["A2"].get("t") is None and 46000 < float(first["A2"].find("m:v", MAIN).text) < 47000, "a real date"
    assert first["C2"].get("t") is None and int(first["C2"].find("m:v", MAIN).text) >= 0, "a real number"
    summary = parts["xl/worksheets/sheet1.xml"]
    assert f"<v>{sample.report.page_views}</v>" in summary and "Sample data" in summary


def test_spreadsheet_opens_in_openpyxl(sample):
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.load_workbook(sample.folder / "report.xlsx")
    assert book.sheetnames == SHEETS
    daily = book["Daily"]
    assert isinstance(daily["A2"].value, datetime) and daily.freeze_panes == "A2" and daily.auto_filter.ref == "A1:K31"


def test_spreadsheet_drops_characters_xml_cannot_hold():
    assert xml_text("a\x01b\x0bc￾d\ud800") == "abcd"


def test_pdf_is_printed_on_a4_without_network_access(browser, sample, tmp_path):
    pdf = write_pdf(sample.folder / "report.html", tmp_path / "report.pdf", "Traffic report", browser=browser)
    data = pdf.read_bytes()
    assert data.startswith(b"%PDF-") and len(data) > 50_000
    sizes = re.findall(rb"/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)\s*\]", data)
    assert sizes and all(abs(float(w) - 595) < 2 and abs(float(h) - 842) < 2 for w, h in sizes), "A4 portrait"


def test_pdf_without_a_browser_explains_the_alternatives(sample, tmp_path, monkeypatch):
    import traffic.pdf as pdf
    monkeypatch.setattr(pdf, "with_playwright", lambda *args: False)
    monkeypatch.setattr(pdf.shutil, "which", lambda name: None)
    with pytest.raises(PdfUnavailable, match="print it to PDF"):
        write_pdf(sample.folder / "report.html", tmp_path / "report.pdf")
    assert not (tmp_path / "report.pdf").exists()


# ---------- The command ----------

def test_demo_writes_the_page_and_the_spreadsheet(tmp_path, capsys):
    assert traffic_report.main(["--demo", "--no-pdf", "--days", "7", "--out", str(tmp_path)]) == 0
    html, xlsx = sorted(tmp_path.iterdir())
    assert html.name.startswith("traffic-report-sample-") and html.suffix == ".html" and xlsx.suffix == ".xlsx"
    page = html.read_text(encoding="utf-8")
    assert f'href="{xlsx.name}" download' in page and ".pdf" not in page, "links only to files that exist"
    assert "page views by people" in capsys.readouterr().out


@pytest.mark.parametrize("days", ["0", "31"])
def test_days_are_limited_to_the_retention(tmp_path, capsys, days):
    assert traffic_report.main(["--demo", "--days", days, "--out", str(tmp_path)]) == 1
    assert "between 1 and 30" in capsys.readouterr().err


def test_log_folder_must_be_new_or_made_by_the_script(tmp_path):
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "notes.txt").write_text("mine", encoding="utf-8")
    for folder in (busy, ROOT, ROOT.parent):
        with pytest.raises(SystemExit):
            traffic_report.prepare_log_folder(folder)
    fresh = traffic_report.prepare_log_folder(tmp_path / "fresh")
    assert (fresh / ".traffic-logs").is_file() and traffic_report.prepare_log_folder(fresh) == fresh


def test_only_old_downloaded_logs_are_deleted(tmp_path):
    month_ago = time.time() - 31 * 86400
    logs = traffic_report.prepare_log_folder(tmp_path / "logs")
    folder = logs / "AWSLogs" / "000000000000" / "CloudFront"
    folder.mkdir(parents=True)
    old, new, outside = folder / "old.gz", folder / "new.gz", tmp_path / "keep.gz"
    for path in (old, new, outside):
        path.write_text("x", encoding="utf-8")
    for path in (old, outside):
        os.utime(path, (month_ago, month_ago))
    (folder / "link.gz").symlink_to(outside)
    (logs / "AWSLogs" / "folder-link").symlink_to(tmp_path, target_is_directory=True)
    assert traffic_report.prune(logs) == 1
    assert not old.exists() and new.exists() and outside.exists()
    unmarked = tmp_path / "unmarked"
    (unmarked / "AWSLogs").mkdir(parents=True)
    stale = unmarked / "AWSLogs" / "a.gz"
    stale.write_text("x", encoding="utf-8")
    os.utime(stale, (month_ago, month_ago))
    assert traffic_report.prune(unmarked) == 0 and stale.exists(), "a folder the script did not make is left alone"


def _fake_aws(outputs, calls):
    def run(command, **kwargs):
        calls.append(command)
        if command[:3] == ["aws", "cloudformation", "describe-stacks"]:
            return subprocess.CompletedProcess(command, 0, json.dumps(outputs), "")
        if command[:3] == ["aws", "s3", "sync"]:
            folder = Path(command[4]) / "000000000000" / "CloudFront"
            folder.mkdir(parents=True, exist_ok=True)
            now = datetime.now(timezone.utc)
            record = {"date": f"{now:%Y-%m-%d}", "time": f"{now:%H:%M:%S}", "c-ip": "203.0.113.7", "asn": "3320",
                      "cs-method": "GET", "cs-uri-stem": "/", "sc-status": "200", "sc-content-type": "text/html",
                      "cs(User-Agent)": CHROME.replace(" ", "%20")}
            (folder / "E1.today.gz").write_bytes(gzip.compress((json.dumps(record) + "\n").encode()))
            return subprocess.CompletedProcess(command, 0)
        raise AssertionError(f"unexpected command {command}")
    return run


def test_download_mirrors_only_the_log_folder_of_the_stacks_bucket(tmp_path, monkeypatch, capsys):
    calls = []
    outputs = [{"OutputKey": "LogBucketName", "OutputValue": "cv-site-logbucket-abc123"},
               {"OutputKey": "SiteUrl", "OutputValue": SITE}]
    monkeypatch.setattr(traffic_report.subprocess, "run", _fake_aws(outputs, calls))
    monkeypatch.setattr(traffic_report.shutil, "which", lambda name: "/usr/bin/aws")
    monkeypatch.setenv("STACK_NAME", "cv-site")
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    logs, out = tmp_path / "logs", tmp_path / "out"
    assert traffic_report.main(["--logs", str(logs), "--out", str(out), "--no-pdf"]) == 0
    describe, sync = calls
    assert describe[describe.index("--stack-name") + 1] == "cv-site"
    assert sync[:5] == ["aws", "s3", "sync", "s3://cv-site-logbucket-abc123/AWSLogs/", str(logs.resolve() / "AWSLogs")]
    assert "--delete" in sync and sync[sync.index("--region") + 1] == "eu-central-1"
    assert "1 page view by people, 1 visitor," in capsys.readouterr().out
    assert (logs / ".traffic-logs").is_file() and len(list(out.glob("traffic-report-*.html"))) == 1


def test_download_only_fetches_the_logs_and_makes_no_report(tmp_path, monkeypatch, capsys):
    calls = []
    outputs = [{"OutputKey": "LogBucketName", "OutputValue": "cv-site-logbucket-abc123"}]
    monkeypatch.setattr(traffic_report.subprocess, "run", _fake_aws(outputs, calls))
    monkeypatch.setattr(traffic_report.shutil, "which", lambda name: "/usr/bin/aws")
    logs, out = tmp_path / "logs", tmp_path / "out"
    assert traffic_report.main(["--download-only", "--logs", str(logs), "--out", str(out)]) == 0
    assert [call[:3] for call in calls] == [["aws", "cloudformation", "describe-stacks"], ["aws", "s3", "sync"]]
    assert list(logs.rglob("*.gz")) and not out.exists(), "logs downloaded, no report written"
    assert "--no-download" in capsys.readouterr().out
    for clash in ("--no-download", "--demo"):
        with pytest.raises(SystemExit):
            traffic_report.main(["--download-only", clash])


def test_a_stack_without_the_log_bucket_says_what_to_do(tmp_path, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(traffic_report.subprocess, "run", _fake_aws([{"OutputKey": "SiteUrl", "OutputValue": SITE}], calls))
    monkeypatch.setattr(traffic_report.shutil, "which", lambda name: "/usr/bin/aws")
    assert traffic_report.main(["--logs", str(tmp_path / "logs"), "--out", str(tmp_path / "out")]) == 1
    assert "LogBucketName" in capsys.readouterr().err and len(calls) == 1, "nothing is downloaded"
