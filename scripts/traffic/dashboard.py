"""The traffic report as one self-contained HTML page.

The page runs no scripts and loads nothing: the font is embedded and the charts are inline SVG
drawn here. Its Content-Security-Policy allows only the page's own stylesheet (by hash), so
nothing else could run or load even if a log value slipped through as markup, and every value
taken from the logs is HTML-escaped. Charts measure across in percent and down in pixels, so
text keeps its size on any screen and on paper. Printing the page gives the A4 PDF (pdf.py).
"""

from __future__ import annotations

import base64
import hashlib
import html
import math
from datetime import date, datetime
from pathlib import Path

from .classify import CATEGORIES, CATEGORY_HELP, CATEGORY_NAMES
from .report import LOCAL, WEEKDAYS, Report

FONT = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "public-sans-latin-wght-normal.woff2"
KEYS = [key for key, _ in CATEGORIES]
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SHOW_RANKED = 10   # rows in ranked lists (the spreadsheet has every row)
SHOW_ROWS = 15     # rows in tables
PLOT_H = 240       # height of the daily chart, px
ROW_H = 26         # height of a heatmap row, px
GAP = 2            # surface gap between stacked segments, px

# Series colours (checked for colour-blind separation and contrast with the dataviz palette
# validator, light and dark separately) and the five steps of the heatmap ramp.
LIGHT = {"people": "#2E9A84", "search": "#7A6AD8", "ai": "#D96A58", "bots": "#3D8FD1", "scrapers": "#C08419",
         "scans": "#C2549A", "h0": "#EDF2F0", "h1": "#86C2B1", "h2": "#5FAA95", "h3": "#3F917C", "h4": "#2A7563",
         "h5": "#1B5A4C"}
DARK = {"people": "#3FA68E", "search": "#968AE8", "ai": "#DC7462", "bots": "#5AA4E2", "scrapers": "#C58C26",
        "scans": "#D46BAE", "h0": "#2B3539", "h1": "#35735F", "h2": "#3F8A76", "h3": "#55A58F", "h4": "#79C0AA",
        "h5": "#A8DCCB"}

