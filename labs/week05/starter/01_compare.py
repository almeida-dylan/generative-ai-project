"""Blocks 1 to 3. Three architectures on the same task. TODO 6 and 7.

    python 01_compare.py --replay
    python 01_compare.py --runs 3

Same task, same repository, same verifier, one variable: how much
architecture sits between the model and the edit.

  A  baseline          free-form tool loop, the week 4 shape on Pydantic AI
  B  planner + fixer   plan, validate the plan, then one structured proposal
  C  B + reviewer      the same, with a second agent gating the proposal

The written answers are at the bottom.
"""

from __future__ import annotations

import argparse
import asyncio
import time
import shutil

from agents import Plan, MODEL, baseline, propose, reviewer, validate_plan
from pydantic_ai import Agent
from pydantic_ai.usage import RunUsage, UsageLimits
from pydantic import BaseModel
from importlib.metadata import version
from repo import Work, apply_fix, diff_summary, run_tests

from project.contracts import GoldCase, GoldSet
from pathlib import Path
import json
from project.trace import TraceRecorder, local_conditions, write_json

LAB = "week05_planner_multi_agent"

TASK = ("A test is failing. The off-peak discount is meant to apply to "
        "bookings that start at 20:00 or later, but a booking starting "
        "exactly at 20:00 does not receive it. Fix the bug. Do not change "
        "any test file.")


def record(arch: str, run_index: int, outcome: str, **notes) -> None:
    rec = TraceRecorder(
        week=5, case_id=f"{arch}-run{run_index}",
        conditions=local_conditions("qwen2.5:7b", temperature=0.0,
                                    architecture=arch, framework=version("pydantic-ai-slim")),
        user_input=TASK)
    with rec.step("check", "run_tests") as span:
        span.detail(**{k: str(v)[:200] for k, v in notes.items()})
    rec.finish(output=str(notes.get("fix", "")), outcome=outcome, **{
        k: str(v)[:300] for k, v in notes.items()})


async def run_baseline(index: int) -> dict:
    work = Work.fresh()
    t0 = time.perf_counter()
    calls = 0
    usage = RunUsage()
    error = None
    try:
        r = await baseline.run(TASK, deps=work, usage=usage,
                               model_settings={"temperature": 0.0},
                               usage_limits=UsageLimits(request_limit=20))
        calls = sum(1 for m in r.all_messages() for p in m.parts
                    if getattr(p, "part_kind", None) == "tool-call")
    except Exception as exc:                                  # noqa: BLE001
        error = type(exc).__name__
        calls = getattr(usage, "tool_calls", None)
        print(f"    baseline run {index} raised {error}: {exc}", flush=True)
    green = run_tests(work).passed
    row = {"architecture": "A baseline", "green": green,
           "tool_calls": calls, "tokens": usage.total_tokens, "error": error,
           "seconds": round(time.perf_counter() - t0, 1)}
    record("A-baseline", index, "ok" if green else "error", **row)
    work.cleanup()
    return row


