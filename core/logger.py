import logging
import os
from datetime import datetime


def setup_logger():
    """
    Sets up the bot's logging system.

    Logs go to two places simultaneously:
      1. Terminal (so you see it while running)
      2. logs/copybot_YYYY-MM-DD.log (permanent record)

    Log file rotates daily — one file per day.
    """

    # Create logs directory if it doesn't exist
    os.makedirs("logs", exist_ok=True)

    # Log filename includes date for easy navigation
    log_filename = f"logs/copybot_{datetime.now().strftime('%Y-%m-%d')}.log"

    # Create logger
    logger = logging.getLogger("copybot")
    logger.setLevel(logging.DEBUG)

    # Prevent duplicate handlers if called multiple times
    if logger.handlers:
        return logger

    # ---------- File handler (saves everything) ----------
    file_handler = logging.FileHandler(log_filename, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    ))

    # ---------- Terminal handler (INFO and above only) ----------
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(
        '%(message)s'   # terminal stays clean — no timestamps cluttering output
    ))

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    logger.info(f"Logger started — writing to {log_filename}")
    return logger


# Global logger instance — import this anywhere in the bot
log = setup_logger()