STYLE = """
@font-face{font-family:"Public Sans";font-style:normal;font-weight:100 900;font-display:block;src:url(data:font/woff2;base64,__FONT__) format("woff2")}
:root{color-scheme:light;
--bg:#F3F6F5;--surface:#FFFFFF;--raised:#F7FAF9;--ink:#2F3B40;--muted:#5D6C71;--line:#E0E7E4;--gridline:#E9EEEC;--axis:#BFCBC6;
--hover:rgba(47,59,64,.06);--accent:#3A7365;--accent-ink:#2E5C51;--lav-ink:#5B5296;--chip:#EEF3F1;
--glow-a:rgba(143,193,181,.30);--glow-b:rgba(199,193,235,.34);--glow-c:rgba(241,203,198,.24);
--hero:linear-gradient(118deg,#E1F1EB 0%,#ECEAFA 55%,#FBEAE6 100%);--hero-line:rgba(47,59,64,.08);
--shadow:0 1px 2px rgba(47,59,64,.05),0 12px 32px -16px rgba(47,59,64,.16);
--sans:"Public Sans","Segoe UI",system-ui,-apple-system,Helvetica,Arial,sans-serif;
--mono:ui-monospace,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
__LIGHT__}
@media screen and (prefers-color-scheme:dark){:root{color-scheme:dark;
--bg:#1A2124;--surface:#242D31;--raised:#2A3438;--ink:#E1E8E6;--muted:#A8B5B3;--line:#36423F;--gridline:#313C3A;--axis:#56635F;
--hover:rgba(255,255,255,.05);--accent:#8FCDBE;--accent-ink:#B2E1D4;--lav-ink:#BEB7F2;--chip:#2E393D;
--glow-a:rgba(111,166,151,.16);--glow-b:rgba(106,99,163,.22);--glow-c:rgba(150,90,84,.14);
--hero:linear-gradient(118deg,#1F3430 0%,#2A2942 55%,#392A28 100%);--hero-line:rgba(255,255,255,.07);
--shadow:0 1px 2px rgba(0,0,0,.3),0 14px 36px -18px rgba(0,0,0,.6);
__DARK__}}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%;scroll-behavior:smooth}
body{margin:0;min-height:100vh;color:var(--ink);font:400 15px/1.55 var(--sans);-webkit-font-smoothing:antialiased;
background:radial-gradient(1100px 640px at -8% -14%,var(--glow-a),transparent 62%),radial-gradient(1000px 620px at 108% -8%,var(--glow-b),transparent 62%),radial-gradient(1000px 760px at 50% 108%,var(--glow-c),transparent 70%),var(--bg)}
h1,h2,h3,p{margin:0}
a{color:var(--accent);text-underline-offset:3px}
a:hover{color:var(--lav-ink)}
:focus-visible{outline:2px solid var(--lav-ink);outline-offset:3px;border-radius:6px}
.vh{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
.wrap{max-width:1200px;margin:0 auto;padding:28px 24px 48px}
.hero{background:var(--hero);border:1px solid var(--hero-line);border-radius:20px;padding:26px 28px 0;box-shadow:var(--shadow);margin-bottom:22px}
.hero-top{display:flex;flex-wrap:wrap;gap:18px 28px;align-items:flex-start;justify-content:space-between}
.eyebrow{font-size:12px;font-weight:650;letter-spacing:.09em;text-transform:uppercase;color:var(--accent-ink)}
h1{font-size:29px;font-weight:700;letter-spacing:-.015em;line-height:1.2;margin-top:6px;overflow-wrap:anywhere}
.period{margin-top:8px;color:var(--muted);font-size:14px}
.sep-dot{margin:0 .5em;opacity:.55}
.exports{display:flex;gap:10px;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;gap:9px;padding:9px 15px;border-radius:11px;background:var(--surface);color:var(--ink);text-decoration:none;font-weight:600;font-size:14px;border:1px solid var(--line);box-shadow:0 1px 2px rgba(47,59,64,.06)}
.btn:hover{color:var(--accent-ink);border-color:var(--accent)}
.btn svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round;flex:none}
.btn small{color:var(--muted);font-weight:500;font-size:12.5px}
.tabs{display:flex;gap:2px;margin:18px -10px 0;overflow-x:auto}
.tabs a{padding:11px 12px 12px;color:var(--muted);text-decoration:none;font-size:14px;font-weight:550;border-bottom:2px solid transparent;white-space:nowrap}
.tabs a:hover{color:var(--ink);border-bottom-color:var(--accent)}
.banner{display:flex;gap:12px;align-items:flex-start;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--lav-ink);border-radius:12px;padding:13px 16px;margin-bottom:22px;font-size:14px;box-shadow:var(--shadow)}
.banner svg{width:18px;height:18px;flex:none;margin-top:2px;fill:none;stroke:var(--lav-ink);stroke-width:2;stroke-linecap:round}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:20px;margin-bottom:20px}
.s12{grid-column:span 12}.s7{grid-column:span 7}.s6{grid-column:span 6}.s5{grid-column:span 5}
.card{background:var(--surface);border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow);padding:22px 24px;min-width:0}
.card-head{margin-bottom:18px;scroll-margin-top:18px}
h2{font-size:16.5px;font-weight:650;letter-spacing:-.005em;line-height:1.3}
h3{font-size:13px;font-weight:650;color:var(--muted);margin-bottom:10px}
.sub{color:var(--muted);font-size:13.5px;margin-top:4px;max-width:80ch}
.empty{color:var(--muted);font-size:14px;padding:6px 0}
.kpi-hero{display:flex;flex-direction:column;justify-content:space-between;gap:18px}
.kpi-label{font-size:13.5px;font-weight:600;color:var(--muted)}
.kpi-value{font-size:48px;font-weight:700;letter-spacing:-.025em;line-height:1.05;margin-top:8px}
.kpi-note{font-size:13.5px;color:var(--muted);margin-top:8px;max-width:44ch}
.mini{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:0;padding:14px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.mini dt{font-size:12.5px;color:var(--muted);font-weight:600}
.mini dd{margin:3px 0 0;font-size:17px;font-weight:650}
.stack{display:flex;flex-direction:column;gap:20px;min-width:0}
.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}
.tile{display:flex;flex-direction:column;justify-content:space-between;gap:12px;padding:18px 20px}
.tile .kpi-value{font-size:27px;margin-top:4px}
.tile .kpi-note{margin-top:4px;font-size:13px}
.spark{display:block;width:100%;overflow:visible}
.spark .line{fill:none;stroke:var(--tone);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.spark .end{fill:var(--tone);stroke:var(--surface);stroke-width:2}
.spark .st{stop-color:var(--tone);stop-opacity:.22}
.spark .st0{stop-color:var(--tone);stop-opacity:0}
.spark-cap{display:flex;justify-content:space-between;color:var(--muted);font-size:12px;margin-top:6px}
.t-neutral{--tone:var(--muted)}
.mixwrap{border-radius:999px;overflow:hidden;margin-bottom:18px}
.mixbar{display:block}
.mixbar .sep{stroke:var(--surface);stroke-width:2}
.legend{list-style:none;margin:0 0 24px;padding:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px 28px}
.lg{display:grid;grid-template-columns:12px minmax(0,1fr) auto;gap:3px 10px;align-items:baseline}
.lg .sw{width:12px;height:12px;border-radius:4px;align-self:center}
.lg-name{font-weight:600;font-size:14px}
.lg-val{font-weight:650;font-size:14px}
.lg-val small{color:var(--muted);font-weight:500;font-size:12.5px;margin-left:6px}
.lg-help{grid-column:2/4;color:var(--muted);font-size:12.5px;line-height:1.45}
.colchart{display:grid;grid-template-columns:46px minmax(0,1fr);column-gap:10px}
.yaxis{display:flex;flex-direction:column;justify-content:space-between;height:256px;margin-top:-8px;font-size:12px;line-height:16px;color:var(--muted);text-align:right;font-variant-numeric:tabular-nums}
.plot{display:block;overflow:visible}
.gl{stroke:var(--gridline);stroke-width:1;shape-rendering:crispEdges}
.base{stroke:var(--axis);stroke-width:1;shape-rendering:crispEdges}
.hit{fill:transparent}
.col:hover .hit{fill:var(--hover)}
.xaxis{grid-column:2;display:block;overflow:visible;margin-top:6px}
.xaxis text{fill:var(--muted);font-size:12px;font-family:var(--sans)}
.heat{display:grid;grid-template-columns:34px minmax(0,1fr);column-gap:10px}
.rows{display:flex;flex-direction:column;font-size:12px;color:var(--muted)}
.rows span{height:26px;line-height:26px}
.cells{display:block}
.cells rect{stroke:var(--surface);stroke-width:2}
.cells rect:hover{stroke:var(--ink)}
.heat-foot{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px 20px;margin-top:12px;font-size:13px;color:var(--muted)}
.scale{display:flex;align-items:center;gap:5px;font-size:12px}
.scale i{display:inline-block;width:18px;height:10px;border-radius:3px}
.scale i:first-of-type{margin-left:4px}.scale i:last-of-type{margin-right:4px}
.ranked{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:minmax(0,1fr);gap:13px}
.rk-head{display:flex;align-items:baseline;gap:10px;font-size:14px;margin-bottom:6px}
.rk-label{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rk-sub{color:var(--muted);font-size:12.5px;margin-left:8px}
.rk-val{font-weight:650;font-variant-numeric:tabular-nums}
.rk-share{color:var(--muted);font-size:12.5px;min-width:3.2em;text-align:right;font-variant-numeric:tabular-nums}
.rk-bar{display:block}
.more{margin-top:14px;font-size:12.5px;color:var(--muted)}
.groups{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px 28px}
.groups .ranked{gap:10px}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13.5px}
caption{text-align:left}
th{text-align:left;font-weight:600;color:var(--muted);font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;padding:0 12px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
tbody th{font-size:13.5px;text-transform:none;letter-spacing:0;color:var(--ink);font-weight:500;padding:10px 12px}
th:first-child,td:first-child{padding-left:0}
th:last-child,td:last-child{padding-right:0}
tbody tr:last-child td,tbody tr:last-child th{border-bottom:0}
tbody tr:hover td,tbody tr:hover th{background:var(--hover)}
.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.why{display:block;color:var(--muted);font-size:12.5px;margin-top:2px}
.agent{overflow-wrap:anywhere}
code{font-family:var(--mono);font-size:12.5px;background:var(--chip);padding:2px 7px;border-radius:6px;overflow-wrap:anywhere;-webkit-box-decoration-break:clone;box-decoration-break:clone}
table.fixed{table-layout:fixed}
table.fixed code{display:inline-block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:top}
.probes th:nth-child(1){width:50%}.probes th:nth-child(2){width:14%}.probes th:nth-child(3){width:15%}
.missing th:nth-child(1){width:70%}
.chip{display:inline-flex;align-items:center;gap:8px;white-space:nowrap}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;flex:none}
.summary-line{font-size:14px;margin:-4px 0 16px}
.summary-line strong{font-weight:650}
.stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:14px;margin:0}
.stat{padding:14px 16px;border-radius:12px;background:var(--raised);border:1px solid var(--line);min-width:0}
.stat dt{font-size:12.5px;color:var(--muted);font-weight:600}
.stat dd{margin:6px 0 0;font-size:22px;font-weight:700;letter-spacing:-.01em}
.notes{margin:0;padding-left:1.15em;color:var(--muted);font-size:13.5px;display:grid;gap:7px;max-width:110ch}
details.table-view{margin-top:18px}
details.table-view summary{cursor:pointer;color:var(--accent);font-size:13.5px;font-weight:600;width:max-content;max-width:100%}
details.table-view[open] summary{margin-bottom:12px}
details.table-view table{font-size:12.5px}
details.table-view td,details.table-view th{padding:6px 8px}
.foot{margin-top:6px;text-align:center;color:var(--muted);font-size:12.5px}
__SERIES__
@media screen and (max-width:960px){.s7,.s6,.s5{grid-column:span 12}.stats{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media screen and (max-width:640px){.wrap{padding:16px 12px 32px}.hero{padding:20px 18px 0}.card{padding:18px 16px}.legend,.groups,.tiles{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.kpi-value{font-size:40px}h1{font-size:23px}}
@page{size:A4;margin:12mm 11mm 15mm}
@media print{
:root{--shadow:none}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{background:#fff;zoom:.8}
.wrap{max-width:none;padding:0}
.no-print,details.table-view{display:none!important}
.hero{padding:18px 20px;margin-bottom:14px;border-radius:14px}
.grid{gap:12px;margin-bottom:12px}
.card{padding:16px 18px;break-inside:avoid;border-radius:12px}
.card.flow{break-inside:auto}
.security-row>*{grid-column:span 12}
.security-row .stack{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
thead{display:table-header-group}
.kpi-value{font-size:38px}.tile .kpi-value{font-size:22px}
.legend{gap:10px 18px;margin-bottom:16px}
.table-wrap{overflow:visible}
tr{break-inside:avoid}
a{color:var(--ink);text-decoration:none}
}
"""

