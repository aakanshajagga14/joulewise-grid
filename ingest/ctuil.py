"""Candidate extraction for CTUIL Western Region JCC connectivity tables.

Parse the table's operationalization column, never a nearby generation schedule,
bay completion, letter date or contractual start date. Only structured fields
leave this module. Review the source page before adding any row to a ledger.
"""
import re
from datetime import date

# A short vocabulary avoids exporting arbitrary names or contact details.
_STATIONS = {
    r"\bkhavda[ -]+iii\b|\bkps[ -]?3\b": "Khavda-III",
    r"\bkhavda[ -]+ii\b|\bkps[ -]?2\b": "Khavda-II",
    r"\bkhavda[ -]+i\b|\bkps[ -]?1\b": "Khavda-I",
    r"\bjam[ -]+khambh?ali[yi]a\b": "Jam Khambhaliya",
    r"\bbhuj[ -]+ii\b": "Bhuj-II",
    r"\bkallam\b": "Kallam",
    r"\brajgarh\b": "Rajgarh",
    r"\bpachora\b": "Pachora",
}
_SERIAL = re.compile(r"^\s{0,14}\d{1,3}[.)](?:\s+|$)")
_HEAD = re.compile(r"\b(?:connectivity|appl(?:ication)?|operationali[zs]ation)\b", re.I)
_ID = r"(?<!\d)([0-9]{9,10})(?!\d)"
_PROJECTION = re.compile(r"\b(?:likely|revised|anticipated|tentative|expected|proposed)\s*$", re.I)
_LABEL = re.compile(
    r"^(?:connectivity\s*(?:appl(?:ication)?\.?)?|appl(?:ication)?\.?)"
    r"\s*(?:no\.?|number|id)?\s*[:#( -]*" + _ID, re.I)
_MW = r"([0-9]{1,5})\s*MW\b"
_PAIR = re.compile(_ID + r"\s*[(:;-]\s*" + _MW + r"(?!\s*\+)", re.I)
_AMOUNT = re.compile(r"(?<![\d.,+])" + _MW, re.I)
_DATE = r"(\d{1,2})[./-](\d{1,2})[./-](20\d{2})(?!\d)"
_MARKER = re.compile(r"^(?:(likely)\s+)?operationali[zs]ation\s+date\s*[: -]*", re.I)
_ENTRY = re.compile(r"(?:" + _MW + r"\s*[: -]+)?" + _DATE, re.I)


def _rows(pages):
    """Use the leftmost serial number to join a split row over a page break."""
    row, previous = [], None
    for page, text in pages:
        if previous is not None and page != previous + 1 and row:
            yield row
            row = []
        previous = page
        for line in text.expandtabs().splitlines():
            line = line.replace("\xa0", " ").replace("–", "-").replace("—", "-")
            if not line.strip() or re.search(r"^\s*(?:minutes of |page \d+ of )", line, re.I):
                continue
            if _SERIAL.match(line) and row:
                yield row
                row = []
            row.append((page, line.rstrip()))
    if row:
        yield row


def _windows(row):
    """Follow wrapped labels down the same column, stopping at a clear gutter."""
    for i, (page, line) in enumerate(row):
        for match in _HEAD.finditer(line):
            start = match.start()
            parts = []
            column = start
            if match[0].lower().startswith("operational"):
                # The qualifier can wrap above the date label in a narrow cell.
                prefix = _PROJECTION.search(line[:start])
                previous = row[i-1][1] if i else ""
                if prefix:
                    column = prefix.start()
                if prefix or _PROJECTION.match(
                        re.split(r"\s{3,}", previous[max(0, start-2):].strip(), maxsplit=1)[0]):
                    parts.append("Likely")
            for offset, (_, other) in enumerate(row[i:i + 10]):
                left = max(0, column - 2)
                # Ignore columns that contain a word straddling this one.
                if offset and left and other[left-1:left].strip() and other[left:left+1].strip():
                    continue
                segment = other[left:] if offset else other[start:]
                if offset and len(segment) - len(segment.lstrip()) > 5:
                    continue
                fragment = re.split(r"\s{3,}", segment.strip(), maxsplit=1)[0]
                if fragment:
                    parts.append(fragment)
            yield page, " ".join(" ".join(parts).split())


def _events(windows):
    # Keep one observation even if a row repeats the milestone.
    hits = {}
    for page, window in windows:
        label = _MARKER.match(window)
        if not label:
            continue
        rest = window[label.end():]
        while True:
            match = _ENTRY.match(rest)
            if not match:
                break
            mw, day, month, year = match.groups()
            try:
                event_date = date(int(year), int(month), int(day)).isoformat()
            except ValueError:
                break
            if re.match(r"\s*\(?(?:interim|tentative)", rest[match.end():], re.I):
                break
            key = (int(mw) if mw else None, event_date)
            if label[1]:
                hits[key] = (page, "schedule")
            elif key not in hits:
                hits[key] = (page, "effective")
            if not mw:
                break
            rest = rest[match.end():].lstrip(" ,;")
    return hits


