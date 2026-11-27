"""UTM link builder. Deterministic: the same inputs always give the same URL.

Rules: https only, host on the allow-list, no credentials in the URL, UTM values normalised to lowercase slugs
([a-z0-9._-], max 100 chars), nothing that looks like personal data (e-mail addresses, long digit runs) in any UTM value,
existing utm_* parameters are replaced (and reported), other query parameters and the fragment are kept in order.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term")
MEDIUMS = ("email", "paid_social", "organic_social", "cpc", "display", "referral", "affiliate")
CHANNEL_DEFAULTS = {  # channel -> (utm_source, utm_medium)
    "email": ("newsletter", "email"),
    "linkedin": ("linkedin", "paid_social"),
    "search_ad": ("google", "cpc"),
    "social": ("social", "organic_social"),
}
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+")
_DIGITS = re.compile(r"\d{7,}")


class UtmError(ValueError):
    pass


@dataclass
class UtmResult:
    url: str
    params: dict[str, str]
    warnings: list[str] = field(default_factory=list)


def slug(value: str, max_len: int = 100) -> str:
    v = value.strip().lower()
    v = re.sub(r"[\s/]+", "-", v)
    v = re.sub(r"[^a-z0-9._-]", "", v)
    v = re.sub(r"-{2,}", "-", v).strip("-.")
    return v[:max_len].rstrip("-.")


def _check_value(key: str, raw: str) -> str:
    if _EMAIL.search(raw) or _DIGITS.search(raw):
        raise UtmError(f"{key} looks like it contains personal data (an e-mail address or a long number); UTM values are shared with analytics tools")
    v = slug(raw)
    if not v:
        raise UtmError(f"{key} is empty after normalisation (allowed characters: a-z 0-9 . _ -)")
    return v


def build_utm(base_url: str, *, source: str, medium: str, campaign: str, content: str | None = None, term: str | None = None,
              allowed_domains: set[str] | None = None) -> UtmResult:
    if len(base_url) > 600:
        raise UtmError("URL is too long (max 600 characters)")
    parts = urlsplit(base_url.strip())
    if parts.scheme != "https":
        raise UtmError("Only https:// links are allowed")
    if parts.username or parts.password:
        raise UtmError("Links must not contain credentials")
    host = (parts.hostname or "").lower()
    if not host:
        raise UtmError("Link has no host")
    if allowed_domains is not None and host not in allowed_domains:
        raise UtmError(f"Domain '{host}' is not on the allowed list ({', '.join(sorted(allowed_domains))})")
    warnings: list[str] = []
    m = _check_value("utm_medium", medium)
    if m not in MEDIUMS:
        raise UtmError(f"utm_medium '{m}' is not in the agreed vocabulary: {', '.join(MEDIUMS)}")
    params = {"utm_source": _check_value("utm_source", source), "utm_medium": m, "utm_campaign": _check_value("utm_campaign", campaign)}
    if content:
        params["utm_content"] = _check_value("utm_content", content)
    if term:
        params["utm_term"] = _check_value("utm_term", term)
    for k, raw in (("utm_source", source), ("utm_campaign", campaign), ("utm_content", content), ("utm_term", term)):
        if raw and slug(raw) != raw.strip():
            warnings.append(f"{k} normalised to '{params[k]}'")
    kept = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        if k.lower() in UTM_KEYS:
            warnings.append(f"existing {k.lower()}={v} replaced")
        else:
            kept.append((k, v))
    query = urlencode(kept + list(params.items()))
    url = urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", query, parts.fragment))
    return UtmResult(url=url, params=params, warnings=warnings)


def parse_utm(url: str) -> dict[str, str]:
    return {k: v for k, v in parse_qsl(urlsplit(url).query) if k in UTM_KEYS}