ICON_DOWNLOAD = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 19.5h14"/></svg>'
ICON_INFO = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.1"/></svg>'


# ---------- Formatting ----------

def esc(value) -> str:
    return html.escape(str(value), quote=True)


def num(value: float) -> str:
    return f"{value:,.0f}"


def share(part: float, whole: float) -> str:
    """Percentage as HTML, e.g. "27%" or "&lt;1%"."""
    if not whole:
        return "0%"
    percent = 100 * part / whole
    if 0 < percent < 1:
        return "&lt;1%"
    return f"{percent:.0f}%"


def day_text(day: date | datetime, year: bool = True) -> str:
    text = f"{day.day} {MONTHS[day.month - 1]}"
    return f"{text} {day.year}" if year else text


def period_text(start: date, end: date) -> str:
    if start == end:
        return day_text(end)
    if start.year != end.year:
        return f"{day_text(start)} – {day_text(end)}"
    if start.month == end.month:
        return f"{start.day}–{day_text(end)}"
    return f"{day_text(start, False)} – {day_text(end)}"


def time_text(moment: datetime) -> str:
    local = moment.astimezone(LOCAL)
    return f"{day_text(local, False)}, {local:%H:%M}"


def size_text(count: float) -> str:
    for unit in ("bytes", "kB", "MB", "GB"):
        if count < 1000:
            return f"{count:,.0f} {unit}" if unit == "bytes" else f"{count:,.1f} {unit}"
        count /= 1000
    return f"{count:,.1f} TB"


