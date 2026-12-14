"""
Helper utilities used across the pipeline.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from pathvalidate import sanitize_filename
from slugify import slugify


def get_project_root() -> Path:
    """Get the project root directory."""
    return Path(__file__).parent.parent


def get_data_dir(subdir: str = "") -> Path:
    """Get a data directory, creating it if needed."""
    data_dir = get_project_root() / "data" / subdir
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_timestamp() -> str:
    """Get current timestamp in ISO format (UTC)."""
    return datetime.now(timezone.utc).isoformat()


def get_date_string() -> str:
    """Get current date as string (YYYY-MM-DD, UTC)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def save_json(data: Any, filepath: Path) -> None:
    """Save data to JSON file."""
    filepath.parent.mkdir(parents=True, exist_ok=True)

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)


def load_json(filepath: Path) -> Any:
    """Load data from JSON file."""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def ensure_dir(path: Path) -> Path:
    """Ensure a directory exists, creating it if needed."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def slugify_string(text: str) -> str:
    """Convert text to URL-safe slug."""
    return str(slugify(text))


def sanitized_filename(filename: str) -> str:
    """Sanitize a filename to be filesystem-safe."""
    return str(sanitize_filename(filename))