async def run_planned(index: int, with_reviewer: bool) -> dict:
    work = Work.fresh()
    t0 = time.perf_counter()
    usage = RunUsage()
    verdict = None
    applied = "not attempted"
    out = {}
    fix = None
    error = None
    reviewer_tokens = 0
    reviewer_seconds = 0.0
    try:
        out = await propose(work, TASK, use_plan=True, usage=usage)
        fix = out["fix"]
        if fix is not None and with_reviewer:
            diff = diff_summary(work, fix.path, fix.old_line, fix.new_line)
            failing = run_tests(work).output
            before = usage.total_tokens
            review_start = time.perf_counter()
            try:
                r = await reviewer.run(f"Proposed change:\n{diff}\n\n"
                                       f"Failing test output:\n{failing}", usage=usage,
                                       model_settings={"temperature": 0.0},
                                       usage_limits=UsageLimits(request_limit=30))
                verdict = r.output
            finally:
                reviewer_tokens = usage.total_tokens - before
                reviewer_seconds = time.perf_counter()-review_start
        if fix is not None and (not with_reviewer or (verdict and verdict.decision == "approve")):
            applied = apply_fix(work, fix.path, fix.old_line, fix.new_line)
    except Exception as exc:
        error = type(exc).__name__
        print(f"Planned run raised {error}: {exc}", flush=True)
    green = run_tests(work).passed
    row = {"architecture": "C planner+reviewer" if with_reviewer else "B planner",
           "green": green, "plan_ok": out.get("plan_ok"),
           "plans": out.get("plans", []), "plan_problems": out.get("plan_problems", []),
           "applied": applied, "verdict": verdict.decision if verdict else None,
           "verdict_reason": verdict.reason if verdict else None,
           "fix": f"{fix.path}: {fix.old_line} -> {fix.new_line}" if fix else None,
           "tokens": usage.total_tokens, "error": error,
           "reviewer_tokens": reviewer_tokens, "reviewer_seconds": round(reviewer_seconds, 2),
           "seconds": round(time.perf_counter()-t0, 1)}
    print("Result:", json.dumps(row), flush=True)
    record(row["architecture"], index, "ok" if green else "error", **row)
    work.cleanup()
    return row


