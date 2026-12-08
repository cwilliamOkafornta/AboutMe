"""Traffic report for the CV site, built from CloudFront access logs.

logs      reads the JSON log files that CloudFront delivers to the log bucket
classify  tells people, search engines, AI crawlers, other bots, scrapers and scans apart
report    turns classified requests into the figures of the report
html      renders the report as one self-contained HTML page (no scripts, strict CSP)
xlsx      writes the same figures as an Excel workbook (standard library only)
pdf       prints the HTML page to PDF with headless Chromium
sample    generates realistic sample logs (documentation IP ranges only) for previews and tests

Log entries come from anyone on the internet, so every value is treated as untrusted text:
control and direction-changing characters are removed, lengths are capped, the HTML escapes
everything and runs no scripts, and the spreadsheet stores text as text, never as formulas.
"""
