"""MENA location (country ISO + city) and work-arrangement normalizer."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping, Optional

from core.config import get_rules
from transform.text_normalization import normalize_arabic_for_matching


@dataclass(frozen=True)
class NormalizedLocation:
    """Normalized geographic and work-arrangement metadata."""

    country: Optional[str] = None
    city: Optional[str] = None
    work_arrangement: Optional[str] = None


class LocationNormalizer:
    """Normalize free-text MENA locations and detect Remote/Hybrid/On-site arrangements."""

    def __init__(self, rules: Optional[Mapping[str, Any]] = None) -> None:
        self.rules: Mapping[str, Any] = rules if rules is not None else get_rules("locations")

    def normalize(
        self,
        location_text: Optional[str],
        *,
        fallback_text: str = "",
    ) -> NormalizedLocation:
        """Extract canonical country ISO code, city name, and work arrangement."""
        combined_loc = normalize_arabic_for_matching(location_text or "")
        combined_all = normalize_arabic_for_matching(f"{location_text or ''} {fallback_text}")

        country_iso: Optional[str] = None
        city_name: Optional[str] = None

        countries: Mapping[str, Any] = self.rules.get("countries", {})

        # Pass 1: Match city (gives both city and country immediately)
        for iso_code, cfg in countries.items():
            for canonical_city, aliases in cfg.get("cities", {}).items():
                if _any_alias_matches(combined_loc, aliases):
                    country_iso = iso_code
                    city_name = canonical_city
                    break
            if city_name is not None:
                break

        # Pass 2: Match country alias if city wasn't found
        if country_iso is None:
            for iso_code, cfg in countries.items():
                if _any_alias_matches(combined_loc, cfg.get("aliases", [])):
                    country_iso = iso_code
                    break

        work_arrangement = self._detect_work_arrangement(combined_all)
        return NormalizedLocation(
            country=country_iso,
            city=city_name,
            work_arrangement=work_arrangement,
        )

    def _detect_work_arrangement(self, normalized_text: str) -> Optional[str]:
        if not normalized_text:
            return None
        arrangements: Mapping[str, Any] = self.rules.get("work_arrangements", {})
        for label, cfg in arrangements.items():
            if _any_alias_matches(normalized_text, cfg.get("keywords", [])):
                return label
        return None


def _any_alias_matches(normalized_text: str, aliases: list[str]) -> bool:
    if not normalized_text:
        return False
    for alias in aliases:
        norm_alias = normalize_arabic_for_matching(alias)
        if not norm_alias:
            continue
        pattern = rf"(?<!\w){re.escape(norm_alias)}(?!\w)"
        if re.search(pattern, normalized_text):
            return True
    return False
