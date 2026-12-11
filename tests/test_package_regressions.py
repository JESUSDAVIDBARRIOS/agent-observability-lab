"""Regression coverage for built-package resources and GenAI span metadata."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from incident_triage.agent import DemoModel


ROOT = Path(__file__).resolve().parents[1]


def test_installed_wheel_can_run_eval(tmp_path: Path) -> None:
    """Build and install the wheel into an isolated target, then run its CLI."""
    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            str(ROOT),
            "--no-deps",
            "--no-build-isolation",
            "--wheel-dir",
            str(wheelhouse),
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    wheel = next(wheelhouse.glob("*.whl"))
    install_target = tmp_path / "installed"
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-deps", "--target", str(install_target), str(wheel)],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["PYTHONPATH"] = str(install_target)
    env["OTEL_EXPORTER"] = "console"
    result = subprocess.run(
        [sys.executable, "-m", "incident_triage.cli", "eval"],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Exact match: 100% (3/3)" in result.stdout


def test_demo_model_emits_current_provider_attribute_without_content() -> None:
    """Model spans use gen_ai.provider.name while retaining redaction."""
    exporter = InMemorySpanExporter()
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        # First model call initializes the SDK's configured global provider.
        DemoModel().invoke({"incident": "private incident description"})
        provider = trace.get_tracer_provider()
    assert isinstance(provider, TracerProvider)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    DemoModel().invoke({"incident": "private incident description"})

    model_span = next(item for item in exporter.get_finished_spans() if item.name == "model.triage")
    assert model_span.attributes["gen_ai.provider.name"] == "mock"
    assert "gen_ai.system" not in model_span.attributes
    assert model_span.attributes["app.redaction.applied"] is True
    assert all("private incident description" not in str(value) for value in model_span.attributes.values())
