import json
import logging

logger = logging.getLogger(__name__)


def write_tick_entry(path: str, entry: dict) -> None:
    """Append a single JSONL entry to the tick log file."""
    line = json.dumps(entry, default=str)
    try:
        with open(path, "a") as f:
            f.write(line + "\n")
    except OSError as e:
        logger.error("[tick_log] Failed to write to %s: %s", path, e)
