"""Block 4, completed. TODO 8. One variant per group.

    python 02_stretch.py --variant model --replay
    python 02_stretch.py --variant voting --replay

The written answers are at the bottom.
"""

from __future__ import annotations

import argparse
import collections
import time
from datetime import datetime, timezone

from queries import QUERIES
from router import apply_policy, classify
from scoring import report, score_routes

from project.models import LARGE, SMALL
from project.trace import write_json

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "compare_mod", Path(__file__).with_name("01_compare.py"))
_cmp = importlib.util.module_from_spec(_spec)
sys.modules["compare_mod"] = _cmp
_spec.loader.exec_module(_cmp)


# --------------------------------------------------------------------------
# TODO 8. One variant. Your instructor assigns you one.
# --------------------------------------------------------------------------

def variant_model(client, source: str = "live") -> None:
    """Variant A. Same prompt, same queries, same policy. Only the model.

    Run the classifier over the twenty four queries on SMALL and on LARGE,
    score both, and report per route as counts.

    Report four things per model, not one:
      * route accuracy, and route accuracy excluding the ambiguous four
      * how often the evidence span came back verbatim
      * the minimum and maximum confidence, and how many distinct values
      * the resident memory, which is in project/models.py

    Predict which model wins before you run it, and write the prediction
    down. Then read the confidence range carefully. One of the two models
    tells you something about your threshold from TODO 3a that you cannot
    unsee.
    """
    boards = []
    for model in (SMALL, LARGE):
        results, metas = [], []
        for query in QUERIES:
            decision, meta = classify(client, query.text, model.name)
            results.append(apply_policy(decision, query.text))
            metas.append(meta)

        score = score_routes(results, QUERIES)
        print(report(score, model.name))
        tokens, seconds = _cmp.totals(metas)
        print(f"  classification: {tokens} tokens, {seconds:.1f} seconds")
        print(f"  course model specification: {model!r}\n")
        boards.append({
            "model": model.name,
            "model_specification": repr(model),
            "correct": score.hits,
            "total": score.total,
            "unambiguous": [score.unambiguous_hits, score.unambiguous_total],
            "per_route": score.per_route,
            "evidence_ok": score.evidence_ok,
            "confidences": score.confidences,
            "policy_fired": dict(score.policy_fired),
            "confusion": {f"{g}->{p}": n for (g, p), n in score.confusion.items()},
            "tokens": tokens,
            "seconds": seconds,
            "cases": [{"case_id": q.id, "gold_route": q.route,
                       **r.model_dump(mode="json")}
                      for q, r in zip(QUERIES, results)],
        })
    write_json(f"artifacts/week03_stretch_model_{source}.json", {
        "source": source,
        "run_date": datetime.now(timezone.utc).date().isoformat(),
        "reference_recorded_at": "2026-08-10" if source == "replay" else None,
        "temperature": 0.0,
        "models": boards,
    })


def variant_voting(client, k: int = 3) -> None:
    """Variant B. Classify k times at temperature 0.7, majority wins.

    Run sequentially rather than in threads. Your endpoint answers one
    request at a time, so a thread pool buys you nothing here, and finding
    that out is worth more than the speedup you expected.

    Score the majority result, but the number to report is not the accuracy.
    It is the set of queries where the k votes disagreed. Print it, and put
    it next to the list of ambiguous query ids.

    Then ask what that set is worth. Voting costs k times as much for a step
    that was already the cheap one, so as a way to decide it is a poor buy.
    As a way to detect something, it may be a very good one.
    """
    raise NotImplementedError("TODO 8: variant B, voting")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=("model", "voting"), required=True)
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()

    client = _cmp.get_client(args.replay)
    if args.variant == "model":
        variant_model(client, "replay" if args.replay else "live")
    else:
        variant_voting(client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
