"""Audience segmentation on non-sensitive business attributes only.

Rules are AND-combined {attribute, op, value}. Only allow-listed company-level attributes can be used; protected or
sensitive personal characteristics are refused with an explicit message, whatever the spelling.
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from ..models import AudienceAccount

ATTRIBUTES: dict[str, dict[str, Any]] = {
    "industry": {"type": "enum", "values": ["manufacturing", "logistics", "retail", "healthcare_providers", "software", "professional_services", "public_sector"]},
    "company_size": {"type": "enum", "values": ["1-10", "11-50", "51-200", "201-1000", "1000+"]},
    "region": {"type": "enum", "values": ["ON", "QC", "BC", "AB", "US-East", "US-West", "UK", "EU"]},
    "lifecycle_stage": {"type": "enum", "values": ["prospect", "trial", "customer", "churned"]},
    "plan_tier": {"type": "enum", "values": ["none", "starter", "pro", "enterprise"]},
    "product_interest": {"type": "enum", "values": ["analytics", "automation", "integrations", "reporting"]},
    "last_activity_days": {"type": "int", "min": 0, "max": 3650},
}
# Never allowed as targeting criteria (protected characteristics and other sensitive personal data).
SENSITIVE_WORDS = {"age", "dob", "birth", "birthday", "birthdate", "gender", "sex", "race", "religion", "faith", "health", "medical",
                   "disability", "nationality", "citizenship", "immigration", "marital", "income", "salary", "credit", "criminal",
                   "biometric", "genetic", "gps", "union", "orientation", "lgbt", "lgbtq", "caste", "pregnancy", "pregnant"}
SENSITIVE_STEMS = ("ethnic", "religio", "sexual", "politic", "disab", "pregnan", "diagnos", "precise_loc")
OPS = {"eq", "neq", "in", "lt", "lte", "gt", "gte"}


class SegmentError(ValueError):
    pass


def is_sensitive(name: str) -> bool:
    """Token-based so business attributes such as 'lifecycle_stage' are not caught by the substring 'age'."""
    n = re.sub(r"([a-z])([A-Z])", r"\1_\2", name).lower()
    tokens = [t for t in re.split(r"[^a-z0-9]+", n) if t]
    return any(t in SENSITIVE_WORDS or t.startswith(SENSITIVE_STEMS) for t in tokens) or n.replace("-", "_").startswith(SENSITIVE_STEMS)


def validate_rules(rules: list[dict]) -> list[dict]:
    if not rules:
        raise SegmentError("A segment needs at least one rule")
    if len(rules) > 10:
        raise SegmentError("At most 10 rules per segment")
    out = []
    for r in rules:
        attr, op, value = str(r.get("attribute", "")), str(r.get("op", "")), r.get("value")
        if is_sensitive(attr):
            raise SegmentError(f"'{attr}' is a sensitive or protected characteristic and cannot be used for targeting")
        spec = ATTRIBUTES.get(attr)
        if not spec:
            raise SegmentError(f"'{attr}' is not an allowed attribute (allowed: {', '.join(ATTRIBUTES)})")
        if op not in OPS:
            raise SegmentError(f"Unknown operator '{op}'")
        if spec["type"] == "enum":
            if op not in ("eq", "neq", "in"):
                raise SegmentError(f"'{attr}' supports eq, neq and in")
            vals = value if op == "in" else [value]
            if not isinstance(vals, list) or not vals or any(v not in spec["values"] for v in vals):
                raise SegmentError(f"Invalid value for '{attr}'; allowed: {', '.join(spec['values'])}")
            out.append({"attribute": attr, "op": op, "value": vals if op == "in" else vals[0]})
        else:
            if op == "in" or isinstance(value, bool) or not isinstance(value, int) or not spec["min"] <= value <= spec["max"]:
                raise SegmentError(f"'{attr}' needs an integer between {spec['min']} and {spec['max']} (operators eq, neq, lt, lte, gt, gte)")
            out.append({"attribute": attr, "op": op, "value": value})
    return out


def _clause(r: dict):
    col = getattr(AudienceAccount, r["attribute"])
    v = r["value"]
    return {"eq": lambda: col == v, "neq": lambda: col != v, "in": lambda: col.in_(v), "lt": lambda: col < v,
            "lte": lambda: col <= v, "gt": lambda: col > v, "gte": lambda: col >= v}[r["op"]]()


def count_matching(db: Session, rules: list[dict]) -> tuple[int, int]:
    total = db.scalar(select(func.count()).select_from(AudienceAccount)) or 0
    n = db.scalar(select(func.count()).select_from(AudienceAccount).where(and_(*[_clause(r) for r in rules]))) or 0
    return n, total


def describe(rules: list[dict]) -> str:
    bits = []
    for r in rules:
        v = ", ".join(r["value"]) if isinstance(r["value"], list) else str(r["value"])
        sym = {"eq": "=", "neq": "≠", "in": "in", "lt": "<", "lte": "≤", "gt": ">", "gte": "≥"}[r["op"]]
        bits.append(f"{r['attribute'].replace('_', ' ')} {sym} {v}")
    return " and ".join(bits)
