"""Small, dependency-free daily scheduler for the 08:00 Vietnam SLA digest."""

import asyncio
import logging
from datetime import datetime, time, timedelta
from typing import Callable
from zoneinfo import ZoneInfo


logger = logging.getLogger(__name__)
VIETNAM_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DAILY_DISPATCH_TIME = time(hour=8, minute=0)


def seconds_until_next_0800(now: datetime | None = None) -> float:
    current = now or datetime.now(VIETNAM_TIMEZONE)
    if current.tzinfo is None:
        raise ValueError("Scheduler time must include a timezone.")
    current = current.astimezone(VIETNAM_TIMEZONE)
    next_run = current.replace(
        hour=DAILY_DISPATCH_TIME.hour,
        minute=DAILY_DISPATCH_TIME.minute,
        second=0,
        microsecond=0,
    )
    if next_run < current:
        next_run += timedelta(days=1)
    return max(0.0, (next_run - current).total_seconds())


async def run_daily_0800_scheduler(
    dispatch: Callable[[], None],
    *,
    sleep=asyncio.sleep,
) -> None:
    while True:
        await sleep(seconds_until_next_0800())
        try:
            await asyncio.to_thread(dispatch)
        except Exception:
            logger.exception("Daily 08:00 SLA email dispatch failed.")
