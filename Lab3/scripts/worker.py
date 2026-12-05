"""Background processing: aggregates, rules and inspection tasks for all farms.

Usage::

    python -m scripts.worker          # repeat every VCMS_PROCESSING_INTERVAL_MIN minutes
    python -m scripts.worker --once   # one pass, e.g. from cron or for a demonstration

The worker is a separate process, so a slow calculation never delays API
responses, and several API replicas never run the same job twice.
"""

import argparse
import logging
import signal
import threading
from collections.abc import Sequence
from types import FrameType

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.security import utc_now
from app.db.session import SessionLocal
from app.services.processing_service import FarmProcessingReport, ProcessingService

logger = logging.getLogger("worker")
SECONDS_PER_MINUTE = 60


def run_once() -> list[FarmProcessingReport]:
    """Process every farm once and log a short line per farm."""
    with SessionLocal() as db:
        reports = ProcessingService(db).run_all(utc_now())
    for report in reports:
        logger.info(
            "farm %s: %d aggregates, %d new events, %d new tasks%s",
            report.farm_id,
            report.aggregate_rows,
            report.events_created,
            report.tasks_created,
            " (failed)" if report.failed else "",
        )
    return reports


def run_forever(stop: threading.Event, interval_s: float) -> None:
    """Repeat until ``stop`` is set; waiting on the event lets a stop signal end the pause."""
    while not stop.is_set():
        try:
            run_once()
        except SQLAlchemyError:
            # E.g. the database is restarting or not migrated yet; try again next time.
            logger.exception("Processing pass failed")
        stop.wait(interval_s)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--once", action="store_true", help="process all farms once and exit")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    if args.once:
        run_once()
        return

    stop = threading.Event()

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        logger.info("Signal %d received, finishing the current pass", signum)
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    run_forever(stop, get_settings().processing_interval_min * SECONDS_PER_MINUTE)


if __name__ == "__main__":
    main()
