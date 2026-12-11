# Demo capture

This is the expected first-run shape. The exact span IDs and durations vary per execution; prompt and incident content are intentionally absent from span attributes.

```text
PS> triage run "Please triage INC-1042"

Triage result
─────────────
INC-1042 is SEV-1 for checkout (status: active). Next: page the on-call and check service health.
Incident ID: INC-1042
Mode: demo

OpenTelemetry console spans (root → children):
  incident_triage.run          langsmith.span.kind=chain
  ├─ node.intake               graph.node=intake
  ├─ node.fetch_incident       graph.node=fetch_incident
  │  └─ tool.lookup_incident   gen_ai.tool.name=lookup_incident
  ├─ node.recommend            graph.node=recommend
  │  └─ tool.list_runbooks     gen_ai.tool.name=list_runbooks
  └─ node.summarize            graph.node=summarize
     └─ model.triage           gen_ai.provider.name=mock, model=deterministic-demo-v1,
                               tokens=3 input / 42 output

Every span has a duration and app.redaction.applied=true.
```

For the visual trace view, use `OTEL_EXPORTER=both` with `docker compose up -d`, then open Jaeger at `http://localhost:16686` and select `incident-triage-agent`.
