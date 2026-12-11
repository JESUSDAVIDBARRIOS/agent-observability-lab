"""Command line interface for the trace demo and evaluation dataset."""

from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

from incident_triage.agent import triage
from incident_triage.evaluations import evaluate
from incident_triage.telemetry import configure_telemetry, finish_telemetry


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run a traced LangGraph incident triage agent.")
    parser.add_argument("command", nargs="?", choices=["run", "eval"], default="run")
    parser.add_argument("incident", nargs="?", default="Please triage INC-1042")
    parser.add_argument("--mode", choices=["demo", "live"], default=os.getenv("TRIAGE_MODE", "demo"))
    args = parser.parse_args()

    if args.mode == "live" and not os.getenv("OPENAI_API_KEY"):
        parser.error("live mode requires OPENAI_API_KEY; use --mode demo for the no-key path")

    configure_telemetry()
    try:
        if args.command == "eval":
            rows, score = evaluate()
            for row in rows:
                print(f"{'PASS' if row['passed'] else 'FAIL'} {row['id']}: {row['actual']}")
            print(f"\nExact match: {score:.0%} ({sum(bool(row['passed']) for row in rows)}/{len(rows)})")
            if score < 1:
                raise SystemExit(1)
        else:
            result = triage(args.incident, mode=args.mode)
            print("\nTriage result")
            print("-------------")
            print(result.get("answer", "No answer"))
            print(f"Incident ID: {result.get('incident_id', 'unknown')}")
            print(f"Mode: {args.mode}")
            if os.getenv("OTEL_EXPORTER", "console").lower() in {"otlp", "both"}:
                print("Trace target: local OTLP at " + os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318/v1/traces"))
    finally:
        finish_telemetry()


if __name__ == "__main__":
    main()
