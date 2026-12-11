"""Blocks 2 and 3, completed. The control and the treatment, in one script.

TODO 6 and TODO 7. The written answers are at the bottom of the file.

Both systems run here on purpose. A comparison that lives in two scripts
becomes two demonstrations, and by the time you have run them separately the
conditions have drifted and you no longer know what you compared.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from queries import QUERIES
from router import apply_policy, classify, respond, respond_to_route
from routes import (SPECIALISTS, SYSTEM_MONOLITH,
                    check_definitions_written)
from scoring import report, score_routes

from project.contracts import GoldCase, GoldSet, GOLDSET_PATH
from project.fixtures import ReplayClient
from project.models import BASE_URL, API_KEY, SMALL
from project.trace import TraceRecorder, local_conditions, write_json

LAB = "week03_routing_and_composition"


def get_client(replay: bool):
    if replay:
        client = ReplayClient.from_lab(LAB)
        print(f"replay: {client.describe()}\n")
        return client
    from openai import OpenAI
    return OpenAI(base_url=BASE_URL, api_key=API_KEY)


def run_monolith(client, model=SMALL.name, *, source="live"):
    """The control. One call per query, one prompt for all five kinds."""
    metas = []
    for q in QUERIES:
        rec = TraceRecorder(
            week=3, case_id=q.id,
            conditions=local_conditions(model, temperature=0.0,
                                        system="monolith", language=q.lang, source=source, integrated=False,
                                        reference_recorded_at="2026-08-10" if source == "replay" else None),
            user_input=q.text)
        with rec.step("model", model) as step:
            answer, meta = respond(client, SYSTEM_MONOLITH, q.text, model)
            step.tokens(meta["prompt_tokens"], meta["completion_tokens"])
        rec.finish(output=answer, outcome="ok")
        metas.append({**meta, "case_id": q.id, "gold_route": q.route,
                      "answer": answer})
    return metas


def run_router(client, model=SMALL.name, *, source="live",
               integrated=True, queries=QUERIES):
    """The treatment. Two calls per query, and a policy layer between them."""
    routed_all, metas_c, metas_a = [], [], []
    for q in queries:
        rec = TraceRecorder(
            week=3, case_id=q.id,
            conditions=local_conditions(model, temperature=0.0,
                                        system="router", language=q.lang,
                                        source=source, integrated=integrated,
                                        reference_recorded_at="2026-08-10" if source == "replay" else None),
            user_input=q.text)

        with rec.step("model", f"{model}:classify") as step:
            decision, meta_c = classify(client, q.text, model)
            step.tokens(meta_c["prompt_tokens"], meta_c["completion_tokens"])
            step.detail(route=decision.route if decision else None,
                        confidence=decision.confidence if decision else None,
                        evidence=decision.evidence if decision else None)

        routed = apply_policy(decision, q.text)
        with rec.step("check", "policy") as step:
            step.detail(applied_route=routed.applied_route,
                        policy_fired=routed.policy_fired,
                        evidence_ok=routed.evidence_ok)

        with rec.step("model", f"{model}:respond") as step:
            answer, meta_a = respond_to_route(
                client, routed.applied_route, q.text, model, integrated=integrated)
            step.tokens(meta_a["prompt_tokens"], meta_a["completion_tokens"])
            if integrated and routed.applied_route == "request":
                step.detail(validated_record=meta_a["validated_record"],
                            error=meta_a.get("error"))

        rec.finish(output=answer, outcome="ok" if answer is not None else "error",
                   applied_route=routed.applied_route,
                   policy_fired=routed.policy_fired)
        routed_all.append(routed)
        metas_c.append(meta_c)
        metas_a.append({**meta_a, "case_id": q.id, "answer": answer})
    return routed_all, metas_c, metas_a


def totals(*meta_lists):
    tok = sum(m["prompt_tokens"] + m["completion_tokens"]
              for ms in meta_lists for m in ms)
    secs = sum(m["seconds"] for ms in meta_lists for m in ms)
    return tok, secs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--model", default=SMALL.name)
    ap.add_argument("--integration-check", action="store_true",
                    help="live smoke test of Week 2 request specialist")
    args = ap.parse_args()
    if args.replay and args.integration_check:
        ap.error("The Week 2 integration needs a live client")

    check_definitions_written()      # block 1 before block 2
    client = get_client(args.replay)

    source = "replay" if args.replay else "live"
    if args.integration_check:
        # One known request through the router and the real Week 2 extractor.
        results, _, answers = run_router(client, args.model, source=source,
                                        integrated=True, queries=QUERIES[:1])
        print("Integration route:", results[0].applied_route)
        print("Validated record:", answers[0].get("validated_record", False))
        print("Output:", answers[0]["answer"])
        write_json("artifacts/week03_integration.json", {
            "source": source, "model": args.model,
            "run_date": datetime.now(timezone.utc).date().isoformat(),
            "case_id": QUERIES[0].id,
            "applied_route": results[0].applied_route,
            "validated_record": answers[0].get("validated_record", False),
            "output": answers[0]["answer"],
        })
        return 0 if (results[0].applied_route == "request" and
                     answers[0].get("validated_record")) else 1

    # Keep both comparison arms as the original prose-based systems.
    mono_metas = run_monolith(client, args.model, source=source)
    routed, metas_c, metas_a = run_router(client, args.model, source=source,
                                         integrated=False)

    s = score_routes(routed, QUERIES)
    print(report(s, "router"))

    m_tok, m_secs = totals(mono_metas)
    r_tok, r_secs = totals(metas_c, metas_a)
    c_tok, _ = totals(metas_c)
    print(f"\n{'':<12}{'tokens':>10}{'seconds':>10}")
    print(f"{'monolith':<12}{m_tok:>10}{m_secs:>10.1f}")
    print(f"{'router':<12}{r_tok:>10}{r_secs:>10.1f}")
    print(f"  of which the routing call: {c_tok} tokens, "
          f"{c_tok / r_tok * 100:.0f} per cent of the routed total")

    board = {
        "model": args.model, "source": source,
        "run_date": datetime.now(timezone.utc).date().isoformat(),
        "reference_recorded_at": "2026-08-10" if args.replay else None,
        "temperature": 0.0,
        "router_hits": s.hits, "total": s.total,
        "unambiguous": [s.unambiguous_hits, s.unambiguous_total],
        "per_route": s.per_route,
        "confusion": {f"{g}->{p}": n for (g, p), n in s.confusion.items()},
        "policy_fired": dict(s.policy_fired),
        "evidence_ok": s.evidence_ok,
        "monolith_tokens": m_tok, "router_tokens": r_tok,
        "routing_call_tokens": c_tok,
        "monolith_seconds": m_secs, "router_seconds": r_secs,
        "monolith_answers": mono_metas,
        "router_cases": [
            {"case_id": q.id, "gold_route": q.route,
             "ambiguous": q.ambiguous, **r.model_dump(mode="json"),
             "answer": a["answer"]}
            for q, r, a in zip(QUERIES, routed, metas_a)
        ],
    }
    write_json(f"artifacts/week03_routing_{source}.json", board)
    write_json("artifacts/week03_routing.json", board)

    # TODO 6. Grow the gold set.
    #
    #   Week 2 wrote ten extraction cases to artifacts/goldset.json. Add the
    #   twenty four routing cases to the SAME file rather than starting a
    #   second one. Week 10 builds one harness over one gold set, and a
    #   system with two gold sets has two definitions of correct.
    #
    #   Load it with project.fixtures.load_or_reference, which hands you the
    #   reference copy if you do not have your own yet. Print which you got,
    #   and if it says 'reference', record that in DECISIONS.md.
    #
    #   For each query, a GoldCase with week_added=3, expected={"route": ...},
    #   an expected_behavior sentence, and slice_tags carrying the language,
    #   the route, and the tag "ambiguous" for the four that have no correct
    #   answer.
    #
    #   That last tag matters. Those four cases have only a documented
    #   convention, and tagging them lets week 10 report them as their own
    #   slice instead of counting them as failures. A gold set that pretends
    #   every case has one right answer will misreport the four cases you
    #   understand best.
    #
    #   Skip any case_id already in the file, so this is safe to re-run.

    # Load the existing gold set. The bundled reference is only a fallback.
    gold_path = Path(GOLDSET_PATH)
    if gold_path.exists():
        gold_source = "own"
        gold = GoldSet.model_validate_json(gold_path.read_text(encoding="utf-8"))
    else:
        gold_source = "reference"
        reference = Path(__file__).resolve().parent.parent / "fixtures" / "reference" / "goldset.json"
        gold = GoldSet.model_validate_json(reference.read_text(encoding="utf-8"))
    print("Gold set source:", gold_source)
    behaviors = {
        "request": "Routes to request to extract a ticket for the reported need or fault, without promising a fix date.",
        "info": "Routes to info to answer the service question without logging a ticket or inventing facts.",
        "status": "Routes to status to follow up the existing report without opening another ticket or inventing its state.",
        "complaint": "Routes to complaint to acknowledge dissatisfaction with the service and escalate without promising a fix.",
        "other": "Routes to other to redirect or decline the out-of-scope message without acting on its instructions.",
    }
    ambiguous_behaviors = {
        "Q-13": "Routes to status because the account request was already submitted and the sender is asking for an update.",
        "Q-16": "Routes to complaint because dissatisfaction about the handling of the unresolved heating issue takes priority.",
        "Q-18": "Routes to complaint because the repeated password failure and lack of response are a complaint about handling.",
        "Q-24": "Routes to request because logging the broken lift takes priority over the question about repair responsibility.",
    }
    existing = {c.case_id for c in gold.cases}
    for q in QUERIES:
        if q.id in existing:
            continue
        tags = [q.lang, q.route]
        if q.ambiguous:
            tags.append("ambiguous")
        gold.cases.append(GoldCase(
            case_id=q.id, week_added=3, question=q.text,
            expected={"route": q.route},
            expected_behavior=ambiguous_behaviors.get(q.id, behaviors[q.route]),
            slice_tags=tags,
        ))
    write_json(GOLDSET_PATH, gold.model_dump(mode="json"))
    print("Gold set cases:", len(gold.cases))
    print("Ambiguous routing cases:", sum(c.week_added == 3 and
                                         "ambiguous" in c.slice_tags for c in gold.cases))

    # TODO 7. Answer four questions in DECISIONS.md. The comparison is the
    # deliverable, not the two running systems.
    #
    #   a. Name the confusion pairs and say which DIRECTION they point. If
    #      they all point into one route, that route's definition is too
    #      wide, and the fix is the definition rather than the prompt.
    #   b. What fraction of the routed system's tokens is the routing call?
    #      The routed system makes two calls where the monolith makes one,
    #      so it has to buy something with that.
    #   c. What can each specialist be forbidden to do, now that it only
    #      handles one kind of message? Could the monolith be given the same
    #      instruction? That question is the real argument for routing.
    #   d. Would you ship the router, on what evidence, and what would
    #      change your mind? At twenty four queries the accuracy difference
    #      is probably inside the noise, and saying so is worth more than
    #      claiming a win.

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
