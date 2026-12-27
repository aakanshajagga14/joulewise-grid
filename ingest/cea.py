"""Candidate transmission-line observations from CEA's TBCB progress tables.

Read the component rows, not the project (cost) or substation (MVA) rows.
Months describe construction targets, never connectivity or actual completion.
The supported layout has SPV transfer, original and anticipated months in order.
"""

import re
from collections import Counter

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DATE = re.compile(
    r"(?<!\w)(" + "|".join(_MONTHS) + r")[a-z]*\.?\s*[-/' ]\s*((?:20)?\d\d)(?!\d)", re.I
)
_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_VALUE = re.compile(r"(?:" + _NUM + r"|-+|nil|n/?a)(?=\s|$|\|)", re.I)
_LENGTH = re.compile(r"(?:^|[ |])(" + _NUM + r"|[-]+)\s*(?:ckm)?(?:[ |]+-)*[ |]*$", re.I)
_LINE = re.compile(r"\b(?:lines?|lilo|[sdmtq]/c|transmission link|TL)\b", re.I)
_NOT_LINE = re.compile(r"\b(?:bays?|mva|mvar|statcom|spv|reactors?|expansion scheme)\b", re.I)
_AGENCY = re.compile(
    r"(?:^|\s)(?:apra+va(?: energy)?|energy|adani(?: energy)?|torrent|powergrid|pgcil|"
    r"sterlite(?: power)?|megha(?: engg\.?)?|reliance|tata power|resurgent|limited|ltd\.?|"
    r"gr infra|draipl|hgiel|scl|indigrid|techno(?: electric)?)$", re.I
)


def _month(match):
    return "20{}-{:02}".format(match[2][-2:], _MONTHS.index(match[1].lower()) + 1)


def _number(token):
    if not re.fullmatch(_NUM, token):
        return None
    token = token.replace(",", "")
    return float(token) if "." in token else int(token)


def _column_offsets(lines):
    """Learn right-aligned progress columns from repeated complete rows."""
    layouts = Counter()
    for row in lines:
        dates = list(_DATE.finditer(row))
        if len(dates) < 3:
            continue
        tail = row[dates[2].end():]
        if "|" in tail or None in _progress(tail):
            continue
        positions = tuple(m.end() for m in list(re.finditer(r"\S+", tail))[:4])
        if min(b - a for a, b in zip((0,) + positions, positions)) >= 5:
            layouts[positions] += 1
    if layouts:
        offsets, votes = layouts.most_common(1)[0]
        if votes >= 2:
            return offsets
    return None


def _progress(tail, offsets=None):
    """Retain explicit missing cells. Never read percentages as tower counts."""
    if tail.lstrip().startswith("|"):
        cells = tail.split("|")[1:5]
    elif offsets:
        # A wide gap between two values can indicate omitted cells. Only
        # reposition a partial row when each value fits a distinct column.
        sequential = _progress(tail)
        if None not in sequential:
            return sequential
        cells = [""] * 4
        for token in re.finditer(r"\S+", tail):
            if token.end() > offsets[-1] * 1.16 or not _VALUE.fullmatch(token[0]):
                break
            distances = [abs(end - token.end()) for end in offsets]
            j = distances.index(min(distances))
            if distances[j] > max(2, offsets[j] * 0.16) or cells[j]:
                return sequential
            cells[j] = token[0]
    else:
        cells = []
        for _ in range(4):
            tail = tail.lstrip()
            match = _VALUE.match(tail)
            if not match:
                break
            cells.append(match[0])
            tail = tail[match.end():]
    return [_number(value.strip()) for value in cells] + [None] * (4 - len(cells))


def _name(text):
    text = re.sub(r"^\s*(?:\d+[.)]?\s{2,})?", "", text.strip(" |"))
    # Agency can be wrapped over several rows alongside the name.
    if "|" in text:
        fields = [field.strip() for field in text.split("|") if field.strip()]
        if fields and fields[0].isdigit():
            fields.pop(0)
        return fields[0] if fields else ""
    text = _AGENCY.sub("", text).strip()
    if not text:
        return ""
    return re.sub(r"\s+", " ", re.split(r"\s{3,}", text)[0])


