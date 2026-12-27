"""Discover each authority's most recent supported document on its public index."""
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote, unquote, urljoin, urlsplit

CTUIL = "https://www.ctuil.in/ists-joint-coordination-meeting"
CEA = ("https://cea.nic.in/reports/dashboardView?headingId=107&lang=en"
       "&subHeadingId=1003&subSubHeadingId=10053&title=Transmission+Schemes")
INDEX = {"ctuil": CTUIL, "cea": CEA}
MINUTES = "/uploads/ists_joint_coordination_meetings/minutes/"
REPORTS = "/api/dashboardReports/download-pdf/en/"


@dataclass(frozen=True)
class Source:
    feed: str
    edition: str
    url: str

    @property
    def label(self):
        return self.feed + "-" + self.edition


def validate(feed, url):
    parts = urlsplit(url)
    host = "ctuil.in" if feed == "ctuil" else "cea.nic.in"
    if parts.scheme != "https" or parts.netloc not in (host, "www." + host):
        raise ValueError("Unexpected report host or protocol")
    path = unquote(parts.path)
    if parts.query or parts.fragment or ".." in path or "\\" in path:
        raise ValueError("Unexpected report path")
    if feed == "ctuil":
        ok = re.fullmatch(MINUTES + r"[^/\r\n]+\.pdf", path, re.I)
    else:
        ok = re.fullmatch(r"/api/dashboardReports/(?:download|view)-pdf/en/[a-f0-9-]{36}", path, re.I)
    if not ok:
        raise ValueError("Unexpected report URL")
    return quote(url, safe=":/%()_-")


# This small pinned pair is for repeatable smoke tests and offline import.
PINNED = {
    "ctuil": Source("ctuil", "wr-50", "https://www.ctuil.in" + MINUTES +
                    "177078949838MoM_50th%20JCC_WR.pdf"),
    "cea": Source("cea", "2026-11", "https://cea.nic.in" + REPORTS +
                  "f7e477ba-9327-42a9-a4ac-9c74a1aa3f80"),
}


def choose(feed, rows):
    """Select by meeting number or month, independent of row order."""
    options = {}
    for text, links in rows:
        text = " ".join(text.lower().split())
        if feed == "ctuil":
            match = re.search(r"\b(\d+)(?:st|nd|rd|th)\s+meeting\b", text)
            if not match:
                continue
            rank = int(match[1])
            edition = f"wr-{rank}"
        else:
            if "tariff based competitive bidding" not in text or "under construction" not in text:
                continue
            match = re.search(r"\b([a-z]{3}-20\d\d|20\d\d-\d\d)\b", text)
            if not match:
                continue
            fmt = "%Y-%m" if match[1][0].isdigit() else "%b-%Y"
            rank = edition = datetime.strptime(match[1], fmt).strftime("%Y-%m")
        for href in links:
            if feed == "ctuil":
                if MINUTES not in href:
                    continue
            elif REPORTS not in href:
                continue
            url = validate(feed, urljoin(INDEX[feed], href))
            options[rank] = Source(feed, edition, url)
            break
    if not options:
        raise ValueError(f"{feed}: no matching published reports on index")
    return options[max(options)]


def discover(feed):
    """Both sites use dynamic tables. Read only visible, public report links."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as engine:
        browser = engine.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(45000)
            page.goto(INDEX[feed], wait_until="domcontentloaded")
            if feed == "ctuil":
                page.get_by_role("link", name="Western Region JCC", exact=True).click()
                # The previously selected Project Review tab has a different header.
                table = page.locator("table:visible").filter(has_text="Notice").filter(
                    has_text=re.compile(r"\d+(?:st|nd|rd|th)\s+Meeting", re.I))
                table.locator('a[href*="/minutes/"]:visible').first.wait_for()
            else:
                table = page.locator("table:visible").filter(has_text="Tariff Based Competitive Bidding")
                table.locator('a[href*="/download-pdf/en/"]:visible').first.wait_for()
            rows = table.locator("tr:visible").evaluate_all(
                """rows => rows.map(r => [r.innerText,
                    Array.from(r.querySelectorAll('a[href]'), a => a.href)])""")
            return choose(feed, rows)
        finally:
            browser.close()
