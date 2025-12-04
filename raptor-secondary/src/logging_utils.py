import json
import logging
from pathlib import Path
from typing import Any, Dict

LOG_FILE = Path(__file__).resolve().parents[1] / "logs" / "log_post.txt"
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base: Dict[str, Any] = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "extra_fields"):
            base.update(record.extra_fields)
        return json.dumps(base)


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    return logger


def log_structured(logger: logging.Logger, level: str, message: str, **kwargs):
    extra = {"extra_fields": kwargs}
    if level.lower() == "info":
        logger.info(message, extra=extra)
    elif level.lower() == "warning":
        logger.warning(message, extra=extra)
    elif level.lower() == "error":
        logger.error(message, extra=extra)
    else:
        logger.debug(message, extra=extra)
