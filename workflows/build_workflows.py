"""Generates the importable n8n workflow JSON files in this folder (run: python workflows/build_workflows.py).

Kept as code so node ids are stable and the three workflows stay consistent. Validated against a real
n8n instance by workflows/live-check/run.sh (results in workflows/live-check/last-run.txt).
"""
import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NS = uuid.UUID("3c1f9e2a-5b7d-4e8f-9a0b-1c2d3e4f5a6b")
API = "={{ $env.MARKETING_API_URL }}"
KEY_CRED = {"httpHeaderAuth": {"id": "REPLACE_WITH_API_KEY_CREDENTIAL_ID", "name": "Marketing API key (X-API-Key)"}}
HOOK_CRED = {"httpHeaderAuth": {"id": "REPLACE_WITH_WEBHOOK_SECRET_CREDENTIAL_ID", "name": "Marketing webhook secret (X-Webhook-Secret)"}}


def node(wf, name, type_, params, pos, version=1, **extra):
    n = {"parameters": params, "name": name, "type": f"n8n-nodes-base.{type_}", "typeVersion": version, "position": pos,
         "id": str(uuid.uuid5(NS, wf + name))}
    n.update(extra)
    return n


def note(wf, text):
    return node(wf, "Sticky Note", "stickyNote", {"content": text, "width": 460, "height": 240}, [0, -320])


def webhook(wf, name, path, method="POST"):
    return node(wf, name, "webhook", {"httpMethod": method, "path": path, "responseMode": "responseNode", "options": {}}, [0, 0], 2, webhookId=path)


def http(wf, name, method, path, cred, pos, body=None):
    p = {"method": method, "url": f"{API}{path}", "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
         "options": {"timeout": 15000, "response": {"response": {"fullResponse": True, "neverError": True}}}}
    if body is not None:
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
    return node(wf, name, "httpRequest", p, pos, 4.2, credentials=cred)


def respond(wf, name, body, code, pos):
    return node(wf, name, "respondToWebhook", {"respondWith": "json", "responseBody": body, "options": {"responseCode": code}}, pos, 1.1)


def link(*pairs):
    c = {}
    for src, dst in pairs:
        c.setdefault(src, {"main": [[]]})["main"][0].append({"node": dst, "type": "main", "index": 0})
    return c


def workflow(name, nodes, connections):
    return {"name": name, "nodes": nodes, "connections": connections, "active": False,
            "settings": {"executionOrder": "v1"}, "pinData": {}, "meta": {"source": "ai-marketing-automation-engine"}}