def _applications(windows):
    """Accept only labelled application IDs and explicitly paired tranches."""
    ids = {}
    for _, window in windows:
        first = _LABEL.match(window)
        if not first:
            continue
        ids.setdefault(first[1], set())
        for app, mw in _PAIR.findall(window[first.start(1):]):
            ids.setdefault(app, set()).add(int(mw))
    return ids


def _band(row, start, end=None):
    return " ".join(" ".join(line[start:end] for _, line in row).split())


def _columns(row):
    """Reassemble the centred ID and MW cells of a wide WR table.

    The operationalization field anchors the column widths. The grantee
    column identifies the application, while the prose to its right often
    mentions unrelated applicants whose transmission lines are shared.
    """
    anchors = [m.start() for _, line in row
               for m in re.finditer(r"\boperationali[zs]", line, re.I)]
    if not anchors or min(anchors) < 110 or not _SERIAL.match(row[0][1]):
        return None
    anchor = min(anchors)
    id_end, mw_end = round(anchor * .21), round(anchor * .35)
    identity = _band(row, 0, id_end)
    capacity = _band(row, id_end, mw_end)
    # Require an application number in the actual grantee column.
    first = re.search(_ID, identity)
    if not first or not (re.search(r"connectivity|appl", identity, re.I) or _PAIR.search(identity)):
        return None
    windows = [(row[0][0], "Connectivity: " + identity[first.start():])]
    column = []
    for page, line in row:
        cell = line[anchor-5:anchor+23].strip()
        if cell:
            column.append((page, cell))
    for i, (page, cell) in enumerate(column):
        match = re.search(r"\boperationali[zs]", cell, re.I)
        if not match:
            continue
        before = (column[i-1][1] if i else "") + " " + cell[:match.start()]
        qualifier = "Likely " if _PROJECTION.search(before) else ""
        tail = " ".join(part for _, part in column[i+1:i+12])
        # Cell widths in the 50th WR minutes split the label after '...tio'.
        text = re.sub(r"^operationali[zs]\s*atio\s*n\b", "Operationalization",
                      cell[match.start():] + " " + tail, flags=re.I)
        windows.append((page, qualifier + text))
    connection_line = _band(row, round(anchor * .52), round(anchor * .735)).lower()
    remarks = _band(row, anchor + 23)
    return windows, identity, capacity, connection_line, remarks


def parse(pages):
    """Yield structured candidates from (1-based PDF page number, layout text)."""
    for row in _rows(pages):
        body = " ".join(line for _, line in row).lower()
        fields = _columns(row)
        if fields:
            windows, identity, capacity, connection_line, remarks = fields
        else:
            windows, identity, capacity = list(_windows(row)), body, body
            connection_line = body
        apps = _applications(windows)
        if not apps:
            continue
        stations = {name for pat, name in _STATIONS.items() if re.search(pat, connection_line)}
        if not stations:
            stations = {name for pat, name in _STATIONS.items() if re.search(pat, body)}
        # Prefer a unique spelled-out station to abbreviations in line names.
        if len(stations) > 1:
            named = {name for pat, name in _STATIONS.items() if re.search(pat.split("|")[0], body)}
            if len(named) == 1:
                stations = named
        station = next(iter(stations)) if len(stations) == 1 else None
        amounts = {int(n) for n in _AMOUNT.findall(capacity)}
        if re.search(r"\d+[.,]\d+\s*mw\b", capacity, re.I):
            amounts.clear()  # Decimal or grouped values need manual parsing.
        if "connectivity" not in body or re.search(r"\b(?:mobile|phone|email|tel)\b|@", body):
            continue
        # Unlabelled phone numbers, additional references and other application
        # IDs must never be interpreted as the primary grantee by proximity.
        numbers = set(re.findall(_ID, identity))
        if numbers - apps.keys() or any(len(app) == 10 and app[0] in "6789" for app in apps):
            continue
        events = _events(windows)
        for (mw, event_date), (page, kind) in events.items():
            review = []
            if fields and kind == "effective":
                # A bare date without a matching effectiveness letter can be a
                # future target where the table author omitted the qualifier.
                stamp = date.fromisoformat(event_date).strftime("%d.%m.%Y")
                if not re.search(r"w\.e\.f\.?\s*" + re.escape(stamp), remarks, re.I):
                    continue
            if mw is None:
                if len(apps) != 1:
                    continue
                choices = next(iter(apps.values())) or amounts
                if len(choices) == 1:
                    mw = next(iter(choices))
                else:
                    review.append("Check capacity block")
            matches = [app for app, sizes in apps.items() if mw in sizes]
            if not matches and len(apps) == 1 and not next(iter(apps.values())):
                matches = list(apps)
                if mw is not None and len(amounts) > 1:
                    review.append("Check tranche assignment")
            if len(matches) != 1 or mw == 0:
                continue
            if station is None:
                review.append("Check pooling station")
            if row[0][0] != row[-1][0]:
                review.append("Check page continuation")
            if sum(size == mw or size is None for size, _ in events) > 1:
                review.append("Check multiple dates for capacity")
            yield dict(page=page, application_id=matches[0], mw=mw,
                       station=station, kind=kind, event_date=event_date, review=review)
