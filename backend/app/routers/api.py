"""HTTP API. Every write is audited; consequential steps (approval, marking a post as published) need a named human.
Nothing here publishes content or contacts anyone."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import __version__
from ..adapters.analytics import MockAnalyticsAdapter
from ..config import Settings, get_settings
from ..db import get_session
from ..models import Approval, Asset, AuditEvent, BrandRule, Campaign, Experiment, Metric, MetricImport, Schedule, Segment
from ..schemas import (ActorIn, AnalyticsSyncIn, ApprovalOut, AssetEditIn, BrandCheckIn, BrandRuleIn, BrandRuleOut, BrandRulePatch, CampaignIn,
                       CampaignOut, CampaignPatch, CancelIn, ConcludeIn, DecisionIn, DemoLoadIn, ExperimentIn, GenerateIn, PublishIn, RejectIn,
                       ScheduleIn, SegmentIn, SegmentOut, SegmentPreviewIn, UtmIn)
from ..security import ROLES, Actor, require_roles, require_webhook, resolve_actor_name
from ..seed import sample_dir
from ..services import brand, dashboard as dash, segments as seg, workflow as wf
from ..services.audit import audit
from ..services.evaluation import evaluate
from ..services.metrics_import import ImportError_, import_csv, rows_to_csv
from ..services.utm import CHANNEL_DEFAULTS, MEDIUMS, UtmError, build_utm

router = APIRouter(prefix="/api")
READ = require_roles(*ROLES)
MARKETER = require_roles("marketer", "admin")
APPROVER = require_roles("approver", "admin")
ADMIN = require_roles("admin")


def fail(e: wf.WorkflowError):
    raise HTTPException(e.status, {"message": str(e), "findings": e.details} if e.details else str(e))


def get_or_404(db: Session, model, id_: int, what: str):
    obj = db.get(model, id_)
    if not obj:
        raise HTTPException(404, f"{what} not found")
    return obj


def asset_out(a: Asset, s: Settings) -> dict:
    return {"id": a.id, "campaign_id": a.campaign_id, "campaign_name": a.campaign.name, "segment_id": a.segment_id,
            "segment_name": a.segment.name if a.segment else None, "channel": a.channel, "variant": a.variant, "angle": a.angle,
            "headline": a.headline, "body": a.body, "cta": a.cta, "link_url": a.link_url, "utm_content": a.utm_content, "status": a.status,
            "generator": a.generator, "generation_ms": a.generation_ms, "brand_findings": a.brand_findings, "blocking_findings": a.blocking_findings,
            "version": a.version, "content_hash": a.content_hash, "created_by": a.created_by, "editors": a.editors,
            "created_at": a.created_at, "updated_at": a.updated_at, "submitted_at": a.submitted_at, "approved_at": a.approved_at,
            "publishable": wf.is_publishable(a),
            "approvals": [ApprovalOut.model_validate(x).model_dump(mode="json") for x in a.approvals],
            "schedules": [schedule_out(x, s) for x in a.schedules]}


def schedule_out(x: Schedule, s: Settings) -> dict:
    st = wf.schedule_state(x, s)
    return {"id": x.id, "asset_id": x.asset_id, "campaign_id": x.asset.campaign_id, "campaign_name": x.asset.campaign.name,
            "channel": x.asset.channel, "variant": x.asset.variant, "headline": x.asset.headline, "asset_status": x.asset.status,
            "publish_at": x.publish_at, "status": x.status, "state": st["state"], "approval_due": st["approval_due"], "approved": st["approved"],
            "created_by": x.created_by, "published_by": x.published_by, "published_at": x.published_at, "external_ref": x.external_ref, "note": x.note}


# ---------------------------------------------------------------- meta
@router.get("/health", tags=["meta"])
def health(db: Session = Depends(get_session)):
    db.execute(text("select 1"))
    return {"status": "ok"}


@router.get("/meta", tags=["meta"])
def meta(s: Settings = Depends(get_settings)):
    return {"app": s.app_name, "version": __version__, "mode": s.app_mode, "demo": s.app_mode == "demo",
            "generator": {"mode": s.generator, "label": "Template generator (deterministic mock, not AI)" if s.generator == "template"
                          else f"OpenAI-compatible model {s.llm_model} (output validated, brand-checked and human-approved)"},
            "analytics_adapters": ["csv import (generic, ads_export)", "mock_analytics (synthetic, demo only)"],
            "publishing": "not implemented: the app never publishes or sends anything; people post approved content and mark the slot",
            "policy": {"allowed_link_domains": sorted(s.link_domains), "approval_lead_days": s.approval_lead_days,
                       "confidence_level": s.confidence_level, "min_sample_per_variant": s.min_sample_per_variant},
            "utm": {"mediums": list(MEDIUMS), "channel_defaults": CHANNEL_DEFAULTS},
            "segment_attributes": seg.ATTRIBUTES}


# ---------------------------------------------------------------- campaigns
@router.post("/campaigns", tags=["campaigns"], status_code=201, response_model=CampaignOut, summary="Create a campaign from a brief")
def create_campaign(body: CampaignIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    try:
        c = wf.create_campaign(db, body.model_dump(mode="json"), who, s)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return c


@router.get("/campaigns", tags=["campaigns"])
def list_campaigns(_: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    out = []
    for c in db.scalars(select(Campaign).order_by(Campaign.start_date, Campaign.id)):
        d = CampaignOut.model_validate(c).model_dump(mode="json")
        d["assets"] = len(c.assets)
        d["assets_by_status"] = {}
        for a in c.assets:
            d["assets_by_status"][a.status] = d["assets_by_status"].get(a.status, 0) + 1
        d["experiments"] = len(c.experiments)
        out.append(d)
    return out


@router.get("/campaigns/{campaign_id}", tags=["campaigns"])
def get_campaign(campaign_id: int, _: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    c = get_or_404(db, Campaign, campaign_id, "Campaign")
    return {**CampaignOut.model_validate(c).model_dump(mode="json"), "assets": [asset_out(a, s) for a in c.assets],
            "experiments": [{"id": e.id, "name": e.name, "metric": e.metric, "status": e.status} for e in c.experiments],
            "performance": dash.campaign_performance(db, c, s)}


@router.patch("/campaigns/{campaign_id}", tags=["campaigns"], response_model=CampaignOut)
def patch_campaign(campaign_id: int, body: CampaignPatch, actor: Actor = Depends(MARKETER), db: Session = Depends(get_session)):
    c = get_or_404(db, Campaign, campaign_id, "Campaign")
    who = resolve_actor_name(actor, body.actor)
    if body.status and body.status != c.status:
        audit(db, who, "campaign.status_changed", "campaign", c.id, previous=c.status, status=body.status)
        c.status = body.status
    db.commit()
    return c


# ---------------------------------------------------------------- segments
@router.get("/segments/attributes", tags=["segments"], summary="Allowed (non-sensitive) targeting attributes")
def segment_attributes(_: Actor = Depends(READ)):
    return {"attributes": seg.ATTRIBUTES, "operators": sorted(seg.OPS),
            "never_allowed": "protected characteristics and sensitive personal data (age, gender, ethnicity, religion, health, ...)"}


@router.post("/segments/preview", tags=["segments"])
def preview_segment(body: SegmentPreviewIn, _: Actor = Depends(READ), db: Session = Depends(get_session)):
    try:
        rules = seg.validate_rules([r.model_dump(mode="json") for r in body.rules])
    except seg.SegmentError as e:
        raise HTTPException(422, str(e)) from e
    n, total = seg.count_matching(db, rules)
    return {"rules": rules, "matching_accounts": n, "total_accounts": total, "description": seg.describe(rules)}


@router.post("/segments", tags=["segments"], status_code=201, response_model=SegmentOut)
def create_segment(body: SegmentIn, actor: Actor = Depends(MARKETER), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    try:
        rules = seg.validate_rules([r.model_dump(mode="json") for r in body.rules])
    except seg.SegmentError as e:
        raise HTTPException(422, str(e)) from e
    if db.scalars(select(Segment).where(Segment.name == body.name.strip())).first():
        raise HTTPException(409, "A segment with this name already exists")
    n, _ = seg.count_matching(db, rules)
    sg = Segment(name=body.name.strip(), description=body.description.strip() or seg.describe(rules), rules=rules, size=n, created_by=who)
    db.add(sg)
    db.flush()
    audit(db, who, "segment.created", "segment", sg.id, size=n)
    db.commit()
    return sg


@router.get("/segments", tags=["segments"], response_model=list[SegmentOut])
def list_segments(_: Actor = Depends(READ), db: Session = Depends(get_session)):
    return list(db.scalars(select(Segment).order_by(Segment.id)))


# ---------------------------------------------------------------- assets
@router.post("/assets/generate", tags=["assets"], status_code=201, summary="Generate A/B content drafts for a campaign, channel and segment")
def generate(body: GenerateIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    c = get_or_404(db, Campaign, body.campaign_id, "Campaign")
    sg = get_or_404(db, Segment, body.segment_id, "Segment") if body.segment_id else None
    try:
        res = wf.generate_assets(db, c, body.channel, sg, body.variants, who, s)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return {"generator": s.generator, "items": [{"created": g.created, "note": g.note, "asset": asset_out(g.asset, s)} for g in res]}


@router.get("/assets", tags=["assets"])
def list_assets(campaign_id: int | None = None, status: str | None = Query(default=None, max_length=20),
                _: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    q = select(Asset).order_by(Asset.id)
    if campaign_id:
        q = q.where(Asset.campaign_id == campaign_id)
    if status:
        q = q.where(Asset.status == status)
    return [asset_out(a, s) for a in db.scalars(q)]


@router.get("/assets/{asset_id}", tags=["assets"])
def get_asset(asset_id: int, _: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    a = get_or_404(db, Asset, asset_id, "Asset")
    events = db.scalars(select(AuditEvent).where(AuditEvent.entity == "asset", AuditEvent.entity_id == a.id).order_by(AuditEvent.id))
    return {**asset_out(a, s), "audit": [{"at": e.at, "actor": e.actor, "action": e.action, "details": e.details} for e in events]}


@router.patch("/assets/{asset_id}", tags=["assets"], summary="Edit a draft (re-runs brand checks; invalidates approvals)")
def edit_asset(asset_id: int, body: AssetEditIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    a = get_or_404(db, Asset, asset_id, "Asset")
    try:
        wf.edit_asset(db, a, body.model_dump(exclude={"actor"}), who, s)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return asset_out(a, s)


@router.post("/assets/{asset_id}/submit", tags=["assets"], summary="Send a draft for review (needs zero blocking brand findings)")
def submit_asset(asset_id: int, body: ActorIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    a = get_or_404(db, Asset, asset_id, "Asset")
    try:
        wf.submit_asset(db, a, who, s)
    except wf.WorkflowError as e:
        db.commit()  # keep refreshed brand findings
        fail(e)
    db.commit()
    return asset_out(a, s)


@router.post("/assets/{asset_id}/approve", tags=["approvals"], summary="Approve the exact current version (human reviewer, not the author)")
def approve_asset(asset_id: int, body: DecisionIn, actor: Actor = Depends(APPROVER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    a = get_or_404(db, Asset, asset_id, "Asset")
    try:
        ap, created = wf.decide(db, a, "approved", who, body.comment, s)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return {"created": created, "approval": ApprovalOut.model_validate(ap).model_dump(mode="json"), "asset": asset_out(a, s)}


@router.post("/assets/{asset_id}/reject", tags=["approvals"], summary="Request changes or reject (comment required)")
def reject_asset(asset_id: int, body: RejectIn, actor: Actor = Depends(APPROVER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    a = get_or_404(db, Asset, asset_id, "Asset")
    try:
        ap, created = wf.decide(db, a, body.decision, who, body.comment, s)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return {"created": created, "approval": ApprovalOut.model_validate(ap).model_dump(mode="json"), "asset": asset_out(a, s)}


@router.get("/approvals", tags=["approvals"], summary="Review queue and decision history")
def approvals(_: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    queue = [asset_out(a, s) for a in db.scalars(select(Asset).where(Asset.status == "in_review").order_by(Asset.submitted_at))]
    history = [{**ApprovalOut.model_validate(x).model_dump(mode="json"), "headline": x.asset.headline, "channel": x.asset.channel,
                "campaign_name": x.asset.campaign.name} for x in db.scalars(select(Approval).order_by(Approval.id.desc()).limit(200))]
    return {"queue": queue, "history": history}


# ---------------------------------------------------------------- brand rules
_NESTED = re.compile(r"\([^)]*[+*][^)]*\)\s*[+*{]")


@router.get("/brand-rules", tags=["brand"], response_model=list[BrandRuleOut])
def list_rules(_: Actor = Depends(READ), db: Session = Depends(get_session)):
    return list(db.scalars(select(BrandRule).order_by(BrandRule.id)))


@router.post("/brand-rules", tags=["brand"], status_code=201, response_model=BrandRuleOut)
def create_rule(body: BrandRuleIn, actor: Actor = Depends(ADMIN), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    if body.kind in ("sensitive_language", "claim_needs_disclaimer"):
        try:
            re.compile(body.pattern)
        except re.error as e:
            raise HTTPException(422, f"pattern is not a valid regular expression: {e}") from e
        if _NESTED.search(body.pattern):
            raise HTTPException(422, "nested quantifiers are not allowed in patterns (catastrophic backtracking risk)")
    if body.kind in ("max_length", "exclamations") and not body.pattern.isdigit():
        raise HTTPException(422, "pattern must be a whole number for this kind")
    if db.scalars(select(BrandRule).where(BrandRule.code == body.code)).first():
        raise HTTPException(409, "A rule with this code already exists")
    r = BrandRule(**body.model_dump(exclude={"actor"}), active=True)
    db.add(r)
    db.flush()
    audit(db, who, "brand_rule.created", "brand_rule", r.id, code=r.code, severity=r.severity)
    db.commit()
    return r


@router.patch("/brand-rules/{rule_id}", tags=["brand"], response_model=BrandRuleOut)
def patch_rule(rule_id: int, body: BrandRulePatch, actor: Actor = Depends(ADMIN), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    r = get_or_404(db, BrandRule, rule_id, "Rule")
    if r.active != body.active:
        r.active = body.active
        audit(db, who, "brand_rule.toggled", "brand_rule", r.id, active=body.active)
    db.commit()
    return r


@router.post("/brand-check", tags=["brand"], summary="Check any text against the active brand rules (no side effects)")
def brand_check(body: BrandCheckIn, _: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    findings = brand.check(body.model_dump(mode="json"), wf.load_rules(db), s.link_domains)
    return {"findings": findings, "blocking": sum(1 for f in findings if f["severity"] == "blocking")}


# ---------------------------------------------------------------- UTM
@router.post("/utm/build", tags=["utm"], summary="Build a normalised UTM link (allowed domains only)")
def utm_build(body: UtmIn, _: Actor = Depends(READ), s: Settings = Depends(get_settings)):
    try:
        r = build_utm(body.base_url, source=body.source, medium=body.medium, campaign=body.campaign, content=body.content, term=body.term,
                      allowed_domains=s.link_domains)
    except UtmError as e:
        raise HTTPException(422, str(e)) from e
    return {"url": r.url, "params": r.params, "warnings": r.warnings}


# ---------------------------------------------------------------- schedules / calendar
@router.post("/schedules", tags=["calendar"], status_code=201, summary="Plan a publication slot (the app never publishes)")
def create_schedule(body: ScheduleIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    a = get_or_404(db, Asset, body.asset_id, "Asset")
    try:
        sch, created = wf.schedule_asset(db, a, body.publish_at, who, body.note)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return {"created": created, "schedule": schedule_out(sch, s)}


@router.get("/schedules", tags=["calendar"], summary="Approval calendar: slots with approval deadlines and readiness")
def list_schedules(start: date | None = None, end: date | None = None, _: Actor = Depends(READ), s: Settings = Depends(get_settings),
                   db: Session = Depends(get_session)):
    q = select(Schedule).order_by(Schedule.publish_at)
    if start:
        q = q.where(Schedule.publish_at >= datetime.combine(start, datetime.min.time(), timezone.utc))
    if end:
        q = q.where(Schedule.publish_at < datetime.combine(end + timedelta(days=1), datetime.min.time(), timezone.utc))
    return [schedule_out(x, s) for x in db.scalars(q)]


@router.post("/schedules/{schedule_id}/mark-published", tags=["calendar"], summary="Record that a person published the approved content")
def mark_published(schedule_id: int, body: PublishIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    sch = get_or_404(db, Schedule, schedule_id, "Schedule")
    try:
        wf.mark_published(db, sch, who, body.external_ref)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return schedule_out(sch, s)


@router.post("/schedules/{schedule_id}/cancel", tags=["calendar"])
def cancel_schedule(schedule_id: int, body: CancelIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    sch = get_or_404(db, Schedule, schedule_id, "Schedule")
    try:
        wf.cancel_schedule(db, sch, who, body.reason)
    except wf.WorkflowError as e:
        fail(e)
    db.commit()
    return schedule_out(sch, s)


def _ics_escape(t: str) -> str:
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@router.get("/calendar.ics", tags=["calendar"], summary="Planned slots as an iCalendar file (reminders for people, not a publisher)")
def calendar_ics(_: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ai-marketing-automation-engine//calendar//EN"]
    for x in db.scalars(select(Schedule).where(Schedule.status == "planned").order_by(Schedule.publish_at)):
        st = wf.schedule_state(x, s)
        t = x.publish_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        lines += ["BEGIN:VEVENT", f"UID:schedule-{x.id}@ai-marketing-automation-engine", f"DTSTAMP:{t}", f"DTSTART:{t}",
                  "SUMMARY:" + _ics_escape(f"[{st['state']}] {x.asset.channel} {x.asset.variant}: {x.asset.headline}"[:200]),
                  f"DESCRIPTION:{_ics_escape('Publish manually if approved. Campaign: ' + x.asset.campaign.name)}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return Response("\r\n".join(lines) + "\r\n", media_type="text/calendar", headers={"Content-Disposition": "attachment; filename=marketing-calendar.ics"})


# ---------------------------------------------------------------- metrics
async def _read_limited(file: UploadFile, s: Settings) -> bytes:
    data = await file.read(s.max_upload_bytes + 1)
    if len(data) > s.max_upload_bytes:
        raise HTTPException(413, "File too large")
    return data


def _import_response(res, created: bool) -> dict:
    b = res.batch
    return {"created": created, "import": {"id": b.id, "source": b.source, "filename": b.filename, "rows_total": b.rows_total,
                                           "rows_inserted": b.rows_inserted, "rows_updated": b.rows_updated, "rows_rejected": b.rows_rejected,
                                           "rows_with_missing_values": b.rows_with_missing_values, "errors": b.errors, "created_at": b.created_at}}


@router.post("/metrics/import", tags=["metrics"], summary="Import campaign metrics from CSV (idempotent; missing cells stay missing)")
async def metrics_import(file: UploadFile = File(...), actor_name: str | None = Query(default=None, alias="actor", max_length=80),
                         actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, actor_name)
    data = await _read_limited(file, s)
    try:
        res = import_csv(db, data, source="csv", filename=file.filename, actor=who)
    except ImportError_ as e:
        db.rollback()
        raise HTTPException(422, str(e)) from e
    db.commit()
    return _import_response(res, res.created)


@router.post("/webhooks/metrics", tags=["metrics"], summary="n8n: import a metrics CSV posted as the request body (X-Webhook-Secret)")
async def metrics_webhook(request: Request, _: str = Depends(require_webhook), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    data = await request.body()
    if len(data) > s.max_upload_bytes:
        raise HTTPException(413, "Body too large")
    try:
        res = import_csv(db, data, source="webhook", filename="n8n-webhook.csv", actor="n8n webhook")
    except ImportError_ as e:
        db.rollback()
        raise HTTPException(422, str(e)) from e
    db.commit()
    return _import_response(res, res.created)


@router.get("/metrics/imports", tags=["metrics"])
def list_imports(_: Actor = Depends(READ), db: Session = Depends(get_session)):
    return [{"id": b.id, "source": b.source, "filename": b.filename, "rows_total": b.rows_total, "rows_inserted": b.rows_inserted,
             "rows_updated": b.rows_updated, "rows_rejected": b.rows_rejected, "rows_with_missing_values": b.rows_with_missing_values,
             "errors": b.errors[:20], "imported_by": b.imported_by, "created_at": b.created_at}
            for b in db.scalars(select(MetricImport).order_by(MetricImport.id.desc()))]


@router.get("/metrics", tags=["metrics"], summary="Daily metric rows (NULL = not reported)")
def list_metrics(campaign_id: int | None = None, asset_id: int | None = None, _: Actor = Depends(READ), db: Session = Depends(get_session)):
    q = select(Metric).order_by(Metric.day, Metric.asset_id)
    if campaign_id:
        q = q.where(Metric.campaign_id == campaign_id)
    if asset_id:
        q = q.where(Metric.asset_id == asset_id)
    return [{"day": m.day, "campaign_id": m.campaign_id, "asset_id": m.asset_id, "impressions": m.impressions, "clicks": m.clicks,
             "conversions": m.conversions, "spend": None if m.spend is None else f"{m.spend:.2f}"} for m in db.scalars(q.limit(5000))]


@router.post("/analytics/sync", tags=["metrics"], summary="Pull metrics from the MOCK analytics adapter (synthetic data; demo only)")
def analytics_sync(body: AnalyticsSyncIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    if s.app_mode != "demo":
        raise HTTPException(404, "Not found")
    who = resolve_actor_name(actor, body.actor)
    c = get_or_404(db, Campaign, body.campaign_id, "Campaign")
    if body.end_date < body.start_date or (body.end_date - body.start_date).days > 92:
        raise HTTPException(422, "Date range must be 1–93 days")
    contents = [a.utm_content for a in c.assets if a.status == "approved"]
    if not contents:
        raise HTTPException(409, "No approved assets in this campaign")
    rows = MockAnalyticsAdapter().fetch(c.slug, contents, max(body.start_date, c.start_date), min(body.end_date, c.end_date))
    res = import_csv(db, rows_to_csv(rows), source="mock_analytics", filename=f"mock-{c.slug}-{body.start_date}-{body.end_date}.csv", actor=who)
    db.commit()
    return {**_import_response(res, res.created), "adapter": "mock_analytics", "synthetic": True}


# ---------------------------------------------------------------- experiments
@router.post("/experiments", tags=["experiments"], status_code=201)
def create_experiment(body: ExperimentIn, actor: Actor = Depends(MARKETER), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    c = get_or_404(db, Campaign, body.campaign_id, "Campaign")
    a, b = get_or_404(db, Asset, body.variant_a_id, "Asset A"), get_or_404(db, Asset, body.variant_b_id, "Asset B")
    try:
        e = wf.create_experiment(db, c, a, b, name=body.name, hypothesis=body.hypothesis, metric=body.metric,
                                 min_sample=body.min_sample or s.min_sample_per_variant, actor=who)
    except wf.WorkflowError as ex:
        fail(ex)
    db.commit()
    return experiment_out(db, e, s)


def experiment_out(db: Session, e: Experiment, s: Settings) -> dict:
    return {"id": e.id, "campaign_id": e.campaign_id, "campaign_name": e.campaign.name, "name": e.name, "hypothesis": e.hypothesis,
            "metric": e.metric, "min_sample": e.min_sample, "status": e.status, "decision": e.decision, "decided_by": e.decided_by,
            "created_by": e.created_by, "created_at": e.created_at,
            "variant_a": {"id": e.variant_a.id, "headline": e.variant_a.headline, "channel": e.variant_a.channel, "variant": e.variant_a.variant},
            "variant_b": {"id": e.variant_b.id, "headline": e.variant_b.headline, "channel": e.variant_b.channel, "variant": e.variant_b.variant},
            "analysis": wf.analyse(db, e, s)}


@router.get("/experiments", tags=["experiments"])
def list_experiments(_: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    return [experiment_out(db, e, s) for e in db.scalars(select(Experiment).order_by(Experiment.id))]


@router.get("/experiments/{experiment_id}", tags=["experiments"], summary="A/B analysis with Wilson / Newcombe intervals")
def get_experiment(experiment_id: int, _: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    return experiment_out(db, get_or_404(db, Experiment, experiment_id, "Experiment"), s)


@router.post("/experiments/{experiment_id}/conclude", tags=["experiments"], summary="A person records the decision")
def conclude_experiment(experiment_id: int, body: ConcludeIn, actor: Actor = Depends(APPROVER), s: Settings = Depends(get_settings),
                        db: Session = Depends(get_session)):
    who = resolve_actor_name(actor, body.actor)
    e = get_or_404(db, Experiment, experiment_id, "Experiment")
    try:
        wf.conclude(db, e, body.decision, who, body.acknowledge_insufficient, s)
    except wf.WorkflowError as ex:
        fail(ex)
    db.commit()
    return experiment_out(db, e, s)


# ---------------------------------------------------------------- dashboard / evaluation / audit
@router.get("/dashboard", tags=["analytics"], summary="Performance dashboard computed from records")
def get_dashboard(_: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    return dash.dashboard(db, s)


@router.get("/evaluation", tags=["analytics"], summary="Interval coverage against the labelled synthetic ground truth")
def get_evaluation(_: Actor = Depends(READ), s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    return evaluate(db, s, sample_dir(s))


@router.get("/audit", tags=["audit"])
def get_audit(entity: str | None = Query(default=None, max_length=30), limit: int = Query(default=200, ge=1, le=1000),
              _: Actor = Depends(READ), db: Session = Depends(get_session)):
    q = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if entity:
        q = q.where(AuditEvent.entity == entity)
    return [{"id": e.id, "at": e.at, "actor": e.actor, "action": e.action, "entity": e.entity, "entity_id": e.entity_id, "details": e.details}
            for e in db.scalars(q)]


# ---------------------------------------------------------------- demo
def _demo_only(s: Settings):
    if s.app_mode != "demo":
        raise HTTPException(404, "Not found")


@router.post("/demo/load", tags=["demo"], summary="Demo only: load the synthetic scenario")
def demo_load(body: DemoLoadIn | None = None, s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    _demo_only(s)
    from ..seed import load_scenario

    summary = load_scenario(db, s, include_metrics=body.include_metrics if body else True)
    db.commit()
    return summary


@router.post("/demo/reset", tags=["demo"], summary="Demo only: delete all data (TRUNCATE, including the audit trail)")
def demo_reset(s: Settings = Depends(get_settings), db: Session = Depends(get_session)):
    _demo_only(s)
    from ..seed import truncate_all

    truncate_all(db)
    db.commit()
    return {"status": "reset"}
