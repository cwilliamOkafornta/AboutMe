"""Read CloudFront standard logs (v2): one JSON object per line, files optionally gzip-compressed.

The fields are those configured in infra/cloudfront-access-logs.yaml. Unknown or missing fields
are tolerated, so a log written with fewer fields still reads.
"""

from __future__ import annotations

import gzip
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

MAX_TEXT = 400          # longest user agent, path or referrer kept
MAX_LINE = 32_000       # longer lines are not CloudFront records
# Control characters and the Unicode characters that reorder or hide text (used to disguise
# strings in reports and terminals). Log values come from anyone on the internet.
UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f؜​-‏ -‮⁠-⁩﻿]")


@dataclass(slots=True)
class Request:
    time: datetime          # UTC
    ip: str
    country: str
    asn: int
    method: str
    host: str
    path: str
    status: int
    content_type: str
    size: int
    seconds: float
    edge_result: str
    referrer: str
    user_agent: str


@dataclass
class ReadStats:
    files: int = 0
    lines: int = 0
    skipped: int = 0
    outside: int = 0
    first: datetime | None = None
    last: datetime | None = None
    errors: list[str] = field(default_factory=list)


def clean(value, decode: bool = False) -> str:
    """A log value as safe, bounded text ("-" and missing values become "")."""
    if value is None:
        return ""
    text = str(value)
    if text == "-":
        return ""
    if decode and "%" in text:
        text = unquote(text)  # CloudFront percent-encodes spaces and some symbols in these fields
    return UNSAFE.sub("", text)[:MAX_TEXT].strip()


def _int(value) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return 0


def _float(value) -> float:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return 0.0
    return number if 0 <= number < 1e6 else 0.0


def parse_record(record: dict) -> Request | None:
    """One log record as a Request, or None if it has no valid time."""
    try:
        time = datetime.strptime(f"{record.get('date', '')} {record.get('time', '')}", "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None
    path = clean(record.get("cs-uri-stem")).split("?", 1)[0] or "/"  # the stem never holds a query; be safe
    return Request(
        time=time.replace(tzinfo=timezone.utc),
        ip=clean(record.get("c-ip"))[:45],
        country=clean(record.get("c-country")).upper()[:2],
        asn=_int(record.get("asn")),
        method=clean(record.get("cs-method")).upper()[:10] or "GET",
        host=clean(record.get("x-host-header")).lower()[:253],
        path=path if path.startswith("/") else "/" + path,
        status=_int(record.get("sc-status")),
        content_type=clean(record.get("sc-content-type")).lower()[:100],
        size=max(_int(record.get("sc-bytes")), 0),
        seconds=_float(record.get("time-taken")),
        edge_result=clean(record.get("x-edge-result-type"))[:40],
        referrer=clean(record.get("cs(Referer)"), decode=True),
        user_agent=clean(record.get("cs(User-Agent)"), decode=True),
    )


def _open(path: Path):
    with path.open("rb") as handle:
        gzipped = handle.read(2) == b"\x1f\x8b"
    if gzipped:
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return path.open("r", encoding="utf-8", errors="replace")


def log_files(folder: Path) -> list[Path]:
    """Every regular file below `folder`, without following links out of it."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    files = []
    for parent, folders, names in os.walk(folder, followlinks=False):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in names:
            path = Path(parent, name)
            if not name.startswith(".") and path.is_file() and not path.is_symlink():
                files.append(path)
    return sorted(files)


def read_logs(folder: Path, since: datetime | None = None, until: datetime | None = None) -> tuple[list[Request], ReadStats]:
    """All requests logged in `folder` between `since` and `until` (UTC), oldest first."""
    stats = ReadStats()
    requests: list[Request] = []
    for path in log_files(folder):
        stats.files += 1
        try:
            with _open(path) as handle:
                for line in handle:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    stats.lines += 1
                    try:
                        record = json.loads(line) if len(line) <= MAX_LINE else None
                    except ValueError:
                        record = None
                    request = parse_record(record) if isinstance(record, dict) else None
                    if request is None:
                        stats.skipped += 1
                        continue
                    if (since and request.time < since) or (until and request.time > until):
                        stats.outside += 1
                        continue
                    requests.append(request)
        except (OSError, EOFError, gzip.BadGzipFile) as error:
            stats.errors.append(f"{path.name}: {error}")
    requests.sort(key=lambda r: r.time)
    if requests:
        stats.first, stats.last = requests[0].time, requests[-1].time
    return requests, stats
