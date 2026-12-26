"""Keep the free Render server awake while people are likely to visit.

Render puts a free server to sleep after 15 minutes without a request, and the next
visitor waits about a minute. So on weekdays the server asks for its own public address
every 10 minutes. A GitHub workflow wakes it in the morning.
"""

import asyncio
import logging
import os
from datetime import datetime, timezone
from urllib.request import urlopen

logger = logging.getLogger(__name__)

EVERY_SECONDS = 10 * 60
# 7 AM to 6 PM in Texas, one hour later in summer. At most 253 hours in a month, out of
# the 750 free ones that all services in the Render workspace share.
START_HOUR_UTC = 13


def is_visiting_time(now: datetime) -> bool:
    return now.weekday() < 5 and now.hour >= START_HOUR_UTC


def visit(url: str) -> None:
    with urlopen(url, timeout=60) as response:
        response.read()


async def keep_awake() -> None:
    # Render sets this. It is missing on a laptop and in tests, so nothing runs there.
    address = os.environ.get("RENDER_EXTERNAL_URL")
    if not address:
        return
    while True:
        await asyncio.sleep(EVERY_SECONDS)
        if not is_visiting_time(datetime.now(timezone.utc)):
            continue
        try:
            await asyncio.to_thread(visit, f"{address}/health")
        except Exception as e:
            logger.warning("keep-awake visit failed: %s", type(e).__name__)