IF_WEBHOOK = lambda wf, src, pos: node(wf, "Called via webhook?", "if", {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
    "conditions": [{"id": "c0", "leftValue": "={{ $('" + src + "').isExecuted }}", "rightValue": True, "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
    "combinator": "and"}, "options": {}}, pos, 2)


def metrics_webhook():
    wf = "MKT 1/3 - Metrics CSV webhook"
    hook = node(wf, "Metrics CSV webhook", "webhook", {"httpMethod": "POST", "path": "mkt-metrics", "responseMode": "responseNode",
                                                      "options": {"rawBody": True}}, [0, 0], 2, webhookId="mkt-metrics")
    fwd = node(wf, "Forward CSV to marketing API", "httpRequest", {
        "method": "POST", "url": f"{API}/api/webhooks/metrics", "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendBody": True, "contentType": "binaryData", "inputDataFieldName": "data",
        "options": {"timeout": 60000, "response": {"response": {"fullResponse": True, "neverError": True}}}}, [240, 0], 4.2, credentials=HOOK_CRED)
    nodes = [
        note(wf, "## Metrics CSV webhook\nPOST a daily export (generic or ad-platform layout) as the raw `text/csv` body. The API validates every row, "
                 "keeps empty cells as missing (never zero), and ignores a file it has already imported (sha256). Rejected rows come back with reasons.\n\n"
                 "Needs: `MARKETING_API_URL`, Header Auth `X-Webhook-Secret`. n8n never edits content, approves or publishes."),
        hook, fwd,
        respond(wf, "Respond with import summary", "={{ JSON.stringify({ status: $json.statusCode, created: $json.body.created, rows_total: $json.body.import && $json.body.import.rows_total, "
                "inserted: $json.body.import && $json.body.import.rows_inserted, rejected: $json.body.import && $json.body.import.rows_rejected, "
                "missing: $json.body.import && $json.body.import.rows_with_missing_values, detail: $json.body.detail }) }}", "={{ $json.statusCode }}", [480, 0]),
    ]
    return workflow(wf, nodes, link(("Metrics CSV webhook", "Forward CSV to marketing API"), ("Forward CSV to marketing API", "Respond with import summary")))


def approval_digest():
    wf = "MKT 2/3 - Approval digest"
    code = ("const rows = $input.first().json.body;\n"
            "if (!Array.isArray(rows)) { return [{ json: { error: 'unexpected API response', status: $input.first().json.statusCode } }]; }\n"
            "const now = Date.now();\n"
            "const waiting = rows.map(a => ({ id: a.id, campaign: a.campaign_name, channel: a.channel, variant: a.variant, version: a.version,\n"
            "  hours_waiting: a.submitted_at ? Math.round((now - Date.parse(a.submitted_at)) / 36e5) : null }));\n"
            "waiting.sort((x, y) => (y.hours_waiting || 0) - (x.hours_waiting || 0));\n"
            "return [{ json: { generated_at: new Date().toISOString(), awaiting_review: waiting.length, oldest_hours: waiting.length ? waiting[0].hours_waiting : null, items: waiting,\n"
            "  note: 'Digest for approvers. Decisions are made in the app by a person other than the author.' } }];")
    nodes = [
        note(wf, "## Approval digest\nWeekdays 09:00 (or via webhook) lists drafts waiting for review, oldest first. Read-only.\n\nNeeds: `MARKETING_API_URL`, Header Auth `X-API-Key` (viewer)."),
        node(wf, "Weekdays 09:00", "scheduleTrigger", {"rule": {"interval": [{"field": "cronExpression", "expression": "0 9 * * 1-5"}]}}, [0, 200], 1.2),
        webhook(wf, "Digest webhook", "mkt-approval-digest", "GET"),
        http(wf, "Get drafts in review", "GET", "/api/assets?status=in_review", KEY_CRED, [240, 100]),
        node(wf, "Build digest", "code", {"jsCode": code}, [480, 100], 2),
        IF_WEBHOOK(wf, "Digest webhook", [720, 100]),
        respond(wf, "Respond with digest", "={{ JSON.stringify($json) }}", 200, [960, 0]),
    ]
    c = link(("Weekdays 09:00", "Get drafts in review"), ("Digest webhook", "Get drafts in review"), ("Get drafts in review", "Build digest"),
             ("Build digest", "Called via webhook?"), ("Called via webhook?", "Respond with digest"))
    return workflow(wf, nodes, c)


def publication_reminder():
    wf = "MKT 3/3 - Publication reminder (never publishes)"
    code = ("const rows = $input.first().json.body;\n"
            "if (!Array.isArray(rows)) { return [{ json: { error: 'unexpected API response', status: $input.first().json.statusCode } }]; }\n"
            "const now = Date.now(), horizon = now + 3 * 864e5;\n"
            "const open = rows.filter(s => ['ready', 'awaiting_approval', 'at_risk'].includes(s.state) && Date.parse(s.publish_at) <= horizon);\n"
            "const byState = {}; for (const s of open) byState[s.state] = (byState[s.state] || 0) + 1;\n"
            "return [{ json: { generated_at: new Date().toISOString(), next_72h: open.length, by_state: byState,\n"
            "  slots: open.map(s => ({ id: s.id, publish_at: s.publish_at, state: s.state, campaign: s.campaign_name, channel: s.channel, variant: s.variant })),\n"
            "  note: 'Reminder only. A person posts approved content by hand and marks the slot in the app; this workflow never publishes.' } }];")
    nodes = [
        note(wf, "## Publication reminder\nDaily 08:00 (or via webhook) lists calendar slots in the next 72 hours: `ready` ones to post by hand, "
                 "`awaiting_approval` / `at_risk` ones that still need a decision. It never publishes or marks anything.\n\nNeeds: `MARKETING_API_URL`, Header Auth `X-API-Key` (viewer)."),
        node(wf, "Daily 08:00", "scheduleTrigger", {"rule": {"interval": [{"field": "cronExpression", "expression": "0 8 * * *"}]}}, [0, 200], 1.2),
        webhook(wf, "Reminder webhook", "mkt-publication-reminder", "GET"),
        http(wf, "Get calendar slots", "GET", "/api/schedules", KEY_CRED, [240, 100]),
        node(wf, "Summarise", "code", {"jsCode": code}, [480, 100], 2),
        IF_WEBHOOK(wf, "Reminder webhook", [720, 100]),
        respond(wf, "Respond with reminder", "={{ JSON.stringify($json) }}", 200, [960, 0]),
    ]
    c = link(("Daily 08:00", "Get calendar slots"), ("Reminder webhook", "Get calendar slots"), ("Get calendar slots", "Summarise"),
             ("Summarise", "Called via webhook?"), ("Called via webhook?", "Respond with reminder"))
    return workflow(wf, nodes, c)


if __name__ == "__main__":
    for fname, wf in (("01-metrics-csv-webhook.json", metrics_webhook()), ("02-approval-digest.json", approval_digest()),
                      ("03-publication-reminder.json", publication_reminder())):
        (HERE / fname).write_text(json.dumps(wf, indent=2) + "\n", encoding="utf-8")
        print("wrote", fname)
