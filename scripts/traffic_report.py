#!/usr/bin/env python3
"""Make the traffic report: who visited the site, which bots and scrapers came, and what was probed.

    python3 scripts/traffic_report.py                 # download the last 30 days of logs, then report
    python3 scripts/traffic_report.py --days 7 --open # the last week, opened in the browser
    python3 scripts/traffic_report.py --no-download   # report on the logs already downloaded
    python3 scripts/traffic_report.py --download-only # only download the logs, for a report made later
    python3 scripts/traffic_report.py --demo          # a sample report from generated logs, no AWS needed

The logs come from the private log bucket of the site stack (see infra/cloudfront-access-logs.yaml)
and are kept in reports/logs, in step with the bucket: files the bucket deleted after 30 days are
deleted here too. The report is written to reports/ as an HTML page, a spreadsheet (.xlsx) and a
PDF. Both folders are ignored by git and must stay private: the logs hold full IP addresses.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from datetime import date, datetime, time as day_time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/: build.py and the traffic package

from traffic.classify import classify  # noqa: E402
from traffic.dashboard import render  # noqa: E402
from traffic.logs import read_logs  # noqa: E402
from traffic.pdf import PdfUnavailable, write_pdf  # noqa: E402
from traffic.report import LOCAL, build_report  # noqa: E402
from traffic.sample import write_sample  # noqa: E402
from traffic.workbook import write_workbook  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
RETENTION_DAYS = 30
# Written into the log folder. A folder is only ever synced (which deletes files) when it holds this file or is new.
MARKER = ".traffic-logs"
DEFAULT_SITE = "https://chukwuebukaokafornta.com/"  # when the stack does not say


def fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def stack_outputs(stack: str, region: str) -> dict[str, str]:
    result = subprocess.run(
        ["aws", "cloudformation", "describe-stacks", "--region", region, "--stack-name", stack,
         "--query", "Stacks[0].Outputs", "--output", "json"],
        capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise SystemExit(f"Could not read stack '{stack}' in {region}: {result.stderr.strip() or 'unknown error'}")
    return {item["OutputKey"]: item["OutputValue"] for item in json.loads(result.stdout or "[]") or []}


def prepare_log_folder(folder: Path) -> Path:
    """The local log cache: a new folder, or one this script made earlier (it holds the marker file)."""
    folder = folder.resolve()
    if folder == ROOT or folder in ROOT.parents or folder == Path.home():
        raise SystemExit(f"Refusing to use {folder} for logs: choose a folder of its own, such as reports/logs.")
    if folder.exists():
        if folder.is_symlink() or not folder.is_dir():
            raise SystemExit(f"Refusing to use {folder} for logs: it is not a folder.")
        marker = folder / MARKER
        if any(folder.iterdir()) and not (marker.is_file() and not marker.is_symlink()):
            raise SystemExit(f"Refusing to sync logs into {folder}: it holds other files. Use a new folder.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / MARKER).write_text("Log cache of scripts/traffic_report.py. Files older than 30 days are deleted.\n",
                                 encoding="utf-8")
    return folder


def download(bucket: str, folder: Path, region: str) -> None:
    """Mirror the bucket's logs into folder/AWSLogs; logs the bucket has expired are deleted here too."""
    command = ["aws", "s3", "sync", f"s3://{bucket}/AWSLogs/", str(folder / "AWSLogs"), "--delete",
               "--only-show-errors", "--region", region]
    print(f"Downloading logs from s3://{bucket}/ ...")
    if subprocess.run(command, timeout=1800).returncode != 0:
        raise SystemExit("Downloading the logs failed (see the message above).")


def prune(folder: Path, days: int = RETENTION_DAYS, now: float | None = None) -> int:
    """Delete downloaded log files older than `days`, as the bucket does. Returns how many."""
    folder = Path(folder)
    marker = folder / MARKER
    if not (marker.is_file() and not marker.is_symlink()):
        return 0  # not a log cache made by this script: leave it alone
    cutoff = (now or time.time()) - days * 86400
    removed = 0
    for parent, _, names in os.walk(folder / "AWSLogs", followlinks=False):  # never into linked folders
        for name in names:
            path = Path(parent, name)
            if path.is_file() and not path.is_symlink() and path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
    return removed


def period(days: int, end: date | None = None) -> tuple[date, date, datetime, datetime]:
    """The report's days in Berlin time, and the same period in UTC for reading the logs."""
    end = end or datetime.now(LOCAL).date()
    start = end - timedelta(days=days - 1)
    since = datetime.combine(start, day_time.min, LOCAL).astimezone(timezone.utc)
    until = datetime.combine(end + timedelta(days=1), day_time.min, LOCAL).astimezone(timezone.utc) - timedelta(microseconds=1)
    return start, end, since, until


