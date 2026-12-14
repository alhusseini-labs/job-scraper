"""
Centralized configuration management for environment variables,
application settings, per-site scraping configs, and parsing rules.
"""

from functools import lru_cache
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError as PydanticValidationError, field_validator
import yaml

from core.exceptions import ConfigurationError
from core.helpers import get_project_root

logger = logging.getLogger(__name__)

# Load environment variables from .env file if present
load_dotenv()


class AppConfig(BaseModel):
    """Application-wide configuration."""

    # Environment
    environment: str = Field(default="development")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    # Data directories
    data_dir: Path = Field(default_factory=lambda: get_project_root() / "data")

    # Database
    database_url: Optional[str] = None
    db_path: Optional[Path] = None

    # Scraping defaults
    default_timeout: int = Field(30, ge=5, le=120)
    default_rate_limit: int = Field(10, ge=1, le=100)
    max_retries: int = Field(3, ge=1, le=10)

    # Feature flags
    enable_browser: bool = Field(default=False)
    enable_caching: bool = Field(default=True)

    # Alerting
    alert_webhook_url: Optional[str] = None

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        """Ensure valid environment."""
        valid_envs = ["development", "staging", "production"]
        if v not in valid_envs:
            raise ValueError(f"environment must be one of {valid_envs}")
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Ensure valid log level."""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v = v.upper()
        if v not in valid_levels:
            raise ValueError(f"log_level must be one of {valid_levels}")
        return v


class SiteConfig(BaseModel):
    """Validated per-site configuration loaded from configs/sites.yml."""

    enabled: bool = Field(default=True)
    base_url: str
    search_url: str
    fetch_mode: Literal["http", "api", "browser"] = Field(default="http")
    rate_limit: int = Field(default=10, ge=1, description="Requests per minute")
    max_pages: int = Field(default=50, ge=1)
    timeout: int = Field(default=30, ge=1)
    max_retries: int = Field(default=3, ge=1)
    requires_auth: bool = Field(default=False)
    selectors: Dict[str, str] = Field(default_factory=dict)


class ConfigLoader:
    """
    Centralized configuration loader.

    Loads and validates configuration from YAML files and environment variables.
    """

    def __init__(self, config_dir: Optional[Path] = None) -> None:
        if config_dir is None:
            config_dir = get_project_root() / "configs"

        self.config_dir = Path(config_dir)

        if not self.config_dir.exists():
            logger.error("Configuration directory not found: %s", self.config_dir)
            raise ConfigurationError(f"Configuration directory not found: {self.config_dir}")

        logger.info("Initialized ConfigLoader with directory: %s", self.config_dir)

        self._sites_config: Optional[Dict[str, Any]] = None
        self._rules_config: Dict[str, Any] = {}
        self._app_config: Optional[AppConfig] = None

    def load_sites_config(self) -> Dict[str, Any]:
        """Load raw sites configuration dictionary."""
        if self._sites_config is None:
            sites_file = self.config_dir / "sites.yml"
            logger.debug("Loading sites configuration from %s", sites_file)
            self._sites_config = self._load_yaml(sites_file)
            logger.info("Loaded configuration for %s sites", len(self._sites_config))

        return self._sites_config

    def get_site_settings(self, site_name: str) -> SiteConfig:
        """Return validated SiteConfig for an enabled site."""
        logger.debug("Requesting config for site: %s", site_name)

        sites = self.load_sites_config()

        if site_name not in sites:
            available = ", ".join(sites.keys())
            logger.warning(
                "Site '%s' not found",
                site_name,
                extra={"requested_site": site_name, "available_sites": list(sites.keys())},
            )
            raise ConfigurationError(
                f"Site '{site_name}' not found in configuration. " f"Available sites: {available}"
            )

        raw_config = sites[site_name]
        try:
            validated = SiteConfig(**raw_config)
        except PydanticValidationError as exc:
            raise ConfigurationError(f"Invalid configuration for site '{site_name}': {exc}")

        if not validated.enabled:
            logger.info("Site '%s' is disabled in configuration", site_name)
            raise ConfigurationError(f"Site '{site_name}' is disabled")

        logger.info(
            "Loaded configuration for %s",
            site_name,
            extra={"site": site_name, "rate_limit": validated.rate_limit},
        )
        return validated

    def get_site_config(self, site_name: str) -> Dict[str, Any]:
        """Get validated configuration dictionary for a specific enabled site."""
        return self.get_site_settings(site_name).model_dump()

    def load_rules(self, rule_name: str) -> Dict[str, Any]:
        """Load rules from rules directory."""
        if rule_name not in self._rules_config:
            rules_file = self.config_dir / "rules" / f"{rule_name}.yml"

            if not rules_file.exists():
                raise ConfigurationError(f"Rules file not found: {rules_file}")

            self._rules_config[rule_name] = self._load_yaml(rules_file)

        return self._rules_config[rule_name]

    def load_app_config(self) -> AppConfig:
        """Load application configuration from environment variables."""
        if self._app_config is None:
            config_dict: Dict[str, Any] = {
                "environment": os.getenv("JOB_SCRAPER_ENVIRONMENT", "development"),
                "debug": os.getenv("JOB_SCRAPER_DEBUG", "false").lower() == "true",
                "log_level": os.getenv("JOB_SCRAPER_LOG_LEVEL", "INFO"),
                "enable_browser": os.getenv("JOB_SCRAPER_ENABLE_BROWSER", "false").lower()
                == "true",
                "enable_caching": os.getenv("JOB_SCRAPER_ENABLE_CACHING", "true").lower() == "true",
                "default_timeout": int(os.getenv("JOB_SCRAPER_DEFAULT_TIMEOUT", "30")),
                "default_rate_limit": int(os.getenv("JOB_SCRAPER_DEFAULT_RATE_LIMIT", "10")),
                "max_retries": int(os.getenv("JOB_SCRAPER_MAX_RETRIES", "3")),
                "database_url": os.getenv("JOB_SCRAPER_DATABASE_URL") or None,
                "alert_webhook_url": os.getenv("JOB_SCRAPER_ALERT_WEBHOOK_URL") or None,
            }
            if data_dir := os.getenv("JOB_SCRAPER_DATA_DIR"):
                config_dict["data_dir"] = Path(data_dir)
            if db_path := os.getenv("JOB_SCRAPER_DB_PATH"):
                config_dict["db_path"] = Path(db_path)

            self._app_config = AppConfig(**config_dict)

        return self._app_config

    def get_enabled_sites(self) -> List[str]:
        """Get list of enabled site names."""
        sites = self.load_sites_config()
        return [name for name, config in sites.items() if config.get("enabled", True)]

    def _load_yaml(self, filepath: Path) -> Dict[str, Any]:
        """Load YAML file safely."""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = yaml.safe_load(f)

            if content is None:
                raise ConfigurationError(f"Empty configuration file: {filepath}")

            if not isinstance(content, dict):
                raise ConfigurationError(f"Expected mapping in YAML file: {filepath}")

            return content

        except yaml.YAMLError as e:
            raise ConfigurationError(f"Invalid YAML in {filepath}: {e}") from e
        except ConfigurationError:
            raise
        except Exception as e:
            raise ConfigurationError(f"Error loading configuration from {filepath}: {e}") from e

    def reload(self) -> None:
        """Reload all configuration from files."""
        self._sites_config = None
        self._rules_config = {}
        self._app_config = None


@lru_cache(maxsize=1)
def get_config_loader() -> ConfigLoader:
    """Get singleton ConfigLoader instance."""
    return ConfigLoader()


def get_site_config(site_name: str) -> Dict[str, Any]:
    """Get configuration dictionary for a site."""
    return get_config_loader().get_site_config(site_name)


def get_site_settings(site_name: str) -> SiteConfig:
    """Get validated SiteConfig for a site."""
    return get_config_loader().get_site_settings(site_name)


def get_rules(rule_name: str) -> Dict[str, Any]:
    """Get rules configuration."""
    return get_config_loader().load_rules(rule_name)


def get_app_config() -> AppConfig:
    """Get application configuration."""
    return get_config_loader().load_app_config()


def get_enabled_sites() -> List[str]:
    """Get list of enabled sites."""
    return get_config_loader().get_enabled_sites()
