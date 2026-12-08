"""The traffic report as an Excel workbook (.xlsx), written with the standard library only.

Every list of the report is a sheet with a frozen, filterable header row. Text is stored as
inline strings, never as formulas, so a log value such as "=HYPERLINK(...)" stays plain text;
characters XML cannot hold are removed. Times are real date values in Berlin time.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from .classify import CATEGORIES, CATEGORY_HELP, CATEGORY_NAMES
from .dashboard import day_text
from .report import LOCAL, WEEKDAYS, Report

# Characters XML 1.0 does not allow (control characters except tab and line breaks, lone surrogates, U+FFFE/F).
NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")
SHEET_NAME = re.compile(r"[\[\]:*?/\\]")
EPOCH = datetime(1899, 12, 30)
FIXED_TIME = (2026, 1, 1, 0, 0, 0)  # zip entry dates, so the same report gives the same file

# Cell styles, in the order of cellXfs in STYLES below.
STYLE = {"text": 0, "head": 1, "int": 2, "pct": 3, "datetime": 4, "date": 5, "title": 6, "note": 7, "dec": 8,
         "wrap": 9, "label": 10}

STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="4"><numFmt numFmtId="164" formatCode="0.0%"/><numFmt numFmtId="165" formatCode="d mmm yyyy hh:mm"/><numFmt numFmtId="166" formatCode="ddd d mmm yyyy"/><numFmt numFmtId="167" formatCode="#,##0.0"/></numFmts>
<fonts count="5"><font><sz val="11"/><color rgb="FF2F3B40"/><name val="Calibri"/><family val="2"/></font><font><b/><sz val="11"/><color rgb="FF2E5C51"/><name val="Calibri"/><family val="2"/></font><font><b/><sz val="15"/><color rgb="FF2F3B40"/><name val="Calibri"/><family val="2"/></font><font><i/><sz val="10"/><color rgb="FF5D6C71"/><name val="Calibri"/><family val="2"/></font><font><b/><sz val="11"/><color rgb="FF2F3B40"/><name val="Calibri"/><family val="2"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE4F1EC"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left/><right/><top/><bottom style="thin"><color rgb="FF9FBDB3"/></bottom><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="11">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="left"/></xf>
<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="left"/></xf>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="167" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>
"""


@dataclass
class Sheet:
    name: str
    head: list[tuple[str, str]]                 # column title and kind: text, int, pct, dec, date, datetime, wrap
    rows: list[list] = field(default_factory=list)
    table: bool = True                          # frozen header row and filter buttons
    widths: list[float] | None = None
    preface: list[list] = field(default_factory=list)  # free rows above the table: [(value, kind), ...]


def text(value) -> str:
    return NOT_XML.sub("", str(value))


