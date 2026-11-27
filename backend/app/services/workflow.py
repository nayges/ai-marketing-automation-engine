"""Business workflow: brief → draft → brand checks → approval → schedule → analytics.

Controls enforced here (server-side):
* Whoever generated or edited an asset cannot approve it (separation of duties).
* Approval needs zero blocking brand findings, re-checked at decision time, and binds to the exact content hash.
* Any edit after approval invalidates the approval and sends the asset back to draft.
* Rejection / change requests need a comment. Decisions are idempotent per (asset, version, approver, decision).
* Schedules are plans only: the app never publishes. A person marks a slot published after posting it,
  which is only possible while the approved content is unchanged.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import CHANNELS, Approval, Asset, BrandRule, Campaign, Experiment, Metric, Schedule, Segment
from . import brand, generator, stats
from .audit import audit
from .utm import CHANNEL_DEFAULTS, build_utm, slug


class WorkflowError(Exception):
    def __init__(self, message: str, status: int = 409, details: list | None = None):
        super().__init__(message)
        self.status = status
        self.details = details or []


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def content_hash(a: Asset) -> str:
    return hashlib.sha256("\x1f".join([a.channel, a.headline, a.body, a.cta, a.link_url]).encode()).hexdigest()


def load_rules(db: Session) -> list[brand.Rule]:
    rows = db.scalars(select(BrandRule).where(BrandRule.active.is_(True)).order_by(BrandRule.id))
    return [brand.Rule(r.code, r.kind, r.field, r.channel, r.pattern, r.severity, r.message) for r in rows]


def run_brand_check(db: Session, a: Asset, s: Settings) -> list[dict]:
    findings = brand.check({"channel": a.channel, "headline": a.headline, "body": a.body, "cta": a.cta, "link_url": a.link_url},
                           load_rules(db), s.link_domains)
    a.brand_findings = findings
    a.blocking_findings = sum(1 for f in findings if f["severity"] == "blocking")
    return findings


# ---------------------------------------------------------------- campaigns
def create_campaign(db: Session, data: dict, actor: str, s: Settings) -> Campaign:
    name = data["name"].strip()
    if db.scalars(select(Campaign).where(Campaign.name == name)).first():
        raise WorkflowError(f"A campaign named '{name}' already exists")
    base = slug(data.get("slug") or name, 50) or "campaign"
    sl, i = base, 2
    while db.scalars(select(Campaign).where(Campaign.slug == sl)).first():
        sl, i = f"{base}-{i}", i + 1
    try:  # landing page must pass the same link rules the assets will use
        build_utm(data["landing_url"], source="check", medium="email", campaign=sl, allowed_domains=s.link_domains)
    except ValueError as exc:
        raise WorkflowError(f"landing_url: {exc}", 422) from exc
    c = Campaign(slug=sl, name=name, objective=data["objective"], product=data["product"].strip(), key_message=data["key_message"].strip(),
                 proof_point=(data.get("proof_point") or "").strip() or None, offer=(data.get("offer") or "").strip() or None,
                 cta=data["cta"].strip(), channels=list(dict.fromkeys(data["channels"])), start_date=data["start_date"], end_date=data["end_date"],
                 budget=data["budget"], currency=data.get("currency", "CAD"), landing_url=data["landing_url"].strip(), status="draft", created_by=actor)
    db.add(c)
    db.flush()
    audit(db, actor, "campaign.created", "campaign", c.id, slug=sl, channels=c.channels)
    return c


def brief_of(c: Campaign) -> dict:
    return {"product": c.product, "key_message": c.key_message, "proof_point": c.proof_point, "offer": c.offer, "cta": c.cta}


# ---------------------------------------------------------------- assets
def utm_content_for(campaign_slug: str, channel: str, segment_name: str | None, variant: str) -> str:
    """Stable, readable utm_content per asset slot (independent of database ids, so exports can be matched back)."""
    return slug(f"{campaign_slug[:40]}-{channel}-{slug(segment_name, 30) if segment_name else 'all'}-{variant.lower()}")


@dataclass
class Generated:
    asset: Asset
    created: bool
    note: str | None = None


def generate_assets(db: Session, c: Campaign, channel: str, segment: Segment | None, variants: list[str], actor: str, s: Settings,
                    at: datetime | None = None) -> list[Generated]:
    if channel not in CHANNELS:
        raise WorkflowError(f"Unknown channel '{channel}'", 422)
    if channel not in c.channels:
        raise WorkflowError(f"Channel '{channel}' is not part of this campaign's brief ({', '.join(c.channels)})", 422)
    if c.status == "completed":
        raise WorkflowError("Campaign is completed; no new drafts")
    out = []
    for v in variants:
        q = select(Asset).where(Asset.campaign_id == c.id, Asset.channel == channel, Asset.variant == v,
                                Asset.segment_id == segment.id if segment else Asset.segment_id.is_(None))
        existing = db.scalars(q).first()
        if existing:  # idempotent: one asset per campaign/channel/segment/variant slot
            out.append(Generated(existing, False))
            continue
        d = generator.generate(brief_of(c), channel, v, segment.rules if segment else None, s)
        content = utm_content_for(c.slug, channel, segment.name if segment else None, v)
        source, medium = CHANNEL_DEFAULTS[channel]
        link = build_utm(c.landing_url, source=source, medium=medium, campaign=c.slug, content=content, allowed_domains=s.link_domains).url
        a = Asset(campaign_id=c.id, segment_id=segment.id if segment else None, channel=channel, variant=v, angle=d.angle,
                  headline=d.headline, body=d.body, cta=d.cta, link_url=link, utm_content=slug(content), status="draft",
                  generator=d.generator, generation_ms=d.ms, created_by=actor, editors=[actor], version=1, content_hash="")
        if at:
            a.created_at = a.updated_at = at
        a.content_hash = content_hash(a)
        run_brand_check(db, a, s)
        db.add(a)
        db.flush()
        audit(db, actor, "asset.generated", "asset", a.id, campaign_id=c.id, generator=d.generator, ms=d.ms,
              blocking_findings=a.blocking_findings, content_hash=a.content_hash[:16], note=d.note)
        out.append(Generated(a, True, d.note))
    return out


EDITABLE = ("headline", "body", "cta")


def edit_asset(db: Session, a: Asset, changes: dict, actor: str, s: Settings, at: datetime | None = None) -> Asset:
    if a.status == "rejected":
        raise WorkflowError("Rejected assets cannot be edited; generate a new variant instead")
    changes = {k: v for k, v in changes.items() if k in EDITABLE and v is not None and v != getattr(a, k)}
    if not changes:
        return a
    before, was = a.content_hash, a.status
    for k, v in changes.items():
        setattr(a, k, v.strip() if k != "body" else v.strip("\n "))
    a.version += 1
    a.content_hash = content_hash(a)
    a.editors = list(dict.fromkeys([*a.editors, actor]))
    if a.generator != "human":
        a.generator = f"{a.generator}+human" if "+human" not in a.generator else a.generator
    invalidated = 0
    for ap in a.approvals:
        if ap.valid:
            ap.valid = False
            invalidated += 1
    if was in ("approved", "in_review"):
        a.status = "draft"
        a.approved_at = None
        a.submitted_at = None
    if at:
        a.updated_at = at
    run_brand_check(db, a, s)
    audit(db, actor, "asset.edited", "asset", a.id, fields=sorted(changes), version=a.version, previous_hash=before[:16],
          content_hash=a.content_hash[:16], previous_status=was, approvals_invalidated=invalidated)
    return a


def submit_asset(db: Session, a: Asset, actor: str, s: Settings, at: datetime | None = None) -> Asset:
    if a.status not in ("draft", "changes_requested"):
        raise WorkflowError(f"Only drafts can be submitted (status is {a.status})")
    run_brand_check(db, a, s)
    if a.blocking_findings:
        raise WorkflowError("Fix the blocking brand findings before submitting", 422, [f for f in a.brand_findings if f["severity"] == "blocking"])
    a.status = "in_review"
    a.submitted_at = at or now_utc()
    audit(db, actor, "asset.submitted", "asset", a.id, version=a.version)
    return a


def decide(db: Session, a: Asset, decision: str, approver: str, comment: str | None, s: Settings, at: datetime | None = None) -> tuple[Approval, bool]:
    prior = db.scalars(select(Approval).where(Approval.asset_id == a.id, Approval.asset_version == a.version,
                                              Approval.approver == approver, Approval.decision == decision)).first()
    if prior:
        return prior, False  # idempotent retry
    if a.status != "in_review":
        raise WorkflowError(f"Asset is not awaiting review (status is {a.status})")
    if approver in a.editors:
        raise WorkflowError("Separation of duties: you generated or edited this asset, so someone else must review it", 403)
    if decision != "approved" and not (comment or "").strip():
        raise WorkflowError("A comment is required when requesting changes or rejecting", 422)
    if decision == "approved":
        run_brand_check(db, a, s)  # rules may have changed since submission
        if a.blocking_findings:
            raise WorkflowError("Blocking brand findings must be fixed before approval", 422,
                                [f for f in a.brand_findings if f["severity"] == "blocking"])
    ap = Approval(asset_id=a.id, asset_version=a.version, content_hash=a.content_hash, decision=decision, approver=approver,
                  comment=(comment or "").strip() or None, valid=True)
    if at:
        ap.created_at = at
    a.approvals.append(ap)
    a.status = {"approved": "approved", "changes_requested": "changes_requested", "rejected": "rejected"}[decision]
    if decision == "approved":
        a.approved_at = at or now_utc()
    db.flush()
    audit(db, approver, f"asset.{decision}", "asset", a.id, version=a.version, content_hash=a.content_hash[:16])
    return ap, True


def is_publishable(a: Asset) -> bool:
    return a.status == "approved" and any(ap.valid and ap.decision == "approved" and ap.content_hash == a.content_hash for ap in a.approvals)


# ---------------------------------------------------------------- schedules
def schedule_asset(db: Session, a: Asset, publish_at: datetime, actor: str, note: str | None, now: datetime | None = None) -> tuple[Schedule, bool]:
    if publish_at.tzinfo is None:
        raise WorkflowError("publish_at must include a timezone", 422)
    existing = db.scalars(select(Schedule).where(Schedule.asset_id == a.id, Schedule.publish_at == publish_at)).first()
    if existing:
        return existing, False
    if a.status == "rejected":
        raise WorkflowError("Rejected assets cannot be scheduled")
    c = a.campaign
    if not c.start_date <= publish_at.date() <= c.end_date:
        raise WorkflowError(f"Slot must be inside the campaign window {c.start_date}..{c.end_date}", 422)
    if publish_at <= (now or now_utc()):
        raise WorkflowError("Slot must be in the future", 422)
    sch = Schedule(publish_at=publish_at, status="planned", created_by=actor, note=(note or "").strip() or None)
    a.schedules.append(sch)
    db.flush()
    audit(db, actor, "schedule.planned", "schedule", sch.id, asset_id=a.id, publish_at=publish_at.isoformat())
    return sch, True


def schedule_state(sch: Schedule, s: Settings, now: datetime | None = None) -> dict:
    now = now or now_utc()
    due = sch.publish_at - timedelta(days=s.approval_lead_days)
    ready = is_publishable(sch.asset)
    if sch.status != "planned":
        state = sch.status
    elif sch.publish_at < now:
        state = "missed"
    elif ready:
        state = "ready"
    elif now > due:
        state = "at_risk"
    else:
        state = "awaiting_approval"
    return {"state": state, "approval_due": due, "approved": ready}


def mark_published(db: Session, sch: Schedule, actor: str, external_ref: str | None, at: datetime | None = None) -> Schedule:
    if sch.status == "published_manually":
        return sch
    if sch.status != "planned":
        raise WorkflowError(f"Schedule is {sch.status}")
    if not is_publishable(sch.asset):
        raise WorkflowError("Only approved, unchanged content can be marked as published", 409)
    if external_ref and not re.match(r"^https://[^\s]{3,390}$", external_ref):
        raise WorkflowError("external_ref must be an https link to the post (optional)", 422)
    sch.status = "published_manually"
    sch.published_by, sch.published_at, sch.published_hash = actor, at or now_utc(), sch.asset.content_hash
    sch.external_ref = external_ref
    audit(db, actor, "schedule.marked_published", "schedule", sch.id, asset_id=sch.asset_id, content_hash=sch.published_hash[:16])
    return sch


def cancel_schedule(db: Session, sch: Schedule, actor: str, reason: str) -> Schedule:
    if sch.status == "cancelled":
        return sch
    if sch.status != "planned":
        raise WorkflowError("Published slots cannot be cancelled")
    sch.status, sch.note = "cancelled", reason.strip()[:300]
    audit(db, actor, "schedule.cancelled", "schedule", sch.id, asset_id=sch.asset_id)
    return sch


# ---------------------------------------------------------------- experiments
def create_experiment(db: Session, c: Campaign, a: Asset, b: Asset, *, name: str, hypothesis: str, metric: str, min_sample: int, actor: str) -> Experiment:
    if a.id == b.id:
        raise WorkflowError("Variants must be two different assets", 422)
    if a.campaign_id != c.id or b.campaign_id != c.id:
        raise WorkflowError("Both assets must belong to the campaign", 422)
    if a.channel != b.channel:
        raise WorkflowError("Both variants must run on the same channel", 422)
    if db.scalars(select(Experiment).where(Experiment.name == name.strip())).first():
        raise WorkflowError("An experiment with this name already exists")
    e = Experiment(campaign_id=c.id, name=name.strip(), hypothesis=hypothesis.strip(), metric=metric, variant_a_id=a.id, variant_b_id=b.id,
                   min_sample=min_sample, status="running", created_by=actor)
    db.add(e)
    db.flush()
    audit(db, actor, "experiment.created", "experiment", e.id, metric=metric, a=a.id, b=b.id)
    return e


def totals_for(db: Session, asset_id: int) -> dict:
    rows = list(db.scalars(select(Metric).where(Metric.asset_id == asset_id)))
    t = {"rows": len(rows), "impressions": 0, "clicks": 0, "conversions": 0, "ctr_rows": 0, "ctr_impressions": 0, "ctr_clicks": 0,
         "cvr_rows": 0, "cvr_clicks": 0, "cvr_conversions": 0, "rows_missing_any": 0}
    for m in rows:
        if None in (m.impressions, m.clicks, m.conversions, m.spend):
            t["rows_missing_any"] += 1
        t["impressions"] += m.impressions or 0
        t["clicks"] += m.clicks or 0
        t["conversions"] += m.conversions or 0
        if m.impressions is not None and m.clicks is not None:  # rows where both are known
            t["ctr_rows"] += 1
            t["ctr_impressions"] += m.impressions
            t["ctr_clicks"] += m.clicks
        if m.clicks is not None and m.conversions is not None:
            t["cvr_rows"] += 1
            t["cvr_clicks"] += m.clicks
            t["cvr_conversions"] += m.conversions
    return t


def analyse(db: Session, e: Experiment, s: Settings) -> dict:
    ta, tb = totals_for(db, e.variant_a_id), totals_for(db, e.variant_b_id)
    if e.metric == "ctr":
        a, b = (ta["ctr_clicks"], ta["ctr_impressions"]), (tb["ctr_clicks"], tb["ctr_impressions"])
        unit = "impressions"
    else:
        a, b = (ta["cvr_conversions"], ta["cvr_clicks"]), (tb["cvr_conversions"], tb["cvr_clicks"])
        unit = "clicks"
    res = stats.compare(a, b, min_sample=e.min_sample, confidence=s.confidence_level)
    key = "ctr_rows" if e.metric == "ctr" else "cvr_rows"
    res["trial_unit"] = unit
    res["data"] = {"a": {"rows": ta["rows"], "rows_used": ta[key], "rows_excluded_missing": ta["rows"] - ta[key]},
                   "b": {"rows": tb["rows"], "rows_used": tb[key], "rows_excluded_missing": tb["rows"] - tb[key]}}
    warnings = []
    if res["sample_ratio"] is not None and not 0.5 <= res["sample_ratio"] <= 2:
        warnings.append(f"Unequal sample sizes (B/A = {res['sample_ratio']}). Intervals account for it, but check that traffic was split as planned.")
    if any(res["data"][v]["rows_excluded_missing"] for v in ("a", "b")):
        warnings.append("Some days have missing values and were excluded from this metric (missing is never counted as zero).")
    if not ta["rows"] or not tb["rows"]:
        warnings.append("No metrics imported yet for at least one variant.")
    res["warnings"] = warnings
    return res


def conclude(db: Session, e: Experiment, decision: str, actor: str, acknowledge_insufficient: bool, s: Settings) -> Experiment:
    if e.status == "concluded":
        raise WorkflowError("Experiment already concluded")
    res = analyse(db, e, s)
    if res["verdict"] == "insufficient_data" and not acknowledge_insufficient:
        raise WorkflowError("Not enough data for a reliable decision; confirm that you want to conclude anyway", 422)
    e.status, e.decision, e.decided_by = "concluded", decision.strip()[:400], actor
    audit(db, actor, "experiment.concluded", "experiment", e.id, verdict=res["verdict"])
    return e
