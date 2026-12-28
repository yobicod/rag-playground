"""Emit fixed-shape, content-free operational records."""

import json
import logging
from contextlib import contextmanager
from time import perf_counter

logger = logging.getLogger("uvicorn.error")


def record(name, **measurements):
    logger.info(json.dumps({"event": name, **measurements}, separators=(",", ":")))


@contextmanager
def measure(name):
    start = perf_counter()
    outcome = "ok"
    try:
        yield
    except BaseException:
        outcome = "interrupted"
        raise
    finally:
        record(name, outcome=outcome, duration_ms=round((perf_counter() - start) * 1000, 2))
