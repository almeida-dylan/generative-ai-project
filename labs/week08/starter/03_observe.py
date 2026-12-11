"""One actual fault-injected graph run, exported as OpenTelemetry spans.

Search always times out: three primary attempts then keyword fallback.
The simulated submission is rejected after the gate interrupts.
No network, model, or remote telemetry collector is involved.
"""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from project.trace import repo_root

from faults import FaultPlan
import graph
import tools


def main():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer('week08')
    plan = FaultPlan.parse('search:timeout@1.0')
    search = tools.search
    fallback = tools.keyword_fallback
    fee = tools.fees
    count = 0
    with TemporaryDirectory() as tmp, tracer.start_as_current_span('week08.run') as root:
        context = trace.set_span_in_context(root)

        def traced_search(*args, **kwargs):
            nonlocal count
            count += 1
            name = 'search.initial' if count == 1 else 'search.retry'
            with tracer.start_as_current_span(name, context=context, attributes={'attempt': count}):
                return search(*args, **kwargs)

        def traced_fallback(*args, **kwargs):
            with tracer.start_as_current_span('search.fallback', context=context):
                return fallback(*args, **kwargs)

        def traced_fee(*args, **kwargs):
            with tracer.start_as_current_span('fees.lookup', context=context):
                return fee(*args, **kwargs)

        with patch.object(tools, 'search', traced_search), \
             patch.object(tools, 'keyword_fallback', traced_fallback), \
             patch.object(tools, 'fees', traced_fee), \
             SqliteSaver.from_conn_string(str(Path(tmp) / 'observe.sqlite')) as saver:
            app = graph.build(plan, saver)
            cfg = {'configurable': {'thread_id': 'observe'}}
            paused = app.invoke(graph.initial('RB-2026-0042', 'parking vignette'), cfg)
            assert paused.get('__interrupt__'), 'gate did not pause'
            with tracer.start_as_current_span('approval.gate', context=context) as span:
                span.set_attribute('paused', True)
                result = app.invoke(Command(resume={'verdict': 'reject', 'by': 'test:observer'}), cfg)
                span.set_attribute('verdict', result['decision'])
                span.set_attribute('submitted', result['submitted'])
            assert result['decision'] == 'reject' and not result['submitted']
            assert 'search:fallback:tries=4' in result['events']
            root.set_attribute('outcome', 'blocked')
    provider.force_flush()
    spans = exporter.get_finished_spans()
    names = [s.name for s in spans]
    assert names.count('search.retry') == 2 and 'search.fallback' in names and 'approval.gate' in names
    assert len({s.context.trace_id for s in spans}) == 1
    rows = [json.loads(s.to_json()) for s in sorted(spans, key=lambda s: s.start_time)]
    folder = repo_root() / 'artifacts'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'week08_otel_trace.json'
    path.write_text(json.dumps(rows, indent=2), encoding='utf-8')
    for s in sorted(spans, key=lambda s: s.start_time):
        print(f'{s.name:20} {s.status.status_code.name:8} {dict(s.attributes)}')
    print('PASS: one trace contains two retries, fallback, and rejected approval gate')
    print('Trace exported to artifacts/week08_otel_trace.json')
    provider.shutdown()


if __name__ == '__main__':
    main()
