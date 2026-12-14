"""
Logging configuration for the job scraper pipeline.
"""

from datetime import datetime
from functools import wraps
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
from typing import Any, Callable, Optional, TypeVar

from core.helpers import get_data_dir

F = TypeVar("F", bound=Callable[..., Any])


class ColoredFormatter(logging.Formatter):
    """Custom formatter to add colors to log levels for console output."""

    COLORS = {
        "DEBUG": "\033[94m",  # Blue
        "INFO": "\033[92m",  # Green
        "WARNING": "\033[93m",  # Yellow
        "ERROR": "\033[91m",  # Red
        "CRITICAL": "\033[95m",  # Magenta
        "RESET": "\033[0m",
    }

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record with colors based on the log level."""
        levelname = record.levelname
        if levelname in self.COLORS:
            record.levelname = f"{self.COLORS[levelname]}{levelname}{self.COLORS['RESET']}"

        result = super().format(record)
        record.levelname = levelname
        return result


def setup_logging(
    log_level: str = "INFO",
    log_dir: Optional[Path] = None,
    enable_console: bool = True,
    enable_file: bool = True,
    enable_rotation: bool = True,
) -> None:
    """Configure logging for the application."""
    if log_dir is None:
        log_dir = get_data_dir("logs")
    else:
        log_dir = Path(log_dir)

    log_dir.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    for handler in root_logger.handlers[:]:
        if getattr(handler, "_job_scraper_handler", False):
            root_logger.removeHandler(handler)
            handler.close()

    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    if enable_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        setattr(console_handler, "_job_scraper_handler", True)

        console_formatter = ColoredFormatter(
            fmt="%(levelname)-8s | %(name)-25s | %(message)s",
            datefmt="%H:%M:%S",
        )
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)

    if enable_file:
        log_file = log_dir / f"pipeline_{datetime.now().strftime('%Y%m%d')}.log"

        file_handler: logging.FileHandler
        if enable_rotation:
            file_handler = RotatingFileHandler(
                log_file,
                maxBytes=10 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
        else:
            file_handler = logging.FileHandler(
                log_file,
                encoding="utf-8",
            )

        file_handler.setLevel(logging.DEBUG)
        setattr(file_handler, "_job_scraper_handler", True)

        file_formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)-30s | %(funcName)-20s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)

        error_log_file = log_dir / f"errors_{datetime.now().strftime('%Y%m%d')}.log"
        error_handler = RotatingFileHandler(
            error_log_file,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(file_formatter)
        setattr(error_handler, "_job_scraper_handler", True)
        root_logger.addHandler(error_handler)


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance for a module."""
    return logging.getLogger(name)


class LoggerContext:
    """Context manager for temporary log level changes."""

    def __init__(self, logger_name: str, level: str) -> None:
        self.logger = logging.getLogger(logger_name)
        self.original_level = self.logger.level
        self.new_level = getattr(logging, level.upper())

    def __enter__(self) -> logging.Logger:
        self.logger.setLevel(self.new_level)
        return self.logger

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.logger.setLevel(self.original_level)


def log_function_call(func: F) -> F:
    """Decorator to log function calls and errors."""
    logger = get_logger(func.__module__)

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        logger.debug(
            "Calling %s",
            func.__name__,
            extra={
                "function": func.__name__,
                "call_args": str(args)[:100],
                "call_kwargs": str(kwargs)[:100],
            },
        )

        try:
            result = func(*args, **kwargs)
            logger.debug("Completed %s successfully", func.__name__)
            return result
        except Exception as e:
            logger.error(
                "Error in %s: %s",
                func.__name__,
                e,
                exc_info=True,
                extra={"function": func.__name__},
            )
            raise

    return wrapper  # type: ignore[return-value]


def init_logging_from_env() -> None:
    """Initialize logging from environment variables."""
    log_level = os.getenv("JOB_SCRAPER_LOG_LEVEL", "INFO")

    setup_logging(
        log_level=log_level,
        enable_console=True,
        enable_file=True,
        enable_rotation=True,
    )
