"""Source-specific, append-only capture with separate review and benchmark layers."""
import calendar
import hashlib
import io
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import cea, ctuil
from .sources import INDEX, validate

LIMIT = 64 * 1024 * 1024
SCHEMA = 1


class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, feed):
        self.feed = feed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers,
                                        validate(self.feed, newurl))


def check_pdf(data):
    if len(data) > LIMIT or not data.startswith(b"%PDF-"):
        raise ValueError("Expected PDF of at most 64 MiB")
    return data


def download(source):
    url = validate(source.feed, source.url)
    opener = urllib.request.build_opener(OfficialRedirect(source.feed))
    request = urllib.request.Request(url, headers={
        "User-Agent": "joulewise-grid/0.2 (+https://github.com/aakanshajagga14/joulewise-grid)",
        "Accept": "application/pdf",
    })
    for attempt in range(3):
        try:
            with opener.open(request, timeout=60) as response:
                validate(source.feed, response.geturl())
                return check_pdf(response.read(LIMIT + 1))
        except urllib.error.HTTPError as exc:
            if exc.code not in {408, 429, 500, 502, 503, 504} or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        time.sleep(2 ** (attempt + 1))


def extract(data):
    import pypdf
    reader = pypdf.PdfReader(io.BytesIO(data))
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 1200:
        raise ValueError("Unsupported PDF protection or page count")
    pages = [(n, page.extract_text(extraction_mode="layout",
                                   layout_mode_space_vertically=False))
             for n, page in enumerate(reader.pages, 1)]
    return pypdf.__version__, pages


def verify_edition(source, pages):
    intro = " ".join(" ".join(t for _, t in pages[:30]).lower().split())
    if source.feed == "ctuil":
        number = int(source.edition.split("-")[1])
        group = next(iter(re.finditer(
            r"minutes of (?:meeting of )?(\d+)(?:st|nd|rd|th) (?:jcc|joint co[- ]?ordination committee)"
            r".{0,230}?\b(?:wr|western region)\b", intro)), None)
        ok = group and int(group[1]) == number
    else:
        year, month = map(int, source.edition.split("-"))
        cover = " ".join(pages[0][1].lower().split())
        ok = ("under construction" in cover and "competitive bidding" in cover
              and re.search(calendar.month_name[month][:3].lower() + r"[a-z]*[\s,.-]+" + str(year), cover))
    if not ok:
        raise ValueError("Document heading does not confirm the requested edition")


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
        try:
            fp.write(content)
            fp.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def ingest(source, root, offline=None):
    """Preserve source revisions, publish a new pointer only after successful parsing."""
    validate(source.feed, source.url)
    observed = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if offline is None:
        data = download(source)
    else:
        with (Path(offline) / (source.label + ".pdf")).open("rb") as f:
            data = check_pdf(f.read(LIMIT + 1))
    sha = hashlib.sha256(data).hexdigest()
    archive = root / "raw" / (sha + ".pdf")
    if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest() != sha:
        atomic_write(archive, data)
    version, pages = extract(data)
    verify_edition(source, pages)
    parser = ctuil if source.feed == "ctuil" else cea
    unique = {}
    for row in parser.parse(pages):
        if source.feed == "cea" and ("@" in row["asset"] or re.search(r"\b\d{9,}\b", row["asset"])):
            continue
        # CEA issues different download UUIDs for the same PDF. Keep the
        # retrieved URL in the manifest and use stable citations in the rows.
        citation = INDEX["cea"] if source.feed == "cea" else source.url + "#page=" + str(row["page"])
        row.update(source=citation, document_sha256=sha,
                   feed=source.feed, edition=source.edition, schema=SCHEMA)
        unique.setdefault(encoded(row), row)
    if not unique:
        raise ValueError("Zero candidates. Inspect source format before accepting this edition")
    records = b"".join(unique)
    result_sha = hashlib.sha256(records).hexdigest()
    path = root / "records" / source.label / sha / (result_sha + ".jsonl")
    if not path.exists() or path.read_bytes() != records:
        atomic_write(path, records)
    index = root / "history" / source.label / (sha + ".json")
    meta = {
        "feed": source.feed, "edition": source.edition, "url": source.url,
        "first_seen_utc": observed, "input": "offline" if offline else "download",
        "bytes": len(data), "sha256": sha, "pages": len(pages), "rows": len(unique),
        "flagged": sum(bool(r["review"]) for r in unique.values()), "schema": SCHEMA,
        "records": path.relative_to(root).as_posix(), "pypdf": version,
    }
    if index.exists():
        meta["first_seen_utc"] = json.loads(index.read_text(encoding="utf-8"))["first_seen_utc"]
    atomic_write(index, encoded(meta))
    atomic_write(root / "reports" / (source.label + ".json"), encoded(meta))
    return meta
