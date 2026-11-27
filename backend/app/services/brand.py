"""Brand-rule checks. Pure functions over the asset text; rules come from the brand_rules table.

A blocking finding prevents approval; a warning is shown to the reviewer. Text is treated as data — it is matched,
never executed or rendered as HTML.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit

DISCLAIMER = re.compile(r"(\*|terms apply|see details|results vary|based on)", re.I)
FIELDS = ("headline", "body", "cta")


@dataclass(frozen=True)
class Rule:
    code: str
    kind: str
    field: str
    channel: str | None
    pattern: str
    severity: str
    message: str


def _fields(asset: dict, field: str) -> list[tuple[str, str]]:
    if field == "any":
        return [(f, asset.get(f) or "") for f in FIELDS]
    return [(field, asset.get(field) or "")]


def _excerpt(text: str, m: re.Match | None) -> str:
    if not m:
        return text[:60]
    a, b = max(0, m.start() - 20), min(len(text), m.end() + 20)
    return ("…" if a else "") + text[a:b] + ("…" if b < len(text) else "")


def check(asset: dict, rules: list[Rule], allowed_domains: set[str]) -> list[dict]:
    """asset: {channel, headline, body, cta, link_url}. Returns findings sorted blocking-first."""
    out: list[dict] = []

    def add(rule: Rule, field: str, excerpt: str = "", detail: str | None = None):
        out.append({"code": rule.code, "severity": rule.severity, "field": field, "message": detail or rule.message, "excerpt": excerpt})

    for r in rules:
        if r.channel and r.channel != asset["channel"]:
            continue
        if r.kind == "banned_phrase":
            rx = re.compile(r"(?<!\w)" + re.escape(r.pattern) + r"(?!\w)", re.I)
            for f, t in _fields(asset, r.field):
                if m := rx.search(t):
                    add(r, f, _excerpt(t, m))
        elif r.kind == "sensitive_language":
            rx = re.compile(r.pattern, re.I)
            for f, t in _fields(asset, r.field):
                if m := rx.search(t):
                    add(r, f, _excerpt(t, m))
        elif r.kind == "required_field":
            if not (asset.get(r.pattern) or "").strip():
                add(r, r.pattern)
        elif r.kind == "max_length":
            limit = int(r.pattern)
            for f, t in _fields(asset, r.field):
                if len(t) > limit:
                    add(r, f, t[:40] + "…", f"{r.message} ({len(t)} > {limit} characters)")
        elif r.kind == "claim_needs_disclaimer":
            rx = re.compile(r.pattern, re.I)
            for f, t in _fields(asset, r.field):
                if (m := rx.search(t)) and not DISCLAIMER.search(asset.get("body") or ""):
                    add(r, f, _excerpt(t, m))
        elif r.kind == "caps":
            allowed = {a.strip() for a in r.pattern.split(",") if a.strip()}
            for f, t in _fields(asset, r.field):
                shouting = [w for w in re.findall(r"\b[A-Z]{4,}\b", t) if w not in allowed]
                if shouting:
                    add(r, f, ", ".join(shouting[:3]))
        elif r.kind == "exclamations":
            limit = int(r.pattern)
            for f, t in _fields(asset, r.field):
                if t.count("!") > limit:
                    add(r, f, t[:40], f"{r.message} ({t.count('!')} > {limit})")
        elif r.kind == "link_domain":
            out.extend(_link_findings(r, asset.get("link_url") or "", allowed_domains))
    order = {"blocking": 0, "warning": 1}
    return sorted(out, key=lambda x: (order[x["severity"]], x["code"], x["field"]))


def _link_findings(r: Rule, url: str, allowed: set[str]) -> list[dict]:
    problems = []
    p = urlsplit(url)
    if p.scheme != "https":
        problems.append("link is not https")
    if (p.hostname or "").lower() not in allowed:
        problems.append(f"link domain '{p.hostname}' is not allowed")
    q = dict(parse_qsl(p.query))
    missing = [k for k in ("utm_source", "utm_medium", "utm_campaign", "utm_content") if not q.get(k)]
    if missing:
        problems.append("missing " + ", ".join(missing))
    return [{"code": r.code, "severity": r.severity, "field": "link", "message": f"{r.message}: {x}", "excerpt": url[:80]} for x in problems]
