"""Rule-driven seniority level & years-of-experience extractor."""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional, Tuple

from core.config import get_rules
from core.models import ExperienceRequirement, SeniorityLevel
from transform.text_normalization import convert_arabic_digits, normalize_arabic_for_matching

_EXP_RANGE_RE = re.compile(
    r"(?P<min>\d{1,2})\s*(?:-|–|to|إلى|الي)\s*(?P<max>\d{1,2})\s*"
    r"(?:\+?\s*)?(?:years?|yrs?|سنوات|سنة|اعوام|أعوام)",
    re.IGNORECASE,
)
_EXP_MIN_RE = re.compile(
    r"(?P<min>\d{1,2})\s*\+\s*(?:years?|yrs?|سنوات|سنة)"
    r"|(?:minimum|at\s+least|min\.?|خبرة\s*(?:لا\s*تقل\s*عن)?)\s*"
    r"(?P<min2>\d{1,2})\s*(?:years?|yrs?|سنوات|سنة)",
    re.IGNORECASE,
)


class SeniorityExtractor:
    """Classify job seniority and extract years-of-experience requirements."""

    def __init__(self, rules: Optional[Mapping[str, Any]] = None) -> None:
        self.rules: Mapping[str, Any] = rules if rules is not None else get_rules("seniority")

    def extract_experience(self, text: str) -> Optional[ExperienceRequirement]:
        """Extract min/max years of experience from English or Arabic text."""
        if not text:
            return None

        normalized = convert_arabic_digits(text)
        range_match = _EXP_RANGE_RE.search(normalized)
        if range_match:
            min_y = int(range_match.group("min"))
            max_y = int(range_match.group("max"))
            if 0 <= min_y <= max_y <= 50:
                return ExperienceRequirement(
                    min_years=min_y,
                    max_years=max_y,
                    original_text=range_match.group(0),
                )

        min_match = _EXP_MIN_RE.search(normalized)
        if min_match:
            raw_min = min_match.group("min") or min_match.group("min2")
            min_y = int(raw_min)
            if 0 <= min_y <= 50:
                return ExperienceRequirement(
                    min_years=min_y,
                    max_years=None,
                    original_text=min_match.group(0),
                )

        return None

    def extract_seniority(
        self,
        title: str,
        experience: Optional[ExperienceRequirement] = None,
    ) -> Optional[SeniorityLevel]:
        """Classify seniority from title keywords first, falling back to experience years."""
        levels: Mapping[str, Any] = self.rules.get("levels", {})
        strategy: Mapping[str, Any] = self.rules.get("detection_strategy", {})

        best_match: Optional[Tuple[int, SeniorityLevel]] = None

        if strategy.get("check_title", True) and title:
            norm_title = normalize_arabic_for_matching(title)
            for level_key, cfg in levels.items():
                priority = int(cfg.get("priority", 0))
                for kw in cfg.get("keywords", []):
                    norm_kw = normalize_arabic_for_matching(kw)
                    pattern = rf"(?<!\w){re.escape(norm_kw)}(?!\w)"
                    if re.search(pattern, norm_title):
                        try:
                            level_enum = SeniorityLevel(level_key)
                        except ValueError:
                            continue
                        if best_match is None or priority > best_match[0]:
                            best_match = (priority, level_enum)

        if best_match is not None:
            return best_match[1]

        if (
            strategy.get("check_experience", True)
            and experience
            and experience.min_years is not None
        ):
            years = experience.min_years
            for level_key, cfg in levels.items():
                exp_cfg = cfg.get("experience_years", {})
                min_y = exp_cfg.get("min")
                max_y = exp_cfg.get("max")
                if min_y is not None and max_y is not None and min_y <= years <= max_y:
                    try:
                        level_enum = SeniorityLevel(level_key)
                    except ValueError:
                        continue
                    priority = int(cfg.get("priority", 0))
                    if best_match is None or priority > best_match[0]:
                        best_match = (priority, level_enum)

        return best_match[1] if best_match is not None else None