def make_report(logs: Path, out: Path, *, site: str, days: int, end: date | None = None, sample: bool = False,
                pdf: bool = True, name: str = "traffic-report") -> dict[str, Path]:
    start, end, since, until = period(days, end)
    requests, stats = read_logs(logs, since, until)
    for error in stats.errors:
        print(f"Could not read {error}", file=sys.stderr)
    report = build_report(requests, classify(requests), site=site, start=start, end=end, stats=stats, sample=sample)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{name}-{end.isoformat()}"
    files = {"xlsx": write_workbook(report, out / f"{stem}.xlsx"), "html": out / f"{stem}.html"}
    exports = {"xlsx": files["xlsx"].name, "pdf": f"{stem}.pdf" if pdf else ""}
    files["html"].write_text(render(report, exports), encoding="utf-8")
    if pdf:
        try:
            files["pdf"] = write_pdf(files["html"], out / f"{stem}.pdf", f"Traffic report · {report.site} · {start} to {end}")
        except PdfUnavailable as error:
            print(error, file=sys.stderr)
            files["html"].write_text(render(report, {"xlsx": files["xlsx"].name}), encoding="utf-8")
    def count(n: int, noun: str) -> str:
        return f"{n:,} {noun if n == 1 else noun + 's'}"

    print(f"{count(report.page_views, 'page view')} by people, {count(report.visitors, 'visitor')}, "
          f"{count(report.page_requests - report.totals['people'], 'automated page request')}, "
          f"{count(report.scan_requests, 'vulnerability probe')} ({start} to {end}).")
    if not requests:
        print("No requests in this period. Logs arrive a few minutes after a visit; check that the logging stack "
              "(infra/cloudfront-access-logs.yaml) is deployed.", file=sys.stderr)
    return files


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--days", type=int, default=RETENTION_DAYS, help="days to report on, 1 to 30 (default: 30)")
    parser.add_argument("--logs", type=Path, default=REPORTS / "logs", help="local log folder (default: reports/logs)")
    parser.add_argument("--out", type=Path, default=REPORTS, help="folder for the report (default: reports/)")
    parser.add_argument("--site", default="", help="public address of the site (default: the stack's SiteUrl)")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--no-download", action="store_true", help="use the logs already downloaded")
    source.add_argument("--download-only", action="store_true",
                        help="download the logs and stop; make the report later with --no-download")
    source.add_argument("--demo", action="store_true", help="report on generated sample logs (no AWS needed)")
    parser.add_argument("--no-pdf", action="store_true", help="skip the PDF")
    parser.add_argument("--open", action="store_true", help="open the report in the browser")
    args = parser.parse_args(argv)
    if not 1 <= args.days <= RETENTION_DAYS:
        return fail(f"--days must be between 1 and {RETENTION_DAYS}: the logs are deleted after {RETENTION_DAYS} days.")

    if args.demo:
        with tempfile.TemporaryDirectory() as folder:
            end = datetime.now(LOCAL).date()
            write_sample(Path(folder), end, args.days)
            files = make_report(Path(folder), args.out, site=args.site or DEFAULT_SITE, days=args.days, end=end,
                                sample=True, pdf=not args.no_pdf, name="traffic-report-sample")
    else:
        stack = os.environ.get("STACK_NAME", "cv-site")
        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "eu-central-1"
        site = args.site
        if not args.no_download:
            if not shutil.which("aws"):
                return fail("The AWS CLI v2 is required to download the logs: https://aws.amazon.com/cli/ "
                            "(or use --no-download, or --demo for a sample report).")
            outputs = stack_outputs(stack, region)
            bucket = outputs.get("LogBucketName", "")
            if not bucket:
                return fail(f"Stack '{stack}' has no LogBucketName output yet: update it with "
                            "infra/cloudfront-s3-site.yaml first (see the README). "
                            "To see a sample report now, use --demo.")
            site = site or outputs.get("SiteUrl", "")
            logs = prepare_log_folder(args.logs)
            download(bucket, logs, region)
        else:
            logs = args.logs
            if not logs.is_dir():
                return fail(f"No logs in {logs}: run without --no-download first.")
        removed = prune(logs)
        if removed:
            print(f"Deleted {removed} downloaded log file{'s' if removed != 1 else ''} older than {RETENTION_DAYS} days.")
        if args.download_only:
            print(f"Logs are in {logs}. Make the report with --no-download.")
            return 0
        files = make_report(logs, args.out, site=site or DEFAULT_SITE, days=args.days, pdf=not args.no_pdf)

    for kind in ("html", "xlsx", "pdf"):
        if kind in files:
            print(f"  {kind.upper():4} {files[kind]}")
    if args.open:
        webbrowser.open(files["html"].resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
