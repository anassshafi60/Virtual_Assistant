import logging

from jarvis.core.paths import app_base_dir

LOGS_DIR = app_base_dir() / "logs"


def setup_logger(name: str = "jarvis") -> logging.Logger:
    """Return a logger that writes INFO+ messages to logs/jarvis.log.

    Idempotent: the same named logger is returned on repeated calls, and
    handlers are only installed once so messages are never duplicated.

    Args:
        name: Logger name; defaults to "jarvis".
    Returns:
        A configured Logger writing to <app_base_dir>/logs/jarvis.log.
    """
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(LOGS_DIR / "jarvis.log", encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    logger.addHandler(handler)
    return logger