def ms_text(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.0f} ms" if value < 1000 else f"{value / 1000:,.1f} s"


def nice_scale(peak: float, most: int = 5) -> tuple[int, int]:
    """Top of the axis and the step between grid lines: whole, round numbers, at most `most` steps."""
    if peak <= 0:
        return 4, 1
    power = 10 ** math.floor(math.log10(peak / most))
    step = 1
    for factor in (1, 2, 2.5, 5, 10, 20):
        step = factor * power
        if step >= 1 and float(step).is_integer() and math.ceil(peak / step) <= most:
            break
    step = max(1, int(step))
    return step * math.ceil(peak / step), step


# ---------- Charts ----------

class Ids:
    """Unique ids for the gradients of the sparklines."""

    def __init__(self):
        self.count = 0

    def next(self, prefix: str) -> str:
        self.count += 1
        return f"{prefix}-{self.count}"


def sparkline(values: list[int], tone: str, label: str, ids: Ids, height: int = 52) -> str:
    """A small line with a soft area under it; the dot marks the last day."""
    if len(values) < 2:
        return ""
    width, pad = 300, 5
    peak = max(values) or 1
    xs = [i * width / (len(values) - 1) for i in range(len(values))]
    ys = [height - pad - v / peak * (height - 2 * pad) for v in values]
    points = " L".join(f"{x:.2f},{y:.2f}" for x, y in zip(xs, ys))
    gradient = ids.next("fade")
    return (
        f'<svg class="spark t-{tone}" width="100%" height="{height}" role="img" aria-label="{esc(label)}">'
        f'<defs><linearGradient id="{gradient}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" class="st"/><stop offset="1" class="st0"/></linearGradient></defs>'
        f'<svg width="100%" height="{height}" viewBox="0 0 {width} {height}" preserveAspectRatio="none">'
        f'<path d="M0,{height} L{points} L{width},{height} Z" fill="url(#{gradient})"/>'
        f'<path class="line" d="M{points}" vector-effect="non-scaling-stroke"/></svg>'
        f'<circle class="end" cx="100%" cy="{ys[-1]:.2f}" r="4"/></svg>'
    )


def column(x: float, width: float, top: float, height: float, key: str, rounded: bool) -> str:
    """One stacked segment; the top one gets a 4px rounded end, the baseline stays square."""
    rect = f'<rect class="f-{key}" x="{x:.3f}%" width="{width:.3f}%"'
    if not rounded:
        return f'{rect} y="{top:.2f}" height="{height:.2f}"/>'
    radius = min(4.0, height / 2)
    square = f'{rect} y="{top + radius:.2f}" height="{height - radius:.2f}"/>' if height > radius else ""
    return f'{rect} y="{top:.2f}" height="{height:.2f}" rx="{radius:.2f}"/>{square}'


def daily_chart(report: Report) -> str:
    days = report.days
    totals = [sum(report.daily[key][i] for key in KEYS) for i in range(len(days))]
    top, step = nice_scale(max(totals, default=0))
    ticks = list(range(top, -1, -step))
    slot = 100 / len(days)
    bar = min(0.62, 24 * len(days) / 1000)  # about 24px wide at most on a wide screen
    out = ['<div class="colchart">', '<div class="yaxis" aria-hidden="true">']
    out += [f"<span>{num(t)}</span>" for t in ticks]
    out += ["</div>", f'<svg class="plot" width="100%" height="{PLOT_H}" role="img" '
                      'aria-label="Page requests per day, stacked by source">']
    for t in ticks:
        y = min(max(PLOT_H - t / top * PLOT_H, 0.5), PLOT_H - 0.5)
        out.append(f'<line class="{"base" if t == 0 else "gl"}" x1="0" x2="100%" y1="{y:.1f}" y2="{y:.1f}"/>')
    for i, day in enumerate(days):
        tip = [f"{DAY_NAMES[day.weekday()]}, {day_text(day)}"]
        tip += [f"{CATEGORY_NAMES[key]}: {num(report.daily[key][i])}" for key in KEYS if report.daily[key][i]]
        tip.append(f"Total: {num(totals[i])}")
        out.append(f'<g class="col"><title>{esc(chr(10).join(tip))}</title>'
                   f'<rect class="hit" x="{i * slot:.3f}%" y="0" width="{slot:.3f}%" height="{PLOT_H}"/>')
        segments = [(key, report.daily[key][i]) for key in KEYS if report.daily[key][i]]
        x = i * slot + slot * (1 - bar) / 2
        floor = float(PLOT_H)
        for j, (key, value) in enumerate(segments):
            height = value / top * PLOT_H
            bottom = floor - (GAP if j else 0)
            visible = max(bottom - (floor - height), 1.0)
            out.append(column(x, slot * bar, bottom - visible, visible, key, rounded=j == len(segments) - 1))
            floor -= height
        out.append("</g>")
    out.append("</svg>")
    out.append('<svg class="xaxis" width="100%" height="16" aria-hidden="true">')
    for i, day in enumerate(days):
        if len(days) <= 10 or day.weekday() == 0:
            centre = (i + 0.5) * slot
            anchor, x = ("start", i * slot) if centre < 3 else ("end", (i + 1) * slot) if centre > 97 else ("middle", centre)
            out.append(f'<text x="{x:.3f}%" y="12" text-anchor="{anchor}">{day_text(day, False)}</text>')
    out.append("</svg></div>")
    return "".join(out)


