import logging
import json
import sys
from datetime import datetime, timezone


logger = logging.getLogger("uptime-monitor")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)


def log_check(result):
    if result.get("error"):
        level = logging.ERROR
        message = "Website connection failed"

    elif result["status"] == "DOWN":
        level = logging.WARNING
        message = "Website returned an HTTP error"

    elif result["response_time_ms"] > 1000:
        level = logging.WARNING
        message = "Slow website response"

    else:
        level = logging.INFO
        message = "Website is operational"

    log_data = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": logging.getLevelName(level),
        "service": "uptime-monitor",
        "message": message,
        "url": result["url"],
        "status": result["status"],
        "status_code": result["status_code"],
        "response_time_ms": result["response_time_ms"],
        "error": result.get("error")
    }

    logger.log(level, json.dumps(log_data))