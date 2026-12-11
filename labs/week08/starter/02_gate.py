"""Block 3: durable approval, edited arguments, timeout and duplicate proof.

Each invocation opens the SQLite checkpoint in a new process. The duplicate
experiment uses its own database and file, never the ordinary approval run.
"""
from __future__ import annotations

import argparse
import json
import math
import time

from faults import FaultPlan
from graph import build, initial
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from project.trace import repo_root, write_json

CASE = "RB-2026-0042"


def show(graph, cfg):
    snap = graph.get_state(cfg)
    print(f"    next node:    {snap.next}")
    print(f"    side effects: {snap.values.get('side_effects')}")
    print(f"    events:       {snap.values.get('events')}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["start", "resume", "wait"])
    parser.add_argument("verdict", nargs="?", choices=["approve", "reject", "edit"])
    parser.add_argument("--timeout", type=float, default=300.0,
                        help="Approval deadline in seconds (start only)")
    parser.add_argument("--duplicate-demo", action="store_true")
    args = parser.parse_args()
    if args.timeout <= 0 or not math.isfinite(args.timeout):
        parser.error("--timeout must be positive and finite")
    if args.mode == "resume" and args.verdict is None:
        parser.error("resume requires a verdict")
    if args.mode != "resume" and args.verdict is not None:
        parser.error("verdict is only for resume")

    folder = repo_root() / "artifacts"
    folder.mkdir(parents=True, exist_ok=True)
    suffix = "_duplicate" if args.duplicate_demo else ""
    db = folder / f"week08_runs{suffix}.sqlite"
    pending = folder / f"week08_pending{suffix}.json"
    log = folder / "week08_duplicate_writes.txt" if args.duplicate_demo else None
    cfg = {"configurable": {"thread_id": CASE}}
    if args.mode == "start":
        # Reset only the selected demonstration, not previous decision records.
        for path in (db, pending, log):
            if path is not None:
                path.unlink(missing_ok=True)
    elif not db.exists() or not pending.exists():
        raise SystemExit("Nothing is paused. Run start first.")

    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build(FaultPlan.parse(""), saver, duplicate_log=log)
        if args.mode == "start":
            out = graph.invoke(initial(CASE, "parking vignette"), cfg)
            payload = out["__interrupt__"][0].value
            data = {"deadline": time.time() + args.timeout, "payload": payload}
            pending.write_text(json.dumps(data, indent=2), encoding="utf-8")
            print("  PAUSED at the gate")
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            print(f"    approval deadline: {args.timeout:g} seconds")
            show(graph, cfg)
            if log is not None:
                print(f"    external writes so far: {len(log.read_text().splitlines())}")
            print("  Process can exit; resume in a separate invocation.")
            return 0

        before = graph.get_state(cfg)
        if not before.next:
            raise SystemExit("Nothing is paused. Run start first.")
        data = json.loads(pending.read_text(encoding="utf-8"))
        deadline = data["deadline"]
        if args.mode == "wait":
            # This process is the timeout watcher. It needs no human input.
            while time.time() < deadline:
                time.sleep(min(0.2, max(0, deadline - time.time())))
        expired = time.time() >= deadline
        verdict = "timeout" if expired else args.verdict
        by = "system:timeout" if expired else "a.muller"
        resume = {"verdict": verdict, "by": by}
        if verdict == "edit":
            resume["arguments"] = {"fee": {"fee_eur": 55.0, "period": "year"}}
        print(f"  Resuming from another process; paused at {before.next}")
        if expired:
            print("  Approval deadline expired: rejecting submission.")
        out = graph.invoke(Command(resume=resume), cfg)
        print(f"    submitted: {out.get('submitted')}")
        print(f"    decision:  {out.get('decision')}")
        print(f"    fee now:   {out.get('fee')}")
        show(graph, cfg)
        original = data["payload"]["arguments"]
        final = {"topic": before.values["topic"], "fee": out.get("fee")}
        record = {"case_id": CASE, "verdict": verdict, "by": by,
                  "submitted": out.get("submitted"), "decision": out.get("decision"),
                  "original_arguments": original, "arguments": final,
                  "changes": {key: {"before": original.get(key), "after": value}
                              for key, value in final.items() if original.get(key) != value},
                  "evidence": data["payload"]["evidence"], "events": out.get("events"),
                  "deadline": deadline}
        assert out.get("submitted") is (verdict in ("approve", "edit"))
        assert out.get("decision") == verdict
        if verdict == "edit":
            assert out["fee"] == resume["arguments"]["fee"]
        if log is not None:
            actual = len(log.read_text(encoding="utf-8").splitlines())
            recorded = out["side_effects"].count("WROTE_ABOVE_INTERRUPT")
            print(f"    external writes: {actual}; recorded state: {recorded}")
            assert (actual, recorded) == (2, 1)
            record["duplicate_demo"] = {"external_writes": actual, "state_writes": recorded}
        name = f"artifacts/week08_approval_{'duplicate' if log else verdict}.json"
        write_json(name, record)
        write_json("artifacts/week08_approval.json", record)
        pending.unlink(missing_ok=True)
        print(f"  PASS: {verdict}; decision record written to {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