def daily_table(report: Report) -> str:
    head = "".join(f'<th scope="col" class="n">{esc(name)}</th>' for _, name in CATEGORIES)
    rows = []
    for i, day in enumerate(report.days):
        cells = "".join(f'<td class="n">{num(report.daily[key][i])}</td>' for key in KEYS)
        total = sum(report.daily[key][i] for key in KEYS)
        rows.append(f'<tr><th scope="row">{WEEKDAYS[day.weekday()]} {day_text(day, False)}</th>{cells}'
                    f'<td class="n">{num(total)}</td></tr>')
    return ('<details class="table-view"><summary>Show the figures as a table</summary>'
            '<div class="table-wrap" tabindex="0" role="region" aria-label="Page requests per day"><table>'
            f'<thead><tr><th scope="col">Day</th>{head}<th scope="col" class="n">Total</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></details>')


def source_mix(report: Report) -> str:
    total = report.page_requests
    if not total:
        return ""
    out = ['<div class="mixwrap"><svg class="mixbar" width="100%" height="12" role="img" '
           'aria-label="Share of page requests by source">']
    x, edges = 0.0, []
    for key, name in CATEGORIES:
        value = report.totals[key]
        if not value:
            continue
        width = value / total * 100
        out.append(f'<rect class="f-{key}" x="{x:.3f}%" y="0" width="{width:.3f}%" height="12">'
                   f'<title>{esc(name)}: {num(value)} ({share(value, total)})</title></rect>')
        x += width
        edges.append(x)
    out += [f'<line class="sep" x1="{e:.3f}%" x2="{e:.3f}%" y1="0" y2="12"/>' for e in edges[:-1]]
    out.append("</svg></div>")
    return "".join(out)


def legend(report: Report) -> str:
    items = []
    for key, name in CATEGORIES:
        value = report.totals[key]
        items.append(f'<li class="lg"><i class="sw b-{key}" aria-hidden="true"></i><span class="lg-name">{esc(name)}</span>'
                     f'<span class="lg-val">{num(value)}<small>{share(value, report.page_requests)}</small></span>'
                     f'<span class="lg-help">{esc(CATEGORY_HELP[key])}</span></li>')
    return f'<ul class="legend">{"".join(items)}</ul>'


def heat_level(value: int, peak: int) -> int:
    return 0 if value <= 0 or peak <= 0 else min(5, max(1, math.ceil(value / peak * 5)))


def heatmap(report: Report) -> str:
    peak = max((max(row) for row in report.heatmap), default=0)
    width = 100 / 24
    out = ['<div class="heat"><div class="rows" aria-hidden="true">']
    out += [f"<span>{name}</span>" for name in WEEKDAYS]
    out += ["</div>", f'<svg class="cells" width="100%" height="{7 * ROW_H}" role="img" '
                      'aria-label="Page views by weekday and hour">']
    for row, values in enumerate(report.heatmap):
        for hour, value in enumerate(values):
            views = f"{num(value)} page view{'' if value == 1 else 's'}"
            out.append(f'<rect class="h{heat_level(value, peak)}" x="{hour * width:.4f}%" y="{row * ROW_H}" '
                       f'width="{width:.4f}%" height="{ROW_H}" rx="5"><title>{DAY_NAMES[row]}, '
                       f'{hour:02d}:00–{(hour + 1) % 24:02d}:00: {views}</title></rect>')
    out.append("</svg>")
    out.append('<svg class="xaxis" width="100%" height="16" aria-hidden="true">')
    out += [f'<text x="{(hour + 0.5) * width:.4f}%" y="12" text-anchor="middle">{hour:02d}</text>'
            for hour in range(0, 24, 3)]
    out.append("</svg></div>")
    busiest = ""
    if peak:
        row, hour = max(((r, h) for r in range(7) for h in range(24)), key=lambda rh: (report.heatmap[rh[0]][rh[1]], -rh[0], -rh[1]))
        busiest = (f"Busiest hour: <strong>{DAY_NAMES[row]}s, {hour:02d}:00–{(hour + 1) % 24:02d}:00</strong> "
                   f"({num(peak)} page views over the period).")
    scale = "".join(f'<i class="hb{level}"></i>' for level in range(1, 6))
    out.append(f'<div class="heat-foot"><p>{busiest}</p><p class="scale" aria-hidden="true">Fewer{scale}More'
               f'<span class="sep-dot">·</span><i class="hb0"></i>None</p></div>')
    return "".join(out)


def heat_table(report: Report) -> str:
    head = "".join(f'<th scope="col" class="n">{hour:02d}</th>' for hour in range(24))
    rows = "".join(f'<tr><th scope="row">{WEEKDAYS[r]}</th>' + "".join(f'<td class="n">{v}</td>' for v in values) + "</tr>"
                   for r, values in enumerate(report.heatmap))
    return ('<details class="table-view"><summary>Show the figures as a table</summary>'
            '<div class="table-wrap" tabindex="0" role="region" aria-label="Page views by weekday and hour"><table>'
            f'<thead><tr><th scope="col">Day</th>{head}</tr></thead><tbody>{rows}</tbody></table></div></details>')


