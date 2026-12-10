"""Block 2. The zero-shot baseline, scored per field.

    python 01_zero_shot.py --replay     # the shipped recording, instant
    python 01_zero_shot.py              # your own model, about 45 seconds

Develop your scorer against `--replay`. The recording holds every model
answer for both variants, so your scorer runs in well under a second and you
can iterate on it properly instead of waiting forty-five seconds to find out
you compared the wrong field.

The recording contains real failures, because the model really does make
them. If your scorer reports forty out of forty, your scorer does nothing.

One TODO marker here. TODO 1 to 4 live in extractor.py and scoring.py, and
this file will not run until they are done.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone

from documents import DOCS, GOLD
from extractor import (PROMPT_VERSION, SYSTEM_ZERO_SHOT, SMALL, get_client,
                       run_variant)

from project.trace import write_json
from project.contracts import GoldCase, GoldSet
from project.prices import PRICE_DATE, estimate


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()

    source = "replay" if args.replay else "live"
    client = get_client(args.replay)
    board, records, metas = run_variant(client, SYSTEM_ZERO_SHOT,
                                        "zero-shot", DOCS, GOLD, source=source)

    if board.failures:
        print("failures worth reading:")
        for doc_id, fieldname, note in board.failures[:10]:
            print(f"  {doc_id}  {fieldname:<9} {note}")

    input_tokens = sum(m["prompt_tokens"] for m in metas)
    output_tokens = sum(m["completion_tokens"] for m in metas)
    cost_per_thousand = estimate(input_tokens, output_tokens, tier="small").total * 1000 / len(DOCS)
    print(f"Input tokens: {input_tokens}; output tokens: {output_tokens}")
    print(f"Estimated small-tier cost per 1000 calls: {cost_per_thousand:.5f} EUR "
          f"(price list {PRICE_DATE}; estimate, not a measurement)")

    write_json("artifacts/week02_zero_shot.json", {
        "variant": "zero-shot",
        "prompt_version": PROMPT_VERSION,
        "hits": board.hits, "total": board.total, "invalid": board.invalid,
        "source": source,
        "model": SMALL.name,
        "run_date": datetime.now(timezone.utc).date().isoformat(),
        "reference_recorded_at": "2026-08-10" if args.replay else None,
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "estimated_eur_per_1000_calls": cost_per_thousand,
        "price_list_date": PRICE_DATE,
        "failures": board.failures,
    })

    # TODO 7. Write the gold set into the project spine.
    #
    #   Build a GoldSet out of the ten documents and their annotations and
    #   write it to artifacts/goldset.json with
    #   project.trace.write_json(...).
    #
    #   For each document, one GoldCase with:
    #     case_id           the document id
    #     week_added        2
    #     question          the document text
    #     expected          the gold annotation, as a dict
    #     expected_behavior one sentence a colleague could grade against.
    #                       "extracts category access and urgency standard,
    #                       with no due date because the message only says
    #                       'before the end of the month'" is a good one.
    #                       "works" is not.
    #     slice_tags        at least the language, so week 10 can report per
    #                       language instead of as one average
    #
    #   This is not busywork and it is not for today. Week 3 adds route
    #   labels to this file, week 7 adds retrieval questions, and week 10
    #   builds the evaluation harness on whatever is in it by then. Ten
    #   careful cases now is the cheapest week 10 you will ever have.
    #
    #   Then run: python -m project.verify

    date_reasons = {'REQ-01': 'the appointment is only described as tomorrow',
     'REQ-02': 'the council deadline is explicitly 15/09/2026',
     'REQ-03': 'no calendar deadline is stated',
     'REQ-04': 'immediate action is requested without a calendar date',
     'REQ-05': 'the end of the month is a relative expression',
     'REQ-06': 'the next billing cycle is not a stated calendar date',
     'REQ-07': 'the meeting date is explicitly 1 October 2026',
     'REQ-08': 'today is a relative expression rather than a calendar date',
     'REQ-09': 'no deadline is stated',
     'REQ-10': 'the end of the month is only a relative expression'}
    cases = []
    for doc in DOCS:
        gold = GOLD[doc.id]
        date_text = f"due date {gold.due_date}" if gold.due_date else "no due date (null)"
        behavior = (
            f"Extracts category {gold.category} and urgency {gold.urgency}, "
            f"with {date_text} because {date_reasons[doc.id]}, and copies a "
            "non-empty verbatim span supporting the urgency decision."
        )
        cases.append(GoldCase(
            case_id=doc.id,
            week_added=2,
            question=doc.text,
            expected=asdict(gold),
            expected_behavior=behavior,
            slice_tags=[doc.lang],
        ))

    write_json("artifacts/goldset.json", GoldSet(cases=cases).model_dump(mode="json"))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
