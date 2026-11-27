"""Typed request/response schemas (pydantic v2). Free text is length-limited; enums are closed."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Channel = Literal["email", "linkedin", "search_ad", "social"]
Name = Field(default=None, max_length=80, description="Demo mode only: who is acting (typed, not authenticated). Ignored in production.")


class CampaignIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    objective: Literal["awareness", "leads", "sales", "retention"]
    product: str = Field(min_length=2, max_length=120)
    key_message: str = Field(min_length=5, max_length=300)
    proof_point: str | None = Field(default=None, max_length=200)
    offer: str | None = Field(default=None, max_length=160)
    cta: str = Field(min_length=2, max_length=40)
    channels: list[Channel] = Field(min_length=1, max_length=4)
    start_date: date
    end_date: date
    budget: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: Literal["CAD", "USD", "EUR", "GBP"] = "CAD"
    landing_url: str = Field(min_length=10, max_length=400)
    actor: str | None = Name

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days > 730:
            raise ValueError("campaigns are limited to two years")
        return self


class CampaignPatch(BaseModel):
    status: Literal["draft", "active", "completed"] | None = None
    actor: str | None = Name


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name: str
    objective: str
    product: str
    key_message: str
    proof_point: str | None
    offer: str | None
    cta: str
    channels: list[str]
    start_date: date
    end_date: date
    budget: Decimal
    currency: str
    landing_url: str
    status: str
    created_by: str
    created_at: datetime


class SegmentRule(BaseModel):
    attribute: str = Field(max_length=40)
    op: str = Field(max_length=5)
    value: Any


class SegmentIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    description: str = Field(default="", max_length=300)
    rules: list[SegmentRule] = Field(min_length=1, max_length=10)
    actor: str | None = Name


class SegmentPreviewIn(BaseModel):
    rules: list[SegmentRule] = Field(min_length=1, max_length=10)


class SegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    rules: list[dict]
    size: int
    created_by: str
    created_at: datetime


class GenerateIn(BaseModel):
    campaign_id: int
    channel: Channel
    segment_id: int | None = None
    variants: list[Literal["A", "B"]] = Field(default=["A", "B"], min_length=1, max_length=2)
    actor: str | None = Name

    @field_validator("variants")
    @classmethod
    def _unique(cls, v):
        return list(dict.fromkeys(v))


class AssetEditIn(BaseModel):
    headline: str | None = Field(default=None, min_length=2, max_length=200)
    body: str | None = Field(default=None, min_length=2, max_length=3000)
    cta: str | None = Field(default=None, min_length=2, max_length=40)
    actor: str | None = Name


class ActorIn(BaseModel):
    actor: str | None = Name


class DecisionIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)
    actor: str | None = Name


class RejectIn(BaseModel):
    decision: Literal["changes_requested", "rejected"]
    comment: str = Field(min_length=3, max_length=1000)
    actor: str | None = Name


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    asset_id: int
    asset_version: int
    content_hash: str
    decision: str
    approver: str
    comment: str | None
    valid: bool
    created_at: datetime


class ScheduleIn(BaseModel):
    asset_id: int
    publish_at: datetime
    note: str | None = Field(default=None, max_length=300)
    actor: str | None = Name


class PublishIn(BaseModel):
    external_ref: str | None = Field(default=None, max_length=400)
    actor: str | None = Name


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)
    actor: str | None = Name


class ExperimentIn(BaseModel):
    campaign_id: int
    name: str = Field(min_length=3, max_length=120)
    hypothesis: str = Field(min_length=5, max_length=400)
    metric: Literal["ctr", "conversion_rate"]
    variant_a_id: int
    variant_b_id: int
    min_sample: int | None = Field(default=None, ge=1, le=10_000_000)
    actor: str | None = Name


class ConcludeIn(BaseModel):
    decision: str = Field(min_length=3, max_length=400)
    acknowledge_insufficient: bool = False
    actor: str | None = Name


class UtmIn(BaseModel):
    base_url: str = Field(min_length=8, max_length=600)
    source: str = Field(min_length=1, max_length=100)
    medium: str = Field(min_length=1, max_length=100)
    campaign: str = Field(min_length=1, max_length=100)
    content: str | None = Field(default=None, max_length=100)
    term: str | None = Field(default=None, max_length=100)


class BrandRuleIn(BaseModel):
    code: str = Field(min_length=3, max_length=60, pattern=r"^[a-z0-9_]+$")
    kind: Literal["banned_phrase", "required_field", "max_length", "claim_needs_disclaimer", "caps", "exclamations", "link_domain", "sensitive_language"]
    field: Literal["headline", "body", "cta", "link", "any"] = "any"
    channel: Channel | None = None
    pattern: str = Field(default="", max_length=300)
    severity: Literal["blocking", "warning"]
    message: str = Field(min_length=3, max_length=300)
    actor: str | None = Name


class BrandRulePatch(BaseModel):
    active: bool
    actor: str | None = Name


class BrandRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    kind: str
    field: str
    channel: str | None
    pattern: str
    severity: str
    message: str
    active: bool


class BrandCheckIn(BaseModel):
    channel: Channel
    headline: str = Field(default="", max_length=300)
    body: str = Field(default="", max_length=3000)
    cta: str = Field(default="", max_length=60)
    link_url: str = Field(default="", max_length=800)


class AnalyticsSyncIn(BaseModel):
    campaign_id: int
    start_date: date
    end_date: date
    actor: str | None = Name


class DemoLoadIn(BaseModel):
    include_metrics: bool = True