def ranked(items: list[tuple[str, str, int]], total: int, empty: str, *, tone: str = "people",
           limit: int = SHOW_RANKED) -> str:
    """Ranked bars: label, optional detail, value and share; the longest bar is the largest value."""
    if not items:
        return f'<p class="empty">{esc(empty)}</p>'
    shown = items[:limit]
    peak = max(value for _, _, value in shown) or 1
    rows = []
    for label, detail, value in shown:
        width = value / peak * 100
        sub = f'<span class="rk-sub">{esc(detail)}</span>' if detail else ""
        rows.append(f'<li><div class="rk-head"><span class="rk-label" title="{esc(label)}">{esc(label)}{sub}</span>'
                    f'<span class="rk-val">{num(value)}</span><span class="rk-share">{share(value, total)}</span></div>'
                    f'<svg class="rk-bar" width="100%" height="8" aria-hidden="true">'
                    f'<rect class="f-{tone}" width="{width:.3f}%" height="8" rx="4"/>'
                    f'<rect class="f-{tone}" width="{width / 2:.3f}%" height="8"/></svg></li>')
    more = (f'<p class="more">{num(len(items) - limit)} more in the spreadsheet.</p>' if len(items) > limit else "")
    return f'<ol class="ranked">{"".join(rows)}</ol>{more}'


def chip(key: str) -> str:
    return f'<span class="chip"><i class="sw b-{key}" aria-hidden="true"></i>{esc(CATEGORY_NAMES[key])}</span>'


def table(head: list[tuple[str, bool]], rows: list[str], label: str, kind: str = "") -> str:
    """A table; kind "fixed probes" or "fixed missing" fixes the column widths and shortens long paths."""
    cells = "".join(('<th scope="col" class="n">' if numeric else '<th scope="col">') + f"{esc(name)}</th>"
                    for name, numeric in head)
    classes = f' class="{kind}"' if kind else ""
    return (f'<div class="table-wrap" tabindex="0" role="region" aria-label="{esc(label)}, table"><table{classes}>'
            f'<caption class="vh">{esc(label)}</caption>'
            f'<thead><tr>{cells}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def more_rows(count: int) -> str:
    return f'<p class="more">{num(count - SHOW_ROWS)} more in the spreadsheet.</p>' if count > SHOW_ROWS else ""


# ---------- Page ----------

def card(anchor: str, title: str, sub: str, body: str, span: str = "s12", flow: bool = False) -> str:
    heading = f'<div class="card-head" id="{anchor}"><h2 id="{anchor}-title">{esc(title)}</h2>'
    heading += f'<p class="sub">{sub}</p></div>' if sub else "</div>"
    classes = " ".join(filter(None, ("card", span, "flow" if flow else "")))
    return f'<section class="{classes}" aria-labelledby="{anchor}-title">{heading}{body}</section>'


def font_data() -> str:
    try:
        return base64.b64encode(FONT.read_bytes()).decode("ascii")
    except OSError:
        return ""  # falls back to the system font


def stylesheet() -> str:
    tokens = lambda colours: "".join(f"--{name}:{value};" for name, value in colours.items())
    series = "".join(f".f-{k}{{fill:var(--{k})}}.b-{k}{{background:var(--{k})}}.t-{k}{{--tone:var(--{k})}}" for k in KEYS)
    series += "".join(f".h{i}{{fill:var(--h{i})}}.hb{i}{{background:var(--h{i})}}" for i in range(6))
    style = STYLE.replace("__LIGHT__", tokens(LIGHT)).replace("__DARK__", tokens(DARK)).replace("__SERIES__", series)
    font = font_data()
    if not font:
        style = style.split("\n", 2)[2]  # drop the @font-face line
    return style.replace("__FONT__", font)


def overview(report: Report, ids: Ids) -> str:
    people = report.totals["people"]
    programs = report.page_requests - people
    automated = [sum(report.daily[k][i] for k in KEYS if k != "people") for i in range(len(report.days))]
    ai_crawlers = sum(1 for bot in report.bots if bot.category == "ai")
    first, last = day_text(report.start, False), day_text(report.end, False)
    german = dict(report.languages).get("German", 0)
    best = max(range(len(report.days)), key=lambda i: (report.daily_views[i], -i), default=None)
    best_day = (f"{WEEKDAYS[report.days[best].weekday()]} {day_text(report.days[best], False)}"
                if best is not None and report.daily_views[best] else "—")
    figures = (("Pages per visitor", f"{report.page_views / report.visitors:.1f}" if report.visitors else "—"),
               ("Read in German", share(german, report.page_views)),
               ("Busiest day", best_day))
    mini = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in figures)
    hero = (
        '<section class="card s5 kpi-hero" aria-labelledby="overview-title">'
        '<div><h2 class="kpi-label" id="overview-title">Page views by people</h2>'
        f'<p class="kpi-value">{num(report.page_views)}</p>'
        f'<p class="kpi-note">{share(people, report.page_requests)} of all page requests came from people; '
        f'the rest from search engines, bots and scripts.</p></div>'
        f'<dl class="mini">{mini}</dl>'
        f'<div>{sparkline(report.daily_views, "people", "Page views per day", ids, height=92)}'
        f'<p class="spark-cap" aria-hidden="true"><span>{first}</span><span>Page views per day</span><span>{last}</span></p></div>'
        "</section>"
    )

    def tile(label: str, value: str, note: str, values: list[int], tone: str) -> str:
        return (f'<section class="card tile"><div><h3 class="kpi-label">{label}</h3><p class="kpi-value">{value}</p>'
                f'<p class="kpi-note">{note}</p></div>{sparkline(values, tone, label + " per day", ids)}</section>')

    refused = share(report.scan_refused, report.scan_requests)
    tiles = "".join((
        tile("Visitors", num(report.visitors), "Distinct address and browser pairs, an estimate.",
             report.daily_visitors, "people"),
        tile("Automated page requests", share(programs, report.page_requests),
             f"{num(programs)} of {num(report.page_requests)} page requests came from programs.", automated, "neutral"),
        tile("AI crawlers", num(report.totals["ai"]),
             f"Page requests from {num(ai_crawlers)} AI crawler{'' if ai_crawlers == 1 else 's'} and assistants.",
             report.daily["ai"], "ai"),
        tile("Vulnerability probes", num(report.scan_requests),
             f"From {num(report.scan_sources)} addresses; {refused} answered with an error." if report.scan_requests
             else "No probes in this period.", report.daily["scans"], "scans"),
    ))
    return f'<div class="grid">{hero}<div class="s7 tiles">{tiles}</div></div>'