def column_letter(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def serial(moment: date | datetime) -> float:
    """Excel's date number; times are shown in Berlin time."""
    if isinstance(moment, datetime):
        if moment.tzinfo:
            moment = moment.astimezone(LOCAL).replace(tzinfo=None)
        moment = moment.replace(microsecond=0)
        return (moment - EPOCH).total_seconds() / 86400
    return float((moment - EPOCH.date()).days)


def cell(ref: str, value, kind: str) -> str:
    style = STYLE.get(kind, 0)
    if value is None or value == "":
        return f'<c r="{ref}" s="{style}"/>' if kind == "head" else ""  # keeps the header band unbroken
    if kind in ("date", "datetime") and isinstance(value, (date, datetime)):
        return f'<c r="{ref}" s="{style}"><v>{serial(value):.10f}</v></c>'
    if isinstance(value, (int, float)) and not isinstance(value, bool) and kind in ("int", "pct", "dec", "text"):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{escape(text(value))}</t></is></c>'


def sheet_xml(sheet: Sheet, selected: bool) -> tuple[str, str | None]:
    """The worksheet XML and the range of its filter (or None)."""
    rows_xml, number = [], 0
    width = max([len(sheet.head)] + [len(line) for line in sheet.preface])
    lengths = [len(title) + 4 for title, _ in sheet.head] + [8] * (width - len(sheet.head))
    for line in sheet.preface:
        number += 1
        cells = "".join(cell(f"{column_letter(i)}{number}", value, kind) for i, (value, kind) in enumerate(line))
        rows_xml.append(f'<row r="{number}">{cells}</row>')
    header_row = number + 1 if sheet.head else number
    if sheet.head:
        number += 1
        cells = "".join(cell(f"{column_letter(i)}{number}", title, "head") for i, (title, _) in enumerate(sheet.head))
        rows_xml.append(f'<row r="{number}">{cells}</row>')
    for values in sheet.rows:
        number += 1
        cells = []
        for i, value in enumerate(values[:width]):
            kind = sheet.head[i][1]
            cells.append(cell(f"{column_letter(i)}{number}", value, kind))
            shown = 18 if kind in ("date", "datetime") else len(text(value)) + 2
            lengths[i] = max(lengths[i], min(shown, 70))
        rows_xml.append(f'<row r="{number}">{"".join(cells)}</row>')
    widths = sheet.widths or [max(8.0, float(n)) for n in lengths]
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w:.1f}" customWidth="1"/>' for i, w in enumerate(widths))
    last = f"{column_letter(max(width, 1) - 1)}{max(number, 1)}"
    filter_range = f"A{header_row}:{last}" if sheet.table and sheet.head else None
    pane = (f'<pane ySplit="{header_row}" topLeftCell="A{header_row + 1}" activePane="bottomLeft" state="frozen"/>'
            f'<selection pane="bottomLeft" activeCell="A{header_row + 1}" sqref="A{header_row + 1}"/>'
            if filter_range else "")
    selected_attr = ' tabSelected="1"' if selected else ""
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
           f'<dimension ref="A1:{last}"/>'
           f'<sheetViews><sheetView workbookViewId="0"{selected_attr} showGridLines="{"1" if sheet.table else "0"}">'
           f'{pane}</sheetView></sheetViews>'
           '<sheetFormatPr defaultRowHeight="15"/>'
           f'<cols>{cols}</cols><sheetData>{"".join(rows_xml)}</sheetData>'
           + (f'<autoFilter ref="{filter_range}"/>' if filter_range else "")
           + '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
           '<pageSetup paperSize="9" orientation="landscape"/></worksheet>')
    return xml, filter_range


