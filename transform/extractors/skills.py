"""Rule-driven canonical technical skill tagger."""

from __future__ import annotations

import re
from typing import Any, List, Mapping, Optional

from core.config import get_rules


class SkillExtractor:
    """Extract deduplicated canonical skill tags from job titles and descriptions."""

    def __init__(self, rules: Optional[Mapping[str, Any]] = None) -> None:
        raw_rules = rules if rules is not None else get_rules("skills")
        skills_map: Mapping[str, list[str]] = raw_rules.get("skills", {})
        self._compiled: list[tuple[str, list[re.Pattern[str]]]] = []
        for canonical, aliases in skills_map.items():
            patterns = [
                re.compile(rf"(?<![A-Za-z0-9_]){re.escape(alias)}(?![A-Za-z0-9_])", re.IGNORECASE)
                for alias in aliases
                if alias
            ]
            self._compiled.append((canonical, patterns))

    def extract(self, text: str) -> List[str]:
        """Return deduplicated list of canonical skills found in text."""
        if not text:
            return []
        found: List[str] = []
        for canonical, patterns in self._compiled:
            if any(p.search(text) for p in patterns):
                found.append(canonical)
        return found