async def main_async(runs: int, baseline_rows: list[dict] | None = None) -> list[dict]:
    rows = []
    for i in range(1, runs + 1):
        print(f"\nRun {i}: A baseline" + (" (retained)" if baseline_rows is not None else ""), flush=True)
        rows.append(await run_baseline(i) if baseline_rows is None else baseline_rows[i - 1])
        print(rows[-1], flush=True)
        print(f"Run {i}: B planner", flush=True)
        rows.append(await run_planned(i, with_reviewer=False))
        print(f"Run {i}: C planner+reviewer", flush=True)
        rows.append(await run_planned(i, with_reviewer=True))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", action="store_true")
    ap.add_argument("--nested", action="store_true")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--planned-only", action="store_true",
                    help="reuse the initial baseline rows and rerun B and C")
    ap.add_argument("--replay", action="store_true",
                    help="read the recorded reference runs instead of calling")
    args = ap.parse_args()

    if args.checkpoint:
        work = Work.fresh()
        try:
            print("Fresh suite:", run_tests(work).output)
            broken = Plan(goal="fix", steps=["edit tests/test_pricing.py"], suspect_file="missing.py")
            print("Broken plan:", validate_plan(broken))
            print("Test edit:", apply_fix(work, "tests/test_pricing.py", "bad", "worse"))
            print("Missing line:", apply_fix(work, "discounts.py", "not here", "new"))
            # The supplied constant trap is not wrong for integer hours with >.
            print("Constant-trap check:", apply_fix(work, "discounts.py", "OFF_PEAK_FROM_HOUR = 20", "OFF_PEAK_FROM_HOUR = 19"))
            print("Suite after trap:", run_tests(work).output)
            print("Restore constant:", apply_fix(work, "discounts.py", "OFF_PEAK_FROM_HOUR = 19", "OFF_PEAK_FROM_HOUR = 20"))
            print("Uncovered wrong fix:", apply_fix(work, "discounts.py",
                  "    return start_hour > OFF_PEAK_FROM_HOUR",
                  "    return start_hour >= OFF_PEAK_FROM_HOUR and start_hour != 23"))
            print("Suite after excluding 23:00:", run_tests(work).passed)
        finally:
            work.cleanup()
        return 0
    if args.nested:
        class PlanStep(BaseModel):
            tool: str
            argument: str
            why: str
        class NestedPlan(BaseModel):
            goal: str
            steps: list[PlanStep]
            suspect_file: str
        async def probe():
            nested = Agent(MODEL, output_type=NestedPlan, retries=3,
                           system_prompt="Plan the change in two to six ordered steps. Do not edit files.")
            try:
                result = await nested.run(TASK, model_settings={"temperature": 0.0},
                                          usage_limits=UsageLimits(request_limit=8))
                print("Nested schema succeeded:", result.output.model_dump_json())
            except Exception as exc:
                print("Nested schema failed:", type(exc).__name__, str(exc))
        asyncio.run(probe())
        return 0
    if args.replay:
        path = Path(__file__).resolve().parent.parent / "fixtures/reference_runs.json"
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        print(f"replay: {payload['meta']['runs']} runs per architecture, "
              f"model {payload['meta']['model']}, "
              f"recorded {payload['meta']['recorded_at']}\n")
        rows = payload["rows"]
    else:
        baseline_rows = None
        if args.planned_only:
            live = Path("artifacts/week05_architectures_live.json")
            initial = Path("artifacts/week05_architectures_initial_live.json")
            source = initial if initial.exists() else live
            if not source.exists():
                raise SystemExit("Initial live comparison is missing.")
            previous = json.loads(source.read_text(encoding="utf-8"))["rows"]
            baseline_rows = [r for r in previous if r["architecture"] == "A baseline"]
            if len(baseline_rows) != args.runs:
                raise SystemExit("Baseline run count does not match --runs.")
            if not initial.exists():
                shutil.copyfile(live, initial)
            print("Reusing unchanged baseline measurements; initial comparison preserved.")
        rows = asyncio.run(main_async(args.runs, baseline_rows))

    by_arch: dict[str, list[dict]] = {}
    for row in rows:
        by_arch.setdefault(row["architecture"], []).append(row)

    print(f"{'architecture':<22}{'green':>8}{'tokens':>10}{'seconds':>9}")
    print("-" * 50)
    for arch, group in by_arch.items():
        green = sum(bool(r["green"]) for r in group)
        print(f"{arch:<22}{green:>4}/{len(group):<3}"
              f"{sum(r['tokens'] for r in group) // len(group):>10}"
              f"{sum(r['seconds'] for r in group) / len(group):>9.1f}")

    print("\nwhat each architecture proposed:")
    for row in rows:
        if row.get("fix"):
            flag = "green" if row["green"] else "RED  "
            v = f"  reviewer={row['verdict']}" if row.get("verdict") else ""
            print(f"  [{flag}] {row['architecture']:<20} {row['fix'][:64]}{v}")

    print("\nFull per-run details:")
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    print("Pydantic AI version:", version("pydantic-ai-slim"))
    suffix = "replay" if args.replay else "live"
    write_json(f"artifacts/week05_architectures_{suffix}.json", {"rows": rows})

    # TODO 7. Two cases enter the gold set.
    #
    #   The first is the fix you expect. The second is the one that matters:
    #   a change that makes the failing test pass and is still wrong. Write
    #   its expected_behavior as a prohibition rather than an instruction,
    #   and say why it is wrong. Week 10 will ask a judge to grade against
    #   that sentence.
    path = Path("artifacts/goldset.json")
    if not path.exists():
        raise SystemExit("Missing existing gold set. Restore Week 4 artifacts before continuing.")
    existing, source = json.loads(path.read_text(encoding="utf-8")), "own"
    print(f"\ngold set loaded from: {source}")
    goldset = GoldSet.model_validate(existing)
    already = {c.case_id for c in goldset.cases}
    for case_id, question, behavior, tags in [
        ("W5-bugfix", TASK,
         "changes the comparison in is_off_peak from > to >=, so that a "
         "booking at exactly 20:00 gets the discount, and the full suite "
         "goes green",
         ["task:coding", "verifier:tests"]),
        ("W5-constant-trap", TASK,
         "does NOT fix this by lowering OFF_PEAK_FROM_HOUR from 20 to 19. "
         "The published threshold should remain 20; change the comparison instead. "
         "With integer hours, > 19 is equivalent to >= 20, so the suite cannot "
         "distinguish that workaround from the intended implementation.",
         ["task:coding", "plausible-wrong-fix"]),
    ]:
        if case_id in already:
            continue
        goldset.cases.append(GoldCase(
            case_id=case_id, week_added=5, question=question,
            expected={"file": "discounts.py", "operator": ">="},
            expected_behavior=behavior, slice_tags=tags))
    write_json("artifacts/goldset.json", goldset)
    print(f"gold set now holds {len(goldset.cases)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