def sheets(report: Report) -> list[Sheet]:
    """The sheets of the workbook, first the summary."""
    people = report.totals.get("people", 0)
    automated = report.page_requests - people

    def ratio(part, whole):
        return round(part / whole, 4) if whole else 0

    generated = report.generated.astimezone(LOCAL)
    summary = Sheet("Summary", [], table=False, widths=[34, 16, 12, 100])  # free-form: rows carry their own formats
    summary.preface = [
        [(f"Traffic report: {report.site}", "title")],
        [(f"{day_text(report.start)} to {day_text(report.end)}, {len(report.days)} days; times in {report.timezone}.", "note")],
        [(f"Generated {day_text(generated)}, {generated:%H:%M}, from the CloudFront access logs.", "note")],
    ]
    if report.sample:
        summary.preface.append([("Sample data: made from generated logs to show the layout; none of it is real traffic.", "note")])
    summary.preface.append([])
    figures = [
        ("Page views by people", report.page_views, "int", "Pages delivered to people."),
        ("Visitors", report.visitors, "int", "Distinct pairs of network address and browser: an estimate."),
        ("Pages per visitor", round(report.page_views / report.visitors, 2) if report.visitors else None, "dec", ""),
        ("Page requests", report.page_requests, "int", "Requests for pages by anyone; design files not counted."),
        ("Automated page requests", ratio(automated, report.page_requests), "pct", "Share of page requests made by programs."),
        ("AI crawler page requests", report.totals.get("ai", 0), "int", ""),
        ("Vulnerability probes", report.scan_requests, "int", "Requests for files this site never had."),
        ("Probes answered with an error", ratio(report.scan_refused, report.scan_requests), "pct", ""),
        ("Addresses that probed", report.scan_sources, "int", "Shortened to their network."),
        ("All requests", report.requests, "int", "Pages and design files."),
        ("Cache hit rate", round(report.cache_hit_rate, 4) if report.cache_hit_rate is not None else None, "pct", ""),
        ("Median response (ms)", round(report.median_ms, 1) if report.median_ms is not None else None, "dec",
         "Pages delivered to people, as CloudFront measured them."),
        ("95th percentile response (ms)", round(report.p95_ms, 1) if report.p95_ms is not None else None, "dec", ""),
        ("Data served (bytes)", report.bytes_served, "int", ""),
        ("Client errors (4xx)", report.client_errors, "int", "Include the refused probes."),
        ("Server errors (5xx)", report.server_errors, "int", ""),
        ("Log files read", report.files, "int", ""),
        ("Log entries", report.lines, "int", ""),
        ("Entries that could not be read", report.skipped, "int", ""),
    ]
    summary.preface.append([("Figure", "head"), ("Value", "head"), ("", "head"), ("Note", "head")])
    for name, value, kind, note in figures:
        summary.preface.append([(name, "label"), (value, kind), (None, "text"), (note, "note")])
    summary.preface.append([])
    summary.preface.append([("Page requests by source", "head"), ("Requests", "head"), ("Share", "head"), ("What it covers", "head")])
    for key, name in CATEGORIES:
        value = report.totals.get(key, 0)
        summary.preface.append([(name, "label"), (value, "int"), (ratio(value, report.page_requests), "pct"),
                                (CATEGORY_HELP[key], "note")])

    daily = Sheet("Daily", [("Date", "date"), ("Weekday", "text")] + [(name, "int") for _, name in CATEGORIES]
                  + [("All page requests", "int"), ("Page views by people", "int"), ("Visitors", "int")])
    for i, day in enumerate(report.days):
        values = [report.daily[key][i] for key, _ in CATEGORIES]
        daily.rows.append([day, WEEKDAYS[day.weekday()], *values, sum(values), report.daily_views[i],
                           report.daily_visitors[i]])

    pages = Sheet("Pages", [("Page", "text"), ("Address", "text"), ("Page views", "int"), ("Share", "pct")])
    pages.rows = [[label, path, n, ratio(n, report.page_views)] for label, path, n in report.pages]

    arrivals = sum(n for _, n in report.referrers)
    referrers = Sheet("Referrers", [("Linked from", "text"), ("Page views", "int"), ("Share", "pct")])
    referrers.rows = [[name, n, ratio(n, arrivals)] for name, n in report.referrers]

    countries = Sheet("Countries", [("Country", "text"), ("Code", "text"), ("Visitors", "int"), ("Share", "pct")])
    countries.rows = [[name, code, n, ratio(n, report.visitors)] for name, code, n in report.countries]

    technology = Sheet("Technology", [("Measure", "text"), ("Name", "text"), ("Count", "int"), ("Share", "pct")])
    for measure, items, total in (("Language (page views)", report.languages, report.page_views),
                                  ("Device (visitors)", report.devices, report.visitors),
                                  ("Browser (visitors)", report.browsers, report.visitors),
                                  ("Operating system (visitors)", report.systems, report.visitors)):
        technology.rows += [[measure, name, n, ratio(n, total)] for name, n in items]

    hours = Sheet("Hours", [("Weekday", "text")] + [(f"{h:02d}:00", "int") for h in range(24)] + [("Total", "int")],
                  widths=[10] + [7] * 24 + [9])
    hours.rows = [[WEEKDAYS[d], *values, sum(values)] for d, values in enumerate(report.heatmap)]

    crawlers = Sheet("Crawlers", [("Crawler", "text"), ("Source", "text"), ("Requests", "int"), ("Pages", "int"),
                                  ("Read robots.txt", "text"), ("First seen", "datetime"), ("Last seen", "datetime")])
    crawlers.rows = [[b.name, CATEGORY_NAMES[b.category], b.requests, b.pages, "Yes" if b.robots else "No", b.first, b.last]
                     for b in report.bots]

    scrapers = Sheet("Scrapers", [("Address (shortened)", "text"), ("Network", "text"), ("Country", "text"),
                                  ("Client", "text"), ("Reason", "text"), ("Requests", "int"), ("Pages", "int"),
                                  ("Most pages per minute", "int"), ("Last seen", "datetime"), ("User agent", "wrap")])
    scrapers.rows = [[c.source, c.network, c.country, c.client, c.reason, c.requests, c.pages, c.peak, c.last, c.user_agent]
                     for c in report.clients]

    probes = Sheet("Probes", [("Path", "text"), ("Attempts", "int"), ("Addresses", "int"), ("Last seen", "datetime")])
    probes.rows = [[s.path, s.requests, s.sources, s.last] for s in report.scans]

    networks = Sheet("Probe networks", [("Network", "text"), ("Probes", "int"), ("Share", "pct")])
    networks.rows = [[name, n, ratio(n, report.scan_requests)] for name, n in report.scan_networks]

    missing = Sheet("Missing pages", [("Address", "text"), ("Page views", "int")])
    missing.rows = [[path, n] for path, n in report.not_found]

    return [summary, daily, pages, referrers, countries, technology, hours, crawlers, scrapers, probes, networks, missing]


