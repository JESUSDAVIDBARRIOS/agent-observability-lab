"""LangGraph incident triage workflow with explicit OTel instrumentation."""

from __future__ import annotations

import os
import re
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from incident_triage.telemetry import span
from incident_triage.tools import list_runbooks, lookup_incident


class TriageState(TypedDict, total=False):
    incident: str
    incident_id: str
    record: dict[str, str]
    runbooks: list[str]
    answer: str
    model_name: str


class DemoModel:
    """Deterministic model stand-in; no network calls or API keys."""

    name = "deterministic-demo-v1"

    def invoke(self, state: TriageState) -> str:
        prompt_tokens = max(1, len(state.get("incident", "").split()))
        with span("model.triage", kind="llm", attributes={
            "gen_ai.provider.name": "mock",
            "gen_ai.operation.name": "chat",
            "gen_ai.request.model": self.name,
            "gen_ai.response.model": self.name,
            "gen_ai.usage.input_tokens": prompt_tokens,
            "gen_ai.usage.output_tokens": 42,
            "gen_ai.usage.total_tokens": prompt_tokens + 42,
            "gen_ai.request.temperature": 0.0,
        }):
            return _summary(state)


class LiveModel:
    """OpenAI chat model wrapper with model-call spans and token usage."""

    def __init__(self) -> None:
        from langchain_openai import ChatOpenAI

        self.name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.model = ChatOpenAI(model=self.name, temperature=0, max_retries=0)

    def invoke(self, state: TriageState) -> str:
        incident = state.get("incident", "")
        record = state.get("record", {})
        system = "Triage the incident using only supplied facts. Return severity, impact, and next step. Keep the answer concise."
        user = f"Incident: {incident}\nKnown facts: {record}\nRunbooks: {state.get('runbooks', [])}"
        for attempt in range(3):
            try:
                with span("model.triage", kind="llm", attributes={
                    "gen_ai.provider.name": "openai",
                    "gen_ai.operation.name": "chat",
                    "gen_ai.request.model": self.name,
                    "gen_ai.request.temperature": 0.0,
                    "retry.attempt": attempt,
                }) as current:
                    # Prompts and completions are intentionally not attached to spans.
                    response = self.model.invoke([("system", system), ("human", user)])
                    usage = (response.usage_metadata or {})
                    current.set_attribute("gen_ai.response.model", self.name)
                    current.set_attribute("gen_ai.usage.input_tokens", int(usage.get("input_tokens", 0)))
                    current.set_attribute("gen_ai.usage.output_tokens", int(usage.get("output_tokens", 0)))
                    current.set_attribute("gen_ai.usage.total_tokens", int(usage.get("total_tokens", 0)))
                    return str(response.content)
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(0.25 * (2 ** attempt))
        raise RuntimeError("unreachable model retry state")


def _summary(state: TriageState) -> str:
    record = state.get("record", {})
    incident_id = state.get("incident_id", "unknown")
    severity = record.get("severity", "unknown")
    service = record.get("service", "unknown")
    status = record.get("status", "unknown")
    next_step = "page the on-call and check service health" if severity == "SEV-1" else "follow the service health runbook"
    return f"{incident_id} is {severity} for {service} (status: {status}). Next: {next_step}."


def _incident_id(text: str) -> str:
    found = re.search(r"\bINC-\d+\b", text.upper())
    return found.group(0) if found else "UNKNOWN"


def build_agent(mode: str = "demo"):
    model = DemoModel() if mode == "demo" else LiveModel()

    def intake(state: TriageState) -> TriageState:
        with span("node.intake", kind="chain", attributes={"graph.node": "intake"}):
            return {"incident_id": _incident_id(state.get("incident", "")), "model_name": model.name}

    def fetch_incident(state: TriageState) -> TriageState:
        with span("node.fetch_incident", kind="chain", attributes={"graph.node": "fetch_incident"}):
            return {"record": lookup_incident(state["incident_id"])}

    def recommend(state: TriageState) -> TriageState:
        with span("node.recommend", kind="chain", attributes={"graph.node": "recommend"}):
            return {"runbooks": list_runbooks(state.get("record", {}).get("service", ""))}

    def summarize(state: TriageState) -> TriageState:
        with span("node.summarize", kind="chain", attributes={"graph.node": "summarize"}):
            return {"answer": model.invoke(state)}

    graph = StateGraph(TriageState)
    graph.add_node("intake", intake)
    graph.add_node("fetch_incident", fetch_incident)
    graph.add_node("recommend", recommend)
    graph.add_node("summarize", summarize)
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "fetch_incident")
    graph.add_edge("fetch_incident", "recommend")
    graph.add_edge("recommend", "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


def triage(incident: str, mode: str = "demo") -> dict[str, object]:
    """Run one fully traced graph invocation."""
    app = build_agent(mode)
    with span("incident_triage.run", kind="chain", attributes={
        "langsmith.trace.name": "incident-triage",
        "agent.mode": mode,
        "agent.framework": "langgraph",
        "app.redaction.policy": "content-omitted",
    }):
        return app.invoke({"incident": incident})
