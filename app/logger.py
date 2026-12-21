import logging
import json
import sys
import os
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler


logger = logging.getLogger("uptime-monitor")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    formatter = logging.Formatter("%(message)s")

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    log_file = os.getenv("LOG_FILE")

    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=5_000_000,
            backupCount=3,
            encoding="utf-8"
        )

        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)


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