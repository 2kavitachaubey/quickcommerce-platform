"""Run a scrape from the command line.

    python -m scrapers.run --all                                  # mock source, all platforms
    python -m scrapers.run --platform zepto --query "amul milk"   # one platform
    python -m scrapers.run --platform blinkit --source live --dry-run --query milk
        (live = real Playwright scraper; --dry-run prints results without saving)
"""
import argparse
import json
import logging
from dataclasses import asdict

from .jobs import DEFAULT_QUERIES, PLATFORMS, get_scraper, refresh_platform


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--platform", choices=PLATFORMS)
    target.add_argument("--all", action="store_true")
    parser.add_argument("--query", action="append", help="repeatable; defaults to a built-in list")
    parser.add_argument("--source", choices=["mock", "live"], default=None)
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--dry-run", action="store_true", help="print scraped products, don't write to DB")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    platforms = PLATFORMS if args.all else [args.platform]
    for platform in platforms:
        if args.dry_run:
            scraper = get_scraper(platform, args.source)
            for q in args.query or DEFAULT_QUERIES:
                for p in scraper.search(q, max_pages=args.pages):
                    print(json.dumps(asdict(p), default=str, ensure_ascii=False))
        else:
            stats = refresh_platform(platform, args.query, args.source, args.pages)
            print(json.dumps(asdict(stats), indent=2))


if __name__ == "__main__":
    main()
