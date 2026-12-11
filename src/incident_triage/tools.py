"""Small deterministic incident lookup tools for the demo graph."""

from __future__ import annotations

from incident_triage.telemetry import span


INCIDENTS = {
    "INC-1042": {"severity": "SEV-1", "service": "checkout", "status": "active", "summary": "Elevated payment timeouts"},
    "INC-2077": {"severity": "SEV-2", "service": "search", "status": "monitoring", "summary": "Search latency after index rollout"},
    "INC-3110": {"severity": "SEV-3", "service": "notifications", "status": "resolved", "summary": "Delayed email delivery"},
}


def lookup_incident(incident_id: str) -> dict[str, str]:
    """Return a redacted-by-default lookup; do not record ID or record contents."""
    with span("tool.lookup_incident", kind="tool", attributes={"gen_ai.tool.name": "lookup_incident"}):
        record = INCIDENTS.get(incident_id)
        return dict(record) if record else {"status": "not_found", "severity": "unknown", "service": "unknown", "summary": "No matching incident"}


def list_runbooks(service: str) -> list[str]:
    """Suggest generic runbook names without exposing content in telemetry."""
    with span("tool.list_runbooks", kind="tool", attributes={"gen_ai.tool.name": "list_runbooks"}):
        return ["service-health-check", "rollback-last-change", "page-on-call"] if service else ["incident-response-basics"]
