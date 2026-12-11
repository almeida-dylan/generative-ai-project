"""Week 8: one approval gate, with a durable SQLite checkpoint.

The local CLI identity is descriptive, not production authentication.
No external submission service is connected by this demonstration.
"""
from __future__ import annotations

import getpass
import json
import select
import sys
import time
import uuid
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from project.trace import repo_root

from .extractor import ServiceRequest

APPROVAL_SECONDS = 300.0


class ApprovalState(TypedDict, total=False):
    payload: dict
    decision: dict


def submit(state: ApprovalState) -> dict:
    # Read only above interrupt: this node restarts on resume.
    payload = state['payload']
    decision = interrupt(payload)
    if not isinstance(decision, dict):
        decision = {'verdict': 'reject', 'by': 'invalid decision'}
    verdict = decision.get('verdict')
    if verdict == 'edit':
        try:
            if payload['action'] != 'submit_case':
                raise ValueError('unsupported edit action')
            edited = ServiceRequest.model_validate(decision['arguments'])
            if not edited.quote.strip() or edited.quote not in payload['evidence'][0]:
                raise ValueError('edited evidence must remain verbatim')
            decision = {**decision, 'arguments': edited.model_dump()}
        except (ValueError, KeyError, TypeError, IndexError):
            decision = {'verdict': 'reject', 'by': 'invalid edit'}
    elif verdict not in ('approve', 'reject', 'timeout'):
        decision = {'verdict': 'reject', 'by': 'invalid decision'}
    return {'decision': decision}


def build(saver):
    graph = StateGraph(ApprovalState)
    graph.add_node('submit', submit)
    graph.add_edge(START, 'submit')
    graph.add_edge('submit', END)
    return graph.compile(checkpointer=saver)


def _decision(payload: dict, unattended: bool) -> dict:
    if unattended or not sys.stdin.isatty():
        return {'verdict': 'timeout', 'by': 'system:timeout'}
    print('\nApproval required (simulated submission):')
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print('Enter approve, reject, or edit followed by a full JSON record.')
    print('Deadline: 300 seconds. Default: reject.', flush=True)
    deadline = time.monotonic() + APPROVAL_SECONDS
    ready, _, _ = select.select([sys.stdin], [], [], max(0, deadline-time.monotonic()))
    if not ready or time.monotonic() >= deadline:
        return {'verdict': 'timeout', 'by': 'system:timeout'}
    raw = sys.stdin.readline().strip()
    if time.monotonic() >= deadline:
        return {'verdict': 'timeout', 'by': 'system:timeout'}
    identity = 'local:' + getpass.getuser()
    if raw in ('approve', 'reject'):
        return {'verdict': raw, 'by': identity}
    if raw.startswith('edit '):
        try:
            return {'verdict': 'edit', 'by': identity, 'arguments': json.loads(raw[5:])}
        except ValueError:
            pass
    return {'verdict': 'reject', 'by': identity}


def request_approval(payload: dict, unattended: bool = False) -> dict:
    folder = repo_root() / 'artifacts'
    folder.mkdir(parents=True, exist_ok=True)
    cfg = {'configurable': {'thread_id': uuid.uuid4().hex}}
    with SqliteSaver.from_conn_string(str(folder / 'app_approvals.sqlite')) as saver:
        graph = build(saver)
        paused = graph.invoke({'payload': payload}, cfg)
        if not paused.get('__interrupt__'):
            return {'verdict': 'reject', 'by': 'missing interrupt'}
        decision = _decision(payload, unattended)
        out = graph.invoke(Command(resume=decision), cfg)
        return out['decision']
