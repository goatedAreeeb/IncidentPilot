"""Private lab spans. No exporters, request text, SQL, credentials or exception bodies."""

import re
from uuid import UUID, uuid4

from opentelemetry.context import Context
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import Span, SpanKind
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator


class LabIds(RandomIdGenerator):
    def generate_trace_id(self) -> int:
        return uuid4().int

    def is_trace_id_random(self) -> bool:
        return False


TRACER = TracerProvider(id_generator=LabIds(), sampler=ALWAYS_ON).get_tracer("pilot.checkout")
PROPAGATOR = TraceContextTextMapPropagator()


def remote_parent(header: str) -> Context:
    """Only sampled v00 parents from checkout. Never propagate baggage or tracestate."""
    match = re.fullmatch(r"00-([0-9a-f]{32})-([0-9a-f]{16})-01", header)
    if not match or UUID(match[1]).version != 4 or not int(match[2], 16):
        raise ValueError("invalid lab trace parent")
    return PROPAGATOR.extract({"traceparent": header}, context=Context())


def start(name: str, kind: SpanKind, parent: Context | None = None):
    return TRACER.start_as_current_span(
        name, context=parent, kind=kind, record_exception=False, set_status_on_exception=False
    )


def trace_id(span: Span) -> str:
    return f"{span.get_span_context().trace_id:032x}"


def record(span: ReadableSpan) -> dict:
    """Only emit the identity, topology and measured interval of a finished span."""
    if span.end_time is None or span.context is None:
        raise ValueError("unfinished span")
    return {
        "name": span.name,
        "trace": f"{span.context.trace_id:032x}",
        "id": f"{span.context.span_id:016x}",
        "parent": f"{span.parent.span_id:016x}" if span.parent else None,
        "start_ns": span.start_time,
        "end_ns": span.end_time,
    }