def write_workbook(report: Report, path: Path) -> Path:
    path = Path(path)
    all_sheets = sheets(report)
    files: dict[str, str] = {}
    defined = []
    for i, sheet in enumerate(all_sheets):
        xml, filter_range = sheet_xml(sheet, selected=i == 0)
        files[f"xl/worksheets/sheet{i + 1}.xml"] = xml
        if filter_range:
            start, end = filter_range.split(":")
            absolute = lambda ref: "$" + re.sub(r"(\d+)", r"$\1", ref, count=1)
            name = SHEET_NAME.sub("", sheet.name).replace("'", "''")
            defined.append(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
                           f"'{escape(name)}'!{absolute(start)}:{absolute(end)}</definedName>")
    sheet_entries = "".join(f'<sheet name="{escape(SHEET_NAME.sub("", s.name)[:31])}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                            for i, s in enumerate(all_sheets))
    defined_names = f'<definedNames>{"".join(defined)}</definedNames>' if defined else ""
    files["xl/workbook.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<bookViews><workbookView activeTab="0"/></bookViews><sheets>{sheet_entries}</sheets>{defined_names}</workbook>')
    relations = "".join(
        f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i + 1}.xml"/>' for i in range(len(all_sheets)))
    styles_id = len(all_sheets) + 1
    files["xl/_rels/workbook.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{relations}<Relationship Id="rId{styles_id}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>")
    files["xl/styles.xml"] = STYLES
    created = report.generated.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files["docProps/core.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{escape(text(f'Traffic report {report.site} {report.start} to {report.end}'))}</dc:title>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{created}</dcterms:created></cp:coreProperties>')
    files["_rels/.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
        'Target="docProps/core.xml"/></Relationships>')
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(len(all_sheets)))
    files["[Content_Types].xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        f"{overrides}"
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        "</Types>")
    order = ["[Content_Types].xml", "_rels/.rels", "docProps/core.xml", "xl/workbook.xml", "xl/_rels/workbook.xml.rels",
             "xl/styles.xml"] + [f"xl/worksheets/sheet{i + 1}.xml" for i in range(len(all_sheets))]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in order:
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, files[name].encode("utf-8"))
    temporary.replace(path)
    return path
