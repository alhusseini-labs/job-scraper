"""Arabic & English text normalization, language detection, and PII scrubbing."""

from __future__ import annotations

import html
import re
import unicodedata
from typing import List

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MARKDOWN_BOLD_RE = re.compile(r"\*\*(.*?)\*\*")
_WHITESPACE_RE = re.compile(r"\s+")

# Arabic diacritics (tashkeel) and tatweel
_ARABIC_DIACRITICS_RE = re.compile(r"[\u0617-\u061A\u064B-\u065F\u0670\u0640]")

_DIGIT_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

_ARABIC_CHAR_TRANSLATION = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ى": "ي",
        "ة": "ه",
    }
)

_ARABIC_LETTER_RE = re.compile(r"[\u0600-\u06FF]")
_LATIN_LETTER_RE = re.compile(r"[A-Za-z]")

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Matches international or local phone numbers (at least 9 digits, with optional +, spaces, dashes)
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{3,4}(?!\d)"
)


def convert_arabic_digits(text: str) -> str:
    """Convert Eastern Arabic and Persian numerals to ASCII digits."""
    return text.translate(_DIGIT_TRANSLATION)


def normalize_arabic_for_matching(text: str) -> str:
    """Normalize Arabic text (digits, diacritics, Alef/Ya/Teh Marbuta) for rule matching."""
    cleaned = convert_arabic_digits(text)
    cleaned = _ARABIC_DIACRITICS_RE.sub("", cleaned)
    cleaned = cleaned.translate(_ARABIC_CHAR_TRANSLATION)
    return _WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def clean_text(text: str) -> str:
    """Clean raw job text while preserving human readability."""
    if not text:
        return ""
    cleaned = html.unescape(text)
    cleaned = unicodedata.normalize("NFKC", cleaned)
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _MARKDOWN_BOLD_RE.sub(r"\1 ", cleaned)
    cleaned = cleaned.replace("*", " ")
    cleaned = convert_arabic_digits(cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def scrub_pii(text: str) -> str:
    """Mask personal email addresses and phone numbers without touching salary numbers."""
    if not text:
        return ""
    scrubbed = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)

    def _replace_phone(match: re.Match[str]) -> str:
        candidate = match.group(0)
        digits_only = re.sub(r"\D", "", candidate)
        # Guard against masking salary ranges (e.g. 15000 - 20000) or short numeric codes
        if len(digits_only) < 9 or len(digits_only) > 15:
            return candidate
        if "-" in candidate and not candidate.strip().startswith("+"):
            parts = [p.strip() for p in candidate.split("-") if p.strip()]
            if len(parts) == 2 and all(p.isdigit() and 4 <= len(p) <= 6 for p in parts):
                return candidate
        return "[REDACTED_PHONE]"

    return _PHONE_RE.sub(_replace_phone, scrubbed)


def detect_languages(text: str) -> List[str]:
    """Detect presence of Arabic ('ar') and/or English ('en') in text."""
    if not text:
        return []
    languages: List[str] = []
    if _LATIN_LETTER_RE.search(text):
        languages.append("en")
    if _ARABIC_LETTER_RE.search(text):
        languages.append("ar")
    return languages
