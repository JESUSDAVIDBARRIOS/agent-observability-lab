# Agent Observability Lab

A compact incident-triage agent built with **LangGraph** and instrumented directly with **OpenTelemetry**. The first run is deterministic and needs no credentials. The same spans can be printed to the terminal, viewed in a local Jaeger UI, and optionally sent to LangSmith.

## Architecture

```mermaid
flowchart LR
  U[Incident request] --> R[Run span]
  R --> I[Intake node]
  I --> F[Fetch incident node]
  F --> T[Incident lookup tool]
  F --> B[Recommend node]
  B --> Q[Runbook tool]
  B --> S[Summarize node]
  S --> M[Model call]
  M --> A[Triage answer]
  R -. spans .-> O[OpenTelemetry SDK\nredacted attributes]
  O --> C[Console exporter]
  O --> J[Jaeger OTLP HTTP\nlocalhost:4318]
  O --> L[LangSmith OTLP HTTP\noptional]
  J --> UI[Jaeger UI\nlocalhost:16686]
```

Each invocation creates a root span, four graph-node spans, two tool spans, and a model span. Errors set span status and an exception event that includes only the exception class. Live model calls record model identity, retry attempt, latency (span duration), and token counts. Demo calls use stable synthetic token counts. Trace attributes follow GenAI and LangSmith conventions where useful.

## Quick start: no keys

Requires Python 3.11+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
triage run "Please triage INC-1042"
```

By default, the demo prints the completed spans to the console. No Docker, model service, or API key is needed. To use the short CLI form directly from a checkout, `python -m incident_triage.cli` is available after installation.

## Inspect spans in Jaeger

Start the lightweight local Jaeger all-in-one service, then point the app at its OTLP/HTTP receiver:

```powershell
docker compose up -d
$env:OTEL_EXPORTER="both"
triage run "Please triage INC-1042"
```

Open [http://localhost:16686](http://localhost:16686), choose service `incident-triage-agent`, and find the trace. `both` keeps the console trace and exports a copy to Jaeger. Use `OTEL_EXPORTER=otlp` to send only to Jaeger. When finished, stop Jaeger with `docker compose down`.

## Live mode

Copy `.env.example` to `.env`, set `TRIAGE_MODE=live` and `OPENAI_API_KEY`, then run:

```powershell
triage run "Please triage INC-1042" --mode live
```

The live model defaults to `gpt-4o-mini`; override it with `OPENAI_MODEL`. Live mode calls the configured OpenAI-compatible model via `langchain-openai`. Demo mode remains available with `--mode demo` and uses the same graph and telemetry.

## Optional LangSmith destination

Set `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` in `.env`. `LANGSMITH_OTLP_ENDPOINT` defaults to the hosted US trace endpoint. The SDK adds the `x-api-key` and `Langsmith-Project` headers and sends the same redacted spans directly to LangSmith. This works in either demo or live mode. For EU/self-hosted deployments, use the applicable LangSmith API base and OTLP endpoint from your workspace documentation.

This project uses a standard OpenTelemetry OTLP/HTTP exporter and the current [LangSmith OpenTelemetry guide](https://docs.langchain.com/langsmith/trace-with-opentelemetry). LangSmith's LangChain/LangGraph integration can also be enabled with `langsmith[otel]` plus `LANGSMITH_OTEL_ENABLED=true` and `LANGSMITH_TRACING=true`; here spans are authored in the OTel SDK so the same redacted stream can fan out to Jaeger and LangSmith. LangSmith expects an OTLP traces endpoint. The guide's manual-client route uses `https://api.smith.langchain.com/otel` as base endpoint, with exporter-specific trace path handling; this example sets the complete `.../otel/v1/traces` URL explicitly.

## Evaluate the deterministic baseline

```powershell
triage eval
```

The small golden dataset is packaged at `src/incident_triage/data/incidents.json` and compares the exact answer for known SEV-1, known SEV-2, and unknown incidents. The package loads it with `importlib.resources`, so `triage eval` works both from the source tree and after `pip install .`. Each case also emits its own trace. This deliberately evaluates the deterministic baseline so results are repeatable without model access. Expected output is `Exact match: 100% (3/3)`.

## Regression checks

Install the test tools and run the focused regressions:

```powershell
python -m pip install ".[test]"
python -m pytest -q
```

The package regression builds a wheel, installs it into a temporary target, and runs `eval` from outside the source tree. The span regression checks the current `gen_ai.provider.name` attribute and confirms model input remains redacted.

## Trace privacy

The app does not place raw incident text, model prompts or completions, incident IDs, tool arguments, or tool results in spans. It records operational labels (node/tool/model names, mode, retry attempt, duration, token counts, and exception class). Do not add user content to attributes or exception messages without reviewing your retention and privacy requirements. Local Jaeger stores trace data until its container is removed; the all-in-one demo uses ephemeral storage.

## Capture

See [the short demo capture](docs/demo-capture.md) for the terminal walkthrough and a trace-span inventory. Run the commands above to generate a live local capture in Jaeger.

## Configuration at a glance

| Setting | Default | Purpose |
| --- | --- | --- |
| `TRIAGE_MODE` | `demo` | Default graph model (`demo` or `live`) |
| `OTEL_EXPORTER` | `console` | `console`, `otlp`, or `both` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://localhost:4318/v1/traces` | Local OTLP/HTTP trace endpoint |
| `OPENAI_API_KEY` | unset | Required only for live mode |
| `LANGSMITH_API_KEY` | unset | Enables LangSmith export when paired with endpoint |
| `LANGSMITH_OTLP_ENDPOINT` | hosted URL | Complete OTLP/HTTP trace URL |

## References

- [LangSmith: Trace with OpenTelemetry](https://docs.langchain.com/langsmith/trace-with-opentelemetry)
- [OpenTelemetry Python exporters](https://opentelemetry.io/docs/languages/python/exporters/)
- [OpenTelemetry GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
