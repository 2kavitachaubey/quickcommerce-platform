"""Scheduled price refresh.

    python -m scrapers.scheduler          # runs forever, one job per platform

Each platform is its own job so a slow or blocked site never delays the others.
max_instances=1 stops overlapping runs; jitter spreads requests out; coalesce
collapses missed runs (e.g. after the laptop slept) into one.

In production this runs as a separate worker process (Render/Railway "worker",
or a cron job / GitHub Actions schedule calling `python -m scrapers.run --all`),
never inside the web server process, so scraping load can't slow the API.
"""
import logging
import os

from apscheduler.schedulers.blocking import BlockingScheduler

from .jobs import PLATFORMS, refresh_platform

INTERVAL_MIN = int(os.getenv("SCRAPE_INTERVAL_MINUTES", "30"))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    scheduler = BlockingScheduler(timezone="Asia/Kolkata")
    for platform in PLATFORMS:
        scheduler.add_job(
            refresh_platform, "interval", args=[platform], id=f"refresh-{platform}",
            minutes=INTERVAL_MIN, jitter=120, max_instances=1, coalesce=True,
            next_run_time=_now(),  # run once immediately, then every INTERVAL_MIN
        )
    logging.getLogger("scrapers").info("Scheduler started: every %d min for %s", INTERVAL_MIN, PLATFORMS)
    scheduler.start()


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


if __name__ == "__main__":
    main()
