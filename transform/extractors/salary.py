"""Rule-driven bilingual salary extractor consuming configs/rules/salary.yml."""

from __future__ import annotations

import re
from typing import Any, Dict, Mapping, Optional

from core.config import get_rules
from core.models import Currency, SalaryInfo
from transform.text_normalization import convert_arabic_digits


class SalaryExtractor:
    """Extract structured SalaryInfo from English and Arabic job text."""

    def __init__(self, rules: Optional[Mapping[str, Any]] = None) -> None:
        self.rules: Mapping[str, Any] = rules if rules is not None else get_rules("salary")

    def extract(self, text: str) -> Optional[SalaryInfo]:
        """Parse salary range, currency, period, and flags from text."""
        if not text:
            return None

        normalized = convert_arabic_digits(text)
        lowered = normalized.lower()

        currency = self._detect_currency(normalized)
        period = self._detect_period(lowered)
        is_negotiable = self._has_special_case(lowered, "negotiable")
        is_confidential = self._has_special_case(lowered, "confidential")

        min_amount: Optional[float] = None
        max_amount: Optional[float] = None
        matched_snippet: Optional[str] = None

        # Only attempt numeric range/min extraction when currency or salary keyword is present
        has_salary_context = currency is not None or any(
            token in lowered for token in ("salary", "compensation", "pay", "راتب", "الراتب")
        )

        if has_salary_context:
            for rule in self.rules.get("range_patterns", []):
                match = re.search(rule["pattern"], normalized, re.IGNORECASE)
                if match:
                    low = _to_float(match.group(1))
                    high = _to_float(match.group(2))
                    if low is not None and high is not None and low <= high:
                        min_amount, max_amount = low, high
                        matched_snippet = match.group(0)
                        break

            if min_amount is None:
                for rule in self.rules.get("minimum_patterns", []):
                    match = re.search(rule["pattern"], normalized, re.IGNORECASE)
                    if match:
                        low = _to_float(match.group(1))
                        if low is not None:
                            min_amount = low
                            matched_snippet = match.group(0)
                            break

        if min_amount is None and max_amount is None and not is_negotiable and not is_confidential:
            return None

        return SalaryInfo(
            min_amount=min_amount,
            max_amount=max_amount,
            currency=currency,
            period=period,
            is_negotiable=is_negotiable,
            original_text=matched_snippet or ("Confidential" if is_confidential else "Negotiable"),
        )

    def _detect_currency(self, text: str) -> Optional[Currency]:
        currencies: Dict[str, Any] = self.rules.get("currencies", {})
        for code, cfg in currencies.items():
            pattern = cfg.get("pattern")
            if pattern and re.search(pattern, text, re.IGNORECASE):
                try:
                    return Currency(code)
                except ValueError:
                    continue
        return None

    def _detect_period(self, lowered_text: str) -> Optional[str]:
        periods: Dict[str, Any] = self.rules.get("periods", {})
        for period_name, cfg in periods.items():
            for keyword in cfg.get("keywords", []):
                if keyword.lower() in lowered_text:
                    return period_name
        return None

    def _has_special_case(self, lowered_text: str, case_name: str) -> bool:
        special = self.rules.get("special_cases", {}).get(case_name, {})
        return any(kw.lower() in lowered_text for kw in special.get("keywords", []))


def _to_float(raw_number: str) -> Optional[float]:
    try:
        return float(raw_number.replace(",", "").strip())
    except ValueError:
        return None