def _asset(lines, index, prefix):
    name = _name(prefix)
    name = re.sub(r"^(?:ICTs?|process)\.\s*", "", name, flags=re.I)
    above, below = [], []
    # CEA vertically centres the numerical columns beside a wrapped name.
    # Limit continuations to the first column. Avoid adjoining prose/headers.
    for direction, fragments in ((-1, above), (1, below)):
        # Standard tables are top aligned. Look upwards only when the
        # date-bearing row starts mid-label or has an empty asset cell.
        if direction < 0 and name and not re.match(
            r"^(?:\(|kV\b|lines?\b|[SD]/C\b|at\b|to\b|[-])", name, re.I
        ):
            continue
        for distance in range(1, 4 if direction < 0 else 9):
            i = index + distance * direction
            if not 0 <= i < len(lines):
                break
            line = lines[i]
            if not line.strip() or len(line) - len(line.lstrip()) > 16:
                break
            # Dates inside the far-right remarks column can share a
            # baseline with a continued label. Only stop on a date block.
            dates = list(_DATE.finditer(line))
            if dates and (dates[0].start() < 90 or any(
                not line[a.end():b.start()].strip(" |") for a, b in zip(dates, dates[1:])
            )):
                break
            part = _name(line)
            if not part or _NOT_LINE.search(part) or re.search(
                r"\b(?:project|executing|target|transmission system|scope|remarks|total|page|"
                r"transfer|length|tower|foundation|row|forest|scheme|under phase|progress)\b", part, re.I
            ):
                break
            if not re.search(r"[a-z]", part, re.I):
                break
            if direction > 0 and _LINE.search(name) and re.match(r"^LILO\b", part, re.I):
                break
            fragments.append(part)
    return " ".join(filter(None, [*reversed(above), name, *below]))


def _join_cells(lines):
    """Join isolated numeric runs on both sides of a three-month block."""
    for i, row in enumerate(lines):
        dates = list(_DATE.finditer(row))
        if len(dates) != 3:
            continue
        if i and not row[:dates[0].start()].strip() and not _DATE.search(lines[i - 1]):
            if _LENGTH.search(lines[i - 1]):
                lines[i] = lines[i - 1].rstrip() + " " + row.lstrip()
                lines[i - 1] = ""
        if i + 1 < len(lines) and not row[dates[-1].end():].strip():
            continuation = lines[i + 1].strip()
            if not _DATE.search(continuation) and None not in _progress(continuation):
                lines[i] = lines[i].rstrip() + " " + continuation
                lines[i + 1] = ""


def parse(pages):
    """Yield JSON-ready candidates from (one-based page, layout text) pairs."""
    offsets = None
    for page, text in pages:
        lines = text.translate(str.maketrans("–—−\u00a0", "--- ")).expandtabs().splitlines()
        _join_cells(lines)
        offsets = _column_offsets(lines) or offsets
        for i, row in enumerate(lines):
            dates = list(_DATE.finditer(row))
            if len(dates) < 2:
                continue
            group = [dates[0]]
            for date in dates[1:]:
                if row[group[-1].end():date.start()].strip(" |"):
                    break
                group.append(date)
            if len(group) not in (2, 3):
                continue
            prefix = row[:group[0].start()]
            length_match = _LENGTH.search(prefix)
            left = prefix[:length_match.start()] if length_match else prefix
            asset = _asset(lines, i, left)
            total, foundations, erected, stringing = _progress(row[group[-1].end():], offsets)
            if not asset or _NOT_LINE.search(asset) or not _LINE.search(asset):
                continue
            # A scheme cost followed by a solitary 0.00 in the stringing
            # column is common on summary rows, including schemes named for lines.
            if not total and foundations is None and erected is None:
                continue
            length = _number(length_match[1]) if length_match else None
            review = []
            if len(group) != 3:
                review.append("Two dates only. Verify original and anticipated columns.")
            if not length or None in (total, foundations, erected, stringing):
                review.append("Incomplete length or construction figures. Check column alignment.")
            if any(isinstance(n, float) for n in (total, foundations, erected)):
                review.append("Non-integer tower count. Check for shifted columns.")
            if total == 0 or any(a < b for a, b in (
                (total, foundations), (foundations, erected), (total, erected)
            ) if a is not None and b is not None):
                review.append("Tower counts are inconsistent.")
            if length is not None and stringing is not None and stringing > length:
                review.append("Stringing exceeds published length. Check rounding or revised scope.")
            if len(group) == 3 and _month(group[0]) > _month(group[1]):
                review.append("SPV transfer occurs after original target.")
            yield {
                "page": int(page), "asset": asset, "original_month": _month(group[-2]),
                "target_month": _month(group[-1]), "length_ckm": length, "towers_total": total,
                "foundations": foundations, "towers_erected": erected,
                "stringing_ckm": stringing, "review": review,
            }
