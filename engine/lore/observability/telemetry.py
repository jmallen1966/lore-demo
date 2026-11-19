"""Observability (DESIGN.md, "Observability"): every layer of Lore reports traces, metrics and logs through
OpenTelemetry, as service `lore-engine`. Where they go is a setting, never code:

- LORE_OTEL_ENDPOINT set (for example http://127.0.0.1:4318): OTLP over HTTP to a Collector. In this demo that is the
  Splunk Distribution of the OpenTelemetry Collector (deploy/otel/), standing in for Splunk Observability Cloud by
  writing what it receives to files; reaching the real service is the Collector's realm and token, not a change here.
- unset: Lore writes the same signals itself, as JSON lines under data/state/telemetry/.
- LORE_OTEL=off: nothing is recorded.

Only metadata is recorded: names, counts, sizes, times, models, routes, outcomes. Never prompt or reply text, and
never record contents; those stay in the lake. Model calls follow OpenTelemetry's generative AI conventions
(`gen_ai.*`); everything else is named `lore.*`.

Until setup() runs, every helper here is a no-op (the OpenTelemetry API's default), so tests and scripts that never
call it record nothing.
"""
from __future__ import annotations

import atexit
import contextvars
import functools
import logging
import os
import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from opentelemetry import metrics, trace
from opentelemetry.trace import Status, StatusCode

from .. import config

SERVICE = "lore-engine"
_lock = threading.Lock()
_ready = False
_instruments: dict[str, Any] = {}


def enabled() -> bool:
    return config.env("LORE_OTEL", "on").lower() not in ("off", "0", "false", "no")


def endpoint() -> str:
    return config.env("LORE_OTEL_ENDPOINT").rstrip("/")


def where() -> str:
    """Where the signals go, in words, for the server's status."""
    if not enabled():
        return "off"
    return f"OTLP to {endpoint()}" if endpoint() else f"files in {config.STATE_DIR / 'telemetry'}"


def setup() -> None:
    """Start the tracer, meter and log providers once per process."""
    global _ready
    with _lock:
        if _ready or not enabled():
            return
        from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
        from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry._logs import set_logger_provider

        # The Anthropic SDK records a span of its own for every call (HTTP status, request id, time to first token),
        # metadata only unless this says otherwise; Lore holds it to metadata only, whatever the environment says.
        os.environ["ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE"] = "metadata_only"
        resource = Resource.create({"service.name": SERVICE, "service.namespace": "lore",
                                    "deployment.environment.name": config.env("LORE_ENVIRONMENT", "demo")})
        spans, metric_out, logs = _exporters()

        tp = TracerProvider(resource=resource)
        tp.add_span_processor(BatchSpanProcessor(spans))
        trace.set_tracer_provider(tp)

        interval = int(config.env("LORE_OTEL_METRIC_INTERVAL_MS", "15000"))
        mp = MeterProvider(resource=resource, metric_readers=[
            PeriodicExportingMetricReader(metric_out, export_interval_millis=interval)])
        metrics.set_meter_provider(mp)

        lp = LoggerProvider(resource=resource)
        lp.add_log_record_processor(BatchLogRecordProcessor(logs))
        set_logger_provider(lp)
        handler = LoggingHandler(level=logging.INFO, logger_provider=lp)
        log = logging.getLogger("lore")
        log.setLevel(logging.INFO)
        log.addHandler(handler)
        for provider in (tp, mp, lp):           # flush what is still buffered when the process ends
            atexit.register(provider.shutdown)
        _ready = True


def _exporters():
    ep = endpoint()
    if ep:
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        return (OTLPSpanExporter(endpoint=f"{ep}/v1/traces"), OTLPMetricExporter(endpoint=f"{ep}/v1/metrics"),
                OTLPLogExporter(endpoint=f"{ep}/v1/logs"))
    from opentelemetry.sdk._logs.export import ConsoleLogExporter
    from opentelemetry.sdk.metrics.export import ConsoleMetricExporter
    from opentelemetry.sdk.trace.export import ConsoleSpanExporter
    folder = config.STATE_DIR / "telemetry"
    folder.mkdir(parents=True, exist_ok=True)

    def out(name: str):
        return open(folder / f"{name}.jsonl", "a", buffering=1)   # line-buffered: one record per line

    return (ConsoleSpanExporter(out=out("traces"), formatter=lambda s: s.to_json(indent=None) + "\n"),
            ConsoleMetricExporter(out=out("metrics"), formatter=lambda m: m.to_json(indent=None) + "\n"),
            ConsoleLogExporter(out=out("logs"), formatter=lambda r: r.to_json(indent=None) + "\n"))


def instrument_app(app) -> None:
    """Communication: a span and request metrics for every API call. The per-message send and receive spans inside
    each request are left out: they only repeat its timing."""
    if not enabled():
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    # Left out: the web app's files, the status the app polls every few seconds, and the Traces tab's own reads, so
    # they don't bury the work worth looking at.
    FastAPIInstrumentor.instrument_app(app, excluded_urls=r"^(?!.*/api/).*$,/api/status,/api/traces",
                                       exclude_spans=["send", "receive"])


# ------------------------------------------------------------------ traces

def tracer():
    return trace.get_tracer("lore")


@contextmanager
def span(name: str, **attrs: Any) -> Iterator[Any]:
    """A span around a piece of work; an exception marks it failed and goes on up."""
    with tracer().start_as_current_span(name, record_exception=True) as s:
        for k, v in attrs.items():
            if v is not None:
                s.set_attribute(k, v)
        try:
            yield s
        except Exception as e:
            s.set_status(Status(StatusCode.ERROR, type(e).__name__))
            s.set_attribute("error.type", type(e).__name__)
            raise


def traced(name: str, **attrs: Any) -> Callable:
    """The function as one span."""
    def wrap(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def inner(*a, **k):
            with span(name, **attrs):
                return fn(*a, **k)
        return inner
    return wrap


def carry(fn: Callable) -> Callable:
    """The function run in the caller's context, so work handed to a thread pool stays in the caller's trace."""
    ctx = contextvars.copy_context()

    @functools.wraps(fn)
    def inner(*a, **k):
        return ctx.copy().run(fn, *a, **k)
    return inner


def trace_id() -> str | None:
    """The current trace's id, as backends show it, to link a run record to its trace."""
    c = trace.get_current_span().get_span_context()
    return format(c.trace_id, "032x") if c.is_valid else None


# ------------------------------------------------------------------ metrics

def _instrument(kind: str, name: str, unit: str, description: str):
    with _lock:
        if name not in _instruments:
            m = metrics.get_meter("lore")
            make = {"counter": m.create_counter, "histogram": m.create_histogram}[kind]
            _instruments[name] = make(name, unit=unit, description=description)
        return _instruments[name]


def count(name: str, value: int = 1, unit: str = "1", description: str = "", **attrs: Any) -> None:
    _instrument("counter", name, unit, description).add(value, {k: v for k, v in attrs.items() if v is not None})


def record(name: str, value: float, unit: str = "1", description: str = "", **attrs: Any) -> None:
    _instrument("histogram", name, unit, description).record(value, {k: v for k, v in attrs.items() if v is not None})