def sources(report: Report) -> str:
    body = source_mix(report) + legend(report) + daily_chart(report) + daily_table(report)
    sub = ("Page requests per day, by who made them. Design files (styles, fonts, images) are not counted, "
           "since a browser loads several per page and a crawler none.")
    return f'<div class="grid">{card("sources", "Who asks for pages", sub, body)}</div>'


def audience(report: Report) -> str:
    when = card("when", "When people read",
                f"Page views by weekday and hour ({esc(report.timezone)}). Hover over a cell for its count.",
                heatmap(report) + heat_table(report))
    pages = card("pages", "Most-read pages", "Page views by people.",
                 ranked([(label, path, n) for label, path, n in report.pages], report.page_views, "No page views yet."), "s6")
    arrivals = sum(n for _, n in report.referrers)
    referrers = card("referrers", "How people arrive",
                     "Page views reached from outside the site, by the site that linked here. &ldquo;Direct or "
                     "unknown&rdquo; covers bookmarks, typed addresses and apps that do not pass the link on.",
                     ranked([(name, "", n) for name, n in report.referrers], arrivals, "No page views yet."), "s6")
    countries = card("countries", "Countries", "Visitors by country, from the address of their network.",
                     ranked([(name, "", n) for name, _, n in report.countries], report.visitors, "No visitors yet."), "s6")
    groups = []
    for title, items, total in (("Language of pages read", report.languages, report.page_views),
                                ("Device", report.devices, report.visitors),
                                ("Browser", report.browsers, report.visitors),
                                ("Operating system", report.systems, report.visitors)):
        groups.append(f"<div><h3>{title}</h3>{ranked([(n, '', v) for n, v in items], total, 'Nothing yet.', limit=5)}</div>")
    technology = card("technology", "Language and technology",
                      "Language by page views; device, browser and system by visitors.",
                      f'<div class="groups">{"".join(groups)}</div>', "s6")
    return f'<div class="grid">{when}{pages}{referrers}{countries}{technology}</div>'


def crawlers(report: Report) -> str:
    rows = [f'<tr><td>{esc(b.name)}</td><td>{chip(b.category)}</td><td class="n">{num(b.requests)}</td>'
            f'<td class="n">{num(b.pages)}</td><td>{"Yes" if b.robots else "No"}</td><td class="n">{time_text(b.last)}</td></tr>'
            for b in report.bots[:SHOW_ROWS]]
    bots = ((table([("Crawler", False), ("Source", False), ("Requests", True), ("Pages", True), ("Read robots.txt", False),
                    ("Last seen", True)], rows, "Crawlers and bots") + more_rows(len(report.bots)))
            if rows else '<p class="empty">No crawlers or bots in this period.</p>')
    rows = [f'<tr><td>{esc(c.source)}<span class="why">{esc(c.network)} · {esc(c.country)}</span></td>'
            f'<td class="agent">{esc(c.client)}<span class="why">{esc(c.reason)}</span></td>'
            f'<td class="n">{num(c.requests)}</td><td class="n">{num(c.pages)}</td><td class="n">{num(c.peak)}</td>'
            f'<td class="n">{time_text(c.last)}</td></tr>' for c in report.clients[:SHOW_ROWS]]
    scrapers = ((table([("Address", False), ("Client and reason", False), ("Requests", True), ("Pages", True),
                        ("Most per minute", True), ("Last seen", True)], rows, "Scrapers and scripts")
                 + more_rows(len(report.clients)))
                if rows else '<p class="empty">No scrapers or scripts in this period.</p>')
    return ('<div class="grid">'
            + card("crawlers", "Crawlers and bots",
                   "Named crawlers, link previews and monitors. Google, Bing and Apple are checked against their own "
                   "networks, so a scraper calling itself Googlebot lands with the scrapers below.", bots, flow=True)
            + card("scrapers", "Scrapers and scripts",
                   "Programs fetching pages: HTTP libraries, headless browsers, fake crawlers and browsers that behave "
                   "like programs. Addresses are shortened to their network.", scrapers, flow=True)
            + "</div>")


def security(report: Report) -> str:
    if report.scan_requests:
        summary = (f'<p class="summary-line"><strong>{num(report.scan_requests)}</strong> probes from '
                   f'<strong>{num(report.scan_sources)}</strong> addresses; <strong>{share(report.scan_refused, report.scan_requests)}'
                   '</strong> answered with an error.</p>')
        rows = [f'<tr><td><code title="{esc(s.path)}">{esc(s.path)}</code></td><td class="n">{num(s.requests)}</td>'
                f'<td class="n">{num(s.sources)}</td><td class="n">{time_text(s.last)}</td></tr>' for s in report.scans[:SHOW_ROWS]]
        scans = summary + table([("Path", False), ("Attempts", True), ("Addresses", True), ("Last seen", True)], rows,
                                "Vulnerability probes", "fixed probes") + more_rows(len(report.scans))
    else:
        scans = '<p class="empty">No probes in this period.</p>'
    if report.not_found:
        rows = [f'<tr><td><code title="{esc(path)}">{esc(path)}</code></td><td class="n">{num(n)}</td></tr>'
                for path, n in report.not_found[:SHOW_ROWS]]
        missing = table([("Address", False), ("Page views", True)], rows, "Missing pages", "fixed missing") + \
            more_rows(len(report.not_found))
    else:
        missing = '<p class="empty">None: every link people followed led to a page.</p>'
    networks = ranked([(name, "", n) for name, n in report.scan_networks], report.scan_requests,
                      "No probes in this period.", tone="scans", limit=6)
    return ('<div class="grid security-row">'
            + card("security", "Vulnerability probes",
                   "Requests for files this site never had, such as <code>/.env</code> or <code>/wp-login.php</code>. "
                   "The site is static, so these find nothing; they show who is scanning.", scans, "s7", flow=True)
            + '<div class="s5 stack">'
            + card("networks", "Where probes come from", "Probes by the network they were sent from.", networks, "")
            + card("missing", "Missing pages", "Addresses people asked for that do not exist: worth checking for broken links.",
                   missing, "")
            + "</div></div>")


