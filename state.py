"""
Config and state persistence. Saves settings and scan history to JSON.
"""

import json
import logging
import os
import copy

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "filters": {
        "country": "any",
        "gender": "any",
        "language": "python",
    },
    "scan_settings": {
        "stars_min": 1,
        "stars_max": 5000,
        "age_days": None,
        "sort": "stars",
    },
    "scan_interval_hours": 4,
    "last_scan": None,
    "reported_repos": [],
}


def load_config(path: str = "settings.json") -> dict:
    """Load config from file, or create with defaults."""
    if os.path.exists(path):
        with open(path, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError as e:
                logger.warning("Failed to load config (%s), falling back to defaults.", e)
    save_config(copy.deepcopy(DEFAULT_CONFIG), path)
    return copy.deepcopy(DEFAULT_CONFIG)


def save_config(config: dict, path: str = "settings.json") -> None:
    """Save config to file."""
    with open(path, "w") as f:
        json.dump(config, f, indent=2, default=str)
