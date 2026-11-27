"""SQLAlchemy models. Entities from the brief: Campaign, Segment, Asset, Approval, Schedule, Metric, Experiment
(+ AudienceAccount, BrandRule, MetricImport, AuditEvent). All synthetic in demo mode; no personal data is stored."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String,
                        Text, UniqueConstraint, func, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

MONEY = Numeric(12, 2)
CHANNELS = ("email", "linkedin", "search_ad", "social")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _in(col: str, values) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now(), nullable=False)


class Campaign(Timestamps, Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_campaign_dates"),
        CheckConstraint("budget >= 0", name="ck_campaign_budget"),
        CheckConstraint(_in("objective", ("awareness", "leads", "sales", "retention")), name="ck_campaign_objective"),
        CheckConstraint(_in("status", ("draft", "active", "completed")), name="ck_campaign_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)  # used as utm_campaign
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    objective: Mapped[str] = mapped_column(String(20), nullable=False)
    product: Mapped[str] = mapped_column(String(120), nullable=False)
    key_message: Mapped[str] = mapped_column(String(300), nullable=False)
    proof_point: Mapped[str | None] = mapped_column(String(200))
    offer: Mapped[str | None] = mapped_column(String(160))
    cta: Mapped[str] = mapped_column(String(40), nullable=False)
    channels: Mapped[list] = mapped_column(JSON, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    budget: Mapped[object] = mapped_column(MONEY, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CAD")
    landing_url: Mapped[str] = mapped_column(String(400), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)

    assets: Mapped[list[Asset]] = relationship(back_populates="campaign", order_by="Asset.id")
    experiments: Mapped[list[Experiment]] = relationship(back_populates="campaign", order_by="Experiment.id")


class AudienceAccount(Base):
    """Synthetic B2B accounts (companies, not people). Only non-sensitive business attributes."""
    __tablename__ = "audience_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_ref: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    industry: Mapped[str] = mapped_column(String(40), nullable=False)
    company_size: Mapped[str] = mapped_column(String(20), nullable=False)
    region: Mapped[str] = mapped_column(String(20), nullable=False)
    lifecycle_stage: Mapped[str] = mapped_column(String(20), nullable=False)
    plan_tier: Mapped[str] = mapped_column(String(20), nullable=False)
    product_interest: Mapped[str] = mapped_column(String(40), nullable=False)
    last_activity_days: Mapped[int] = mapped_column(Integer, nullable=False)


class Segment(Timestamps, Base):
    __tablename__ = "segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    rules: Mapped[list] = mapped_column(JSON, nullable=False)  # [{"attribute","op","value"}], AND-combined
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)


class BrandRule(Timestamps, Base):
    __tablename__ = "brand_rules"
    __table_args__ = (
        CheckConstraint(_in("kind", ("banned_phrase", "required_field", "max_length", "claim_needs_disclaimer", "caps", "exclamations",
                                     "link_domain", "sensitive_language")), name="ck_rule_kind"),
        CheckConstraint(_in("severity", ("blocking", "warning")), name="ck_rule_severity"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    field: Mapped[str] = mapped_column(String(20), nullable=False, default="any")  # headline | body | cta | link | any
    channel: Mapped[str | None] = mapped_column(String(20))  # None = all channels
    pattern: Mapped[str] = mapped_column(String(300), nullable=False, default="")  # phrase, regex or number depending on kind
    severity: Mapped[str] = mapped_column(String(10), nullable=False)
    message: Mapped[str] = mapped_column(String(300), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Asset(Timestamps, Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(_in("channel", CHANNELS), name="ck_asset_channel"),
        CheckConstraint(_in("variant", ("A", "B")), name="ck_asset_variant"),
        CheckConstraint(_in("status", ("draft", "in_review", "changes_requested", "approved", "rejected")), name="ck_asset_status"),
        Index("uq_asset_slot", "campaign_id", "channel", text("coalesce(segment_id, 0)"), "variant", unique=True),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="RESTRICT"), nullable=False, index=True)
    segment_id: Mapped[int | None] = mapped_column(ForeignKey("segments.id", ondelete="RESTRICT"))
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    variant: Mapped[str] = mapped_column(String(1), nullable=False)
    angle: Mapped[str] = mapped_column(String(40), nullable=False)
    headline: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    cta: Mapped[str] = mapped_column(String(40), nullable=False)
    link_url: Mapped[str] = mapped_column(String(800), nullable=False)
    utm_content: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    generator: Mapped[str] = mapped_column(String(20), nullable=False)  # template | openai | human
    generation_ms: Mapped[float | None] = mapped_column(Float)
    brand_findings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    blocking_findings: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)
    editors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)  # everyone who generated/edited (separation of duties)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    campaign: Mapped[Campaign] = relationship(back_populates="assets")
    segment: Mapped[Segment | None] = relationship()
    approvals: Mapped[list[Approval]] = relationship(back_populates="asset", order_by="Approval.id")
    schedules: Mapped[list[Schedule]] = relationship(back_populates="asset", order_by="Schedule.publish_at")


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(_in("decision", ("approved", "changes_requested", "rejected")), name="ck_approval_decision"),
        CheckConstraint("decision = 'approved' OR length(coalesce(comment, '')) > 0", name="ck_approval_comment"),
        UniqueConstraint("asset_id", "asset_version", "approver", "decision", name="uq_approval_once"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False, index=True)
    asset_version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # the exact content that was approved
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    approver: Mapped[str] = mapped_column(String(80), nullable=False)
    comment: Mapped[str | None] = mapped_column(String(1000))
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)  # false once the content changes
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False)

    asset: Mapped[Asset] = relationship(back_populates="approvals")


class Schedule(Timestamps, Base):
    """A planned publication slot. The app never publishes: a person posts it and marks it published."""
    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint(_in("status", ("planned", "published_manually", "cancelled")), name="ck_schedule_status"),
        UniqueConstraint("asset_id", "publish_at", name="uq_schedule_slot"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False, index=True)
    publish_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planned")
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)
    published_by: Mapped[str | None] = mapped_column(String(80))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_hash: Mapped[str | None] = mapped_column(String(64))
    external_ref: Mapped[str | None] = mapped_column(String(400))
    note: Mapped[str | None] = mapped_column(String(300))

    asset: Mapped[Asset] = relationship(back_populates="schedules")


class MetricImport(Base):
    __tablename__ = "metric_imports"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False)  # csv | ga4_csv | mock_analytics | webhook
    filename: Mapped[str | None] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    rows_total: Mapped[int] = mapped_column(Integer, nullable=False)
    rows_inserted: Mapped[int] = mapped_column(Integer, nullable=False)
    rows_updated: Mapped[int] = mapped_column(Integer, nullable=False)
    rows_rejected: Mapped[int] = mapped_column(Integer, nullable=False)
    rows_with_missing_values: Mapped[int] = mapped_column(Integer, nullable=False)
    errors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    imported_by: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False)


class Metric(Timestamps, Base):
    """One day of delivery data for one asset. Any count may be missing (NULL) — missing is never treated as zero."""
    __tablename__ = "metrics"
    __table_args__ = (
        UniqueConstraint("asset_id", "day", name="uq_metric_asset_day"),
        CheckConstraint("impressions IS NULL OR impressions >= 0", name="ck_metric_impressions"),
        CheckConstraint("clicks IS NULL OR clicks >= 0", name="ck_metric_clicks"),
        CheckConstraint("conversions IS NULL OR conversions >= 0", name="ck_metric_conversions"),
        CheckConstraint("spend IS NULL OR spend >= 0", name="ck_metric_spend"),
        CheckConstraint("impressions IS NULL OR clicks IS NULL OR clicks <= impressions", name="ck_metric_clicks_le_impr"),
        CheckConstraint("clicks IS NULL OR conversions IS NULL OR conversions <= clicks", name="ck_metric_conv_le_clicks"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="RESTRICT"), nullable=False, index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    impressions: Mapped[int | None] = mapped_column(Integer)
    clicks: Mapped[int | None] = mapped_column(Integer)
    conversions: Mapped[int | None] = mapped_column(Integer)
    spend: Mapped[object | None] = mapped_column(MONEY)
    import_id: Mapped[int] = mapped_column(ForeignKey("metric_imports.id", ondelete="RESTRICT"), nullable=False)


class Experiment(Timestamps, Base):
    __tablename__ = "experiments"
    __table_args__ = (
        CheckConstraint(_in("metric", ("ctr", "conversion_rate")), name="ck_experiment_metric"),
        CheckConstraint(_in("status", ("running", "concluded")), name="ck_experiment_status"),
        CheckConstraint("variant_a_id <> variant_b_id", name="ck_experiment_distinct"),
        CheckConstraint("min_sample > 0", name="ck_experiment_min_sample"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="RESTRICT"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    hypothesis: Mapped[str] = mapped_column(String(400), nullable=False)
    metric: Mapped[str] = mapped_column(String(20), nullable=False)
    variant_a_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False)
    variant_b_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False)
    min_sample: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    decision: Mapped[str | None] = mapped_column(String(400))
    decided_by: Mapped[str | None] = mapped_column(String(80))
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)

    campaign: Mapped[Campaign] = relationship(back_populates="experiments")
    variant_a: Mapped[Asset] = relationship(foreign_keys=[variant_a_id])
    variant_b: Mapped[Asset] = relationship(foreign_keys=[variant_b_id])


class AuditEvent(Base):
    """Append-only (UPDATE/DELETE rejected by a trigger in the migration)."""
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity: Mapped[str] = mapped_column(String(30), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
