"""Dynamic registry for job-board scraper adapters."""

from __future__ import annotations

import importlib
from typing import Any, Callable, Dict, List, Mapping, Optional, Type

from core.exceptions import ScraperError
from extract.base import BaseScraper

_REGISTRY: Dict[str, Type[BaseScraper]] = {}
_BUILTIN_ADAPTER_MODULES: tuple[str, ...] = ("extract.drjobs",)
_DISCOVERED = False


def register_scraper(site_name: str) -> Callable[[Type[BaseScraper]], Type[BaseScraper]]:
    """Class decorator registering a BaseScraper subclass under `site_name`."""
    normalized = site_name.strip().lower()
    if not normalized:
        raise ValueError("site_name must be a non-empty string")

    def decorator(cls: Type[BaseScraper]) -> Type[BaseScraper]:
        if not issubclass(cls, BaseScraper):
            raise TypeError(f"{cls.__name__} must subclass BaseScraper")
        _REGISTRY[normalized] = cls
        return cls

    return decorator


def discover_scrapers() -> None:
    """Import built-in adapter modules so their @register_scraper decorators execute."""
    global _DISCOVERED
    if _DISCOVERED:
        return
    for module_name in _BUILTIN_ADAPTER_MODULES:
        importlib.import_module(module_name)
    _DISCOVERED = True


def list_registered_scrapers() -> List[str]:
    """Return sorted list of all registered scraper site keys."""
    discover_scrapers()
    return sorted(_REGISTRY.keys())


def get_scraper_class(site_name: str) -> Type[BaseScraper]:
    """Return the registered BaseScraper class for `site_name`."""
    discover_scrapers()
    normalized = site_name.strip().lower()
    if normalized not in _REGISTRY:
        supported = ", ".join(sorted(_REGISTRY.keys())) or "none"
        raise ScraperError(
            f"No scraper is implemented for {site_name!r}; supported sites: {supported}."
        )
    return _REGISTRY[normalized]


def create_scraper(
    site_name: str,
    site_config: Optional[Mapping[str, Any]] = None,
) -> BaseScraper:
    """Instantiate a registered scraper adapter for `site_name`."""
    scraper_cls = get_scraper_class(site_name)
    return scraper_cls(site_config=site_config)