def delivery(report: Report) -> str:
    stats = (("Cache hit rate", "—" if report.cache_hit_rate is None else f"{report.cache_hit_rate * 100:.1f}%"),
             ("Median response", ms_text(report.median_ms)), ("95th percentile", ms_text(report.p95_ms)),
             ("Data served", size_text(report.bytes_served)), ("Client errors (4xx)", num(report.client_errors)),
             ("Server errors (5xx)", num(report.server_errors)))
    items = "".join(f'<div class="stat"><dt>{name}</dt><dd>{value}</dd></div>' for name, value in stats)
    sub = (f"All {num(report.requests)} requests: {num(report.page_requests)} for pages and {num(report.asset_requests)} "
           "for design files. Response times are for pages delivered to people, as CloudFront measured them; "
           "client errors include the refused probes.")
    return '<div class="grid">' + card("delivery", "Delivery", sub, f'<dl class="stats">{items}</dl>') + "</div>"


def notes(report: Report) -> str:
    read = f"Read {num(report.files)} log file{'' if report.files == 1 else 's'} with {num(report.lines)} entries"
    read += f"; {num(report.skipped)} could not be read." if report.skipped else "."
    items = (
        "Each request gets its source from what it asks for and how the client names itself. Browsers that act like "
        "programs (many pages a minute, no page design loaded, a cloud network, reading robots.txt) count as scrapers.",
        "Page views are pages delivered to people. Visitors are distinct pairs of network address and browser: an "
        "estimate, since one person can use several devices and several people can share an address.",
        "Addresses in this report are shortened to their network (203.0.113.x, or the /48 network for IPv6), and "
        "counted that way. The full "
        "logs stay in the private log bucket in Frankfurt and are deleted after 30 days.",
        f"{read} Times are {esc(report.timezone)}.",
    )
    body = '<ul class="notes">' + "".join(f"<li>{item}</li>" for item in items) + "</ul>"
    return f'<div class="grid">{card("about", "About this report", "", body)}</div>'


def render(report: Report, exports: dict[str, str] | None = None) -> str:
    """The whole page. `exports` maps "pdf" and "xlsx" to the file names of the sibling downloads."""
    exports = exports or {}
    style = stylesheet()
    digest = base64.b64encode(hashlib.sha256(style.encode("utf-8")).digest()).decode("ascii")
    csp = (f"default-src 'none'; style-src 'sha256-{digest}'; font-src data:; img-src data:; "
           "base-uri 'none'; form-action 'none'")
    ids = Ids()
    period = period_text(report.start, report.end)
    days = len(report.days)
    buttons = []
    for kind, label, hint in (("pdf", "Download PDF", "A4"), ("xlsx", "Download spreadsheet", "Excel")):
        if exports.get(kind):
            buttons.append(f'<a class="btn" href="{esc(exports[kind])}" download>{ICON_DOWNLOAD}{label}<small>{hint}</small></a>')
    tabs = "".join(f'<a href="#{anchor}">{name}</a>' for anchor, name in (
        ("overview-title", "Overview"), ("sources", "Sources"), ("when", "Audience"), ("crawlers", "Crawlers"),
        ("security", "Security"), ("delivery", "Delivery"), ("about", "About")))
    banner = ""
    if report.sample:
        banner = (f'<div class="banner" role="note">{ICON_INFO}<p><strong>Sample data.</strong> This report was made from '
                  "generated logs to show the layout; none of it is real traffic.</p></div>")
    generated = report.generated.astimezone(LOCAL)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="robots" content="noindex, nofollow">
<meta name="referrer" content="no-referrer">
<title>Traffic report · {esc(report.site)} · {period}</title>
<link rel="icon" href="data:,">
<style>{style}</style>
</head>
<body>
<div class="wrap">
<header class="hero">
<div class="hero-top">
<div>
<p class="eyebrow">Traffic report</p>
<h1>{esc(report.site)}</h1>
<p class="period">{period}<span class="sep-dot">·</span>{days} day{"" if days == 1 else "s"}<span class="sep-dot">·</span>generated {day_text(generated)}, {generated:%H:%M}</p>
</div>
<div class="exports no-print">{"".join(buttons)}</div>
</div>
<nav class="tabs no-print" aria-label="Sections">{tabs}</nav>
</header>
<main>
{banner}{overview(report, ids)}
{sources(report)}
{audience(report)}
{crawlers(report)}
{security(report)}
{delivery(report)}
{notes(report)}
</main>
<footer class="foot"><p>From the CloudFront access logs of {esc(report.site)}.</p></footer>
</div>
</body>
</html>
"""
