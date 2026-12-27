"""Import CTUIL Western Region minutes and CEA TBCB construction reports."""
import argparse
import logging
import sys
from pathlib import Path

from .pipeline import ingest
from .sources import PINNED, discover


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--feed", choices=["ctuil", "cea", "both"], default="both")
    cli.add_argument("--out", type=Path, default=Path(".grid-data"))
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--latest", action="store_true", help="Find current reports via Chromium")
    mode.add_argument("--offline", type=Path, metavar="DIR", help="Read pinned PDFs from DIR")
    args = cli.parse_args(argv)
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    failed = False
    for feed in PINNED if args.feed == "both" else [args.feed]:
        try:
            source = discover(feed) if args.latest else PINNED[feed]
            print(f"{source.label} | {source.url}", flush=True)
            meta = ingest(source, args.out, args.offline)
            print("{pages} pages | {rows} candidates | {flagged} flagged | {records}".format(**meta))
        except Exception as exc:
            # Isolate a site outage. Avoid emitting arbitrary PDF text in hosted logs.
            failed = True
            msg = str(exc).splitlines()[0][:220] if str(exc) else "Import failed"
            print(f"{feed}: {type(exc).__name__}: {msg}", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
