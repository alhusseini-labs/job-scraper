"""Shared robots.txt parsing and same-site URL safety guards."""

from __future__ import annotations

import re
from typing import List, Tuple
from urllib.parse import urljoin, urlsplit

from core.exceptions import ScraperError

RobotsRule = Tuple[bool, str]


def ensure_same_site(base_url: str, candidate_url: str) -> None:
    """Raise ScraperError if candidate_url leaves the configured site's host/port/scheme."""
    base = urlsplit(base_url)
    candidate = urlsplit(candidate_url)
    base_host = (base.hostname or "").removeprefix("www.").lower()
    candidate_host = (candidate.hostname or "").removeprefix("www.").lower()
    if (
        candidate.scheme not in ("http", "https")
        or not base_host
        or base_host != candidate_host
        or base.port != candidate.port
    ):
        raise ScraperError(f"Refusing to fetch a URL outside the configured site: {candidate_url}")


def robots_txt_url(base_url: str) -> str:
    """Return the canonical robots.txt URL for a site's base URL."""
    return urljoin(base_url.rstrip("/") + "/", "robots.txt")


class RobotsPolicy:
    """RFC-aligned robots.txt rule matcher for a specific User-Agent."""

    def __init__(self, rules: List[RobotsRule]) -> None:
        self._rules = rules

    @classmethod
    def from_text(cls, robots_text: str, user_agent: str) -> "RobotsPolicy":
        """Parse robots.txt text and retain the most specific matching group(s)."""
        return cls(_applicable_robots_rules(robots_text, user_agent))

    @property
    def rules(self) -> List[RobotsRule]:
        """Return the active (is_allowed, pattern) rules."""
        return list(self._rules)

    def is_allowed(self, url: str) -> bool:
        """Return True if the URL is permitted by the loaded robots.txt rules."""
        request = urlsplit(url)
        target = request.path or "/"
        if request.query:
            target += f"?{request.query}"

        matching_rules: list[tuple[int, bool]] = []
        for is_allowed, pattern in self._rules:
            anchored = pattern.endswith("$")
            expression = re.escape(pattern.rstrip("$")).replace(r"\*", ".*")
            expression += "$" if anchored else ".*"
            if re.match(f"^{expression}$", target):
                specificity = len(pattern.replace("*", "").rstrip("$"))
                matching_rules.append((specificity, is_allowed))

        if not matching_rules:
            return True

        longest_match = max(length for length, _ in matching_rules)
        return any(
            is_allowed for length, is_allowed in matching_rules if length == longest_match
        )

    def ensure_allowed(self, url: str) -> None:
        """Raise ScraperError if robots.txt disallows fetching url."""
        if not self.is_allowed(url):
            raise ScraperError(f"robots.txt disallows this URL; refusing to fetch: {url}")


def _applicable_robots_rules(robots_text: str, user_agent: str) -> List[RobotsRule]:
    product = user_agent.split("/", 1)[0].split(" ", 1)[0].lower()
    groups: list[tuple[list[str], list[RobotsRule]]] = []
    agents: list[str] = []
    rules: list[RobotsRule] = []
    has_rules = False

    def finish_group() -> None:
        nonlocal agents, rules, has_rules
        if agents:
            groups.append((agents, rules))
        agents, rules, has_rules = [], [], False

    for line in robots_text.splitlines() + [""]:
        if not line.strip():
            continue
        directive = line.split("#", 1)[0].strip()
        if not directive:
            continue
        name, separator, value = directive.partition(":")
        if not separator:
            continue
        name = name.strip().lower()
        value = value.strip()
        if name == "user-agent":
            if has_rules:
                finish_group()
            agents.append(value.lower())
        elif name in ("allow", "disallow") and agents and value:
            rules.append((name == "allow", value))
            has_rules = True

    finish_group()

    matching_groups: list[tuple[int, list[RobotsRule]]] = []
    for group_agents, group_rules in groups:
        matching = [
            len(agent) if agent != "*" else 0
            for agent in group_agents
            if agent == "*" or agent in product
        ]
        if matching:
            matching_groups.append((max(matching), group_rules))

    if not matching_groups:
        return []

    best_specificity = max(specificity for specificity, _ in matching_groups)
    return [
        rule
        for specificity, group_rules in matching_groups
        if specificity == best_specificity
        for rule in group_rules
    ]
