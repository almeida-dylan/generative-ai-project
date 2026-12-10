"""Week 5 homework: compare three architectures on discount refactoring.

Each run starts from an independent copy with the Task A bug corrected.
The original toyrepo and Task A results are never modified.
"""
from __future__ import annotations

import argparse
import ast
import asyncio
import difflib
import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from repo import Work, apply_fix, run_tests

FILES = ("discounts.py", "pricing.py", "report.py")
RATES = {"RESIDENT_RATE": 0.10, "OFF_PEAK_RATE": 0.20,
         "CLUB_RATE": 0.15, "MAX_TOTAL_DISCOUNT": 0.30}
MAX_EDITS = 18
TASK = ("Refactor the discount rates so the four named constants in "
        "discounts.py are the single source of truth. Remove duplicate "
        "numeric rates in discount functions and duplicate percentage "
        "labels in pricing.py and report.py. Preserve public behavior, "
        "the published rates, and the test suite. Do not edit tests. "
        "The existing 20:00 bug has already been corrected for this task. "
        "Passing the existing tests is necessary but does not by itself "
        "complete the refactoring. Run the tests and refactor check.")


def fresh() -> Work:
    work = Work.fresh()
    status = apply_fix(work, "discounts.py",
                       "    return start_hour > OFF_PEAK_FROM_HOUR",
                       "    return start_hour >= OFF_PEAK_FROM_HOUR")
    if status != "applied" or not run_tests(work).passed:
        work.cleanup()
        raise RuntimeError("Task B requires a fresh, green starting copy.")
    return work


def refactor_check(work: Work) -> list[str]:
    """Check literal duplication and whether all consumers use the rates."""
    problems = []
    for path in FILES:
        try:
            tree = ast.parse(work.read(path))
        except SyntaxError:
            problems.append(f"{path}: invalid Python")
            continue
        allowed = set()
        if path == "discounts.py":
            for name, value in RATES.items():
                definitions = [n for n in tree.body if isinstance(n, ast.Assign)
                               and any(isinstance(t, ast.Name) and t.id == name
                                       for t in n.targets)]
                if (len(definitions) != 1 or
                        not isinstance(definitions[0].value, ast.Constant) or
                        definitions[0].value.value != value):
                    problems.append(f"{path}: preserve one definition of {name}")
                else:
                    allowed.add(id(definitions[0].value))
        for n in ast.walk(tree):
            if not isinstance(n, ast.Constant) or id(n) in allowed:
                continue
            if type(n.value) is float and n.value in RATES.values():
                problems.append(f"{path}:{n.lineno}: duplicated numeric rate")
            if isinstance(n.value, str) and re.search(r"(?<!\d)(10|15|20|30)\s*%", n.value):
                problems.append(f"{path}:{n.lineno}: hardcoded percentage label")
    if problems:
        return problems
    # Change rates only in a separate Python process, before consumer imports.
    # This catches a cosmetic refactor that does not propagate changed rates.
    probe = '''
import discounts as d
from booking import Booking
d.RESIDENT_RATE = 0.11
d.OFF_PEAK_RATE = 0.21
d.CLUB_RATE = 0.16
d.MAX_TOTAL_DISCOUNT = 0.31
import pricing as p
import report as r
b = Booking(hours=2, resident=True, club=True, start_hour=22)
checks = [
    (abs(d.resident_discount(b) - 0.11) < 1e-8, "resident discount"),
    (abs(d.off_peak_discount(b) - 0.21) < 1e-8, "off-peak discount"),
    (abs(d.club_discount(b) - 0.16) < 1e-8, "club discount"),
    (abs(d.total_discount(b) - 0.31) < 1e-8, "discount cap"),
    (all(x in p.discount_summary(b) for x in ("11%", "21%", "16%", "31%")), "pricing labels"),
    (all(x in " ".join(r.applied_labels(b)) for x in ("11%", "21%", "16%")), "report labels"),
    (r.RATE_LABELS.get("cap") == "31%", "report cap label"),
]
import json
print(json.dumps([name for ok, name in checks if not ok]))
'''
    try:
        result = subprocess.run([sys.executable, "-B", "-c", probe],
                                cwd=work.root, capture_output=True, text=True,
                                timeout=15)
        if result.returncode:
            return ["Rate propagation check could not run."]
        return [f"Changed rate did not propagate: {x}"
                for x in json.loads(result.stdout.strip())]
    except (subprocess.TimeoutExpired, ValueError):
        return ["Rate propagation check failed to complete."]


@dataclass
class Edits:
    work: Work
    attempts: int = 0
    applied: int = 0

    def read(self, path: str) -> str:
        if path not in FILES and path != "booking.py":
            return "ERROR: choose one of the source modules."
        return "\n".join(f"{i:>3}: {line}" for i, line in
                         enumerate(self.work.read(path).splitlines(), 1))

    def replace(self, path: str, line_number: int, replacement: str) -> str:
        if self.attempts >= MAX_EDITS:
            return "REFUSED: edit budget exhausted."
        self.attempts += 1
        if path not in FILES:
            return "REFUSED: only the three discount consumers are editable."
        lines = self.work.read(path).splitlines()
        if not 1 <= line_number <= len(lines) or not replacement.strip():
            return "REFUSED: invalid line number or empty replacement."
        if "\n" in replacement or "\r" in replacement:
            return "REFUSED: one line only."
        old = lines[line_number - 1]
        # Task B edits preserve the indentation of the selected source line.
        # apply_fix still checks the exact full old line and its uniqueness.
        prefix = old[:len(old) - len(old.lstrip(" \t"))]
        new = prefix + replacement.lstrip(" \t")
        status = apply_fix(self.work, path, old, new)
        self.applied += int(status == "applied")
        if status == "applied":
            for cache in self.work.root.rglob("__pycache__"):
                shutil.rmtree(cache, ignore_errors=True)
        return status


def precheck() -> None:
    work = fresh()
    try:
        print("Task B starting tests:", run_tests(work).ran, "passed:", run_tests(work).passed)
        problems = refactor_check(work)
        print("Initial refactor problems:", len(problems))
        print("\n".join(problems))
        if not problems:
            raise RuntimeError("Refactor verifier must reject the unrefactored copy.")
    finally:
        work.cleanup()


def make_agents():
    global RunContext
    from pydantic import BaseModel
    from pydantic_ai import Agent, RunContext, PromptedOutput
    from agents import MODEL, Plan, validate_plan

    class RefactorPlan(BaseModel):
        goal: str
        steps: list[str]
        files: list[str]

    class LineBatch(BaseModel):
        line_numbers: list[int]
        replacements: list[str]

    class Review(BaseModel):
        decision: str
        reason: str

    baseline = Agent(MODEL, deps_type=Edits, system_prompt=(
        "You refactor a small Python repository using the available tools. "
        "Read numbered source lines, replace one line at a time, and run "
        "the tests and refactor check. Do not stop merely because tests pass. "
        "Use the existing named rate constants. Preserve indentation and behavior. "
        "Stop when both checks pass or no further safe edit is possible."))

    @baseline.tool
    def list_files(ctx: RunContext[Edits]) -> list[str]:
        """List the source modules."""
        return list(FILES) + ["booking.py"]

    @baseline.tool
    def read_file(ctx: RunContext[Edits], path: str) -> str:
        """Read source with one-based line numbers."""
        return ctx.deps.read(path)

    @baseline.tool
    def replace_line(ctx: RunContext[Edits], path: str, line_number: int,
                     replacement: str) -> str:
        """Replace one numbered line, preserving indentation; no test edits."""
        return ctx.deps.replace(path, line_number, replacement)

    @baseline.tool
    def run_the_tests(ctx: RunContext[Edits]) -> str:
        """Run all sixteen existing tests."""
        return run_tests(ctx.deps.work).output

    @baseline.tool
    def check_refactor(ctx: RunContext[Edits]) -> list[str]:
        """Check for duplicated rates and rate propagation; empty means pass."""
        return refactor_check(ctx.deps.work)

    planner = Agent(MODEL, output_type=PromptedOutput(RefactorPlan), retries=3,
                    system_prompt=("Return a JSON object with goal, steps and files. "
                    "Plan two to six short ordered steps. Include 'Run the tests'. "
                    "List all three affected source files, in the intended order. "
                    "Do not edit tests."))
    fixer = Agent(MODEL, output_type=PromptedOutput(LineBatch), retries=3,
                  system_prompt=("Propose single-line replacements for the numbered "
                  "file supplied. Return JSON with line_numbers (integers) and "
                  "replacements (strings), equal-length arrays in matching order. "
                  "At most six distinct lines. Do not insert or delete lines. "
                  "The executor preserves existing indentation. Use named "
                  "constants rather than duplicated rates. Keep the public API."))
    reviewer = Agent(MODEL, output_type=PromptedOutput(Review), retries=3,
                     system_prompt=("Independently review a proposed refactoring "
                     "diff and its verification output. Approve only changes "
                     "that preserve published rates and centralize the values, "
                     "with passing tests and refactor check. Return decision "
                     "'approve' or 'reject' and a reason. Do not edit files."))

    def validate(plan):
        ok, problems = validate_plan(Plan(goal=plan.goal, steps=plan.steps,
                                          suspect_file=plan.files[0] if plan.files else ""))
        if sorted(plan.files) != sorted(FILES):
            problems.append("list each of the three affected files exactly once")
        return not problems, problems

    return baseline, planner, fixer, reviewer, validate


async def experiment(arch, index, agents):
    from pydantic_ai.usage import RunUsage, UsageLimits
    from project.trace import TraceRecorder, local_conditions
    from importlib.metadata import version

    baseline, planner, fixer, reviewer, validate = agents
    work = fresh()
    edits = Edits(work)
    before = {p: work.read(p) for p in FILES}
    usage = RunUsage()
    t0 = time.perf_counter()
    row = {"architecture": arch, "run": index, "plan": None, "plan_problems": [],
           "verdict": None, "verdict_reason": None, "reviewer_tokens": 0,
           "reviewer_seconds": 0.0, "error": None, "edit_results": []}
    settings = {"temperature": 0.0}
    limits = UsageLimits(request_limit=30)
    try:
        try:
            if arch == "A baseline":
                await baseline.run(TASK, deps=edits, usage=usage,
                                   model_settings=settings, usage_limits=limits)
            else:
                source = "\n\n".join(f"{p}:\n{edits.read(p)}" for p in FILES)
                prompt = TASK + "\n" + source
                ok = False
                for _ in range(2):
                    plan = (await planner.run(prompt, usage=usage,
                            model_settings=settings, usage_limits=limits)).output
                    ok, problems = validate(plan)
                    row.update(plan=plan.model_dump(), plan_problems=problems)
                    print("Plan:", plan.model_dump_json(), "valid:", ok, flush=True)
                    if ok:
                        break
                    prompt = TASK + "\n" + source + "\nRepair plan: " + "; ".join(problems)
                if ok:
                    for p in plan.files:
                        prompt = (TASK + "\nValidated plan: " + plan.model_dump_json()
                                  + "\nCanonical rate names: " + ", ".join(RATES)
                                  + f"\nOnly propose edits for {p}:\n" + edits.read(p))
                        batch = (await fixer.run(prompt, usage=usage,
                                 model_settings=settings, usage_limits=limits)).output
                        nums, replacements = batch.line_numbers, batch.replacements
                        if (not 1 <= len(nums) <= 6 or len(nums) != len(replacements)
                                or len(set(nums)) != len(nums)):
                            row["edit_results"].append(f"{p}: invalid batch")
                            continue
                        for n, replacement in zip(nums, replacements):
                            status = edits.replace(p, n, replacement)
                            row["edit_results"].append(f"{p}:{n}: {status}")
            tests = run_tests(work)
            problems = refactor_check(work)
            diff = "\n".join("\n".join(difflib.unified_diff(
                before[p].splitlines(), work.read(p).splitlines(),
                fromfile=p, tofile=p, lineterm="")) for p in FILES)
            row.update(tests_green=tests.passed, refactor_green=not problems,
                       refactor_problems=problems, diff=diff)
            if arch == "C planner+reviewer" and diff.strip():
                start = time.perf_counter()
                prior = usage.total_tokens
                try:
                    verdict = (await reviewer.run(
                        TASK + "\nProposed diff:\n" + diff + "\nTest output:\n" +
                        tests.output + "\nRefactor check: " + json.dumps(problems),
                        usage=usage, model_settings=settings, usage_limits=limits)).output
                    row.update(verdict=verdict.decision, verdict_reason=verdict.reason)
                finally:
                    row.update(reviewer_tokens=usage.total_tokens-prior,
                               reviewer_seconds=round(time.perf_counter()-start, 2))
        except Exception as exc:
            row["error"] = type(exc).__name__
            print("Run error:", type(exc).__name__, str(exc), flush=True)
        # Always verify the actual scratch state, including partial runs.
        tests = run_tests(work)
        problems = refactor_check(work)
        row.update(tests_green=tests.passed, refactor_green=not problems,
                   refactor_problems=problems, edits_attempted=edits.attempts,
                   edits_applied=edits.applied, tokens=usage.total_tokens,
                   seconds=round(time.perf_counter()-t0, 1))
        row["green"] = (tests.passed and not problems and not row["error"]
                        and (arch != "C planner+reviewer" or row["verdict"] == "approve"))
        rec = TraceRecorder(week=5, case_id=f"W5-refactor-{arch[0]}-{index}",
                            conditions=local_conditions("qwen2.5:7b", temperature=0.0,
                                architecture=arch, framework=version("pydantic-ai-slim")),
                            user_input=TASK)
        with rec.step("check", "verify_refactor") as span:
            span.detail(tests_green=tests.passed, refactor_green=not problems)
        rec.finish(output=json.dumps(row, ensure_ascii=False),
                   outcome="ok" if row["green"] else "error")
        print("Result:", json.dumps(row, ensure_ascii=False), flush=True)
        return row
    finally:
        work.cleanup()


async def compare(runs):
    from project.trace import write_json
    agents = make_agents()
    rows = []
    for index in range(1, runs + 1):
        for arch in ("A baseline", "B planner", "C planner+reviewer"):
            print(f"\nTask B run {index}: {arch}", flush=True)
            rows.append(await experiment(arch, index, agents))
            write_json("artifacts/week05_refactoring_live.json", {"rows": rows})
    print("\nTask B comparison (mean tokens and seconds):")
    for arch in ("A baseline", "B planner", "C planner+reviewer"):
        group = [r for r in rows if r["architecture"] == arch]
        print(f"{arch}: green {sum(r['green'] for r in group)}/{len(group)}, "
              f"tests {sum(r['tests_green'] for r in group)}/{len(group)}, "
              f"refactored {sum(r['refactor_green'] for r in group)}/{len(group)}, "
              f"tokens {sum(r['tokens'] for r in group)//len(group)}, "
              f"seconds {sum(r['seconds'] for r in group)/len(group):.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", action="store_true")
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()
    if args.runs < 1:
        ap.error("--runs must be positive")
    precheck()
    if not args.checkpoint:
        asyncio.run(compare(args.runs))


if __name__ == "__main__":
    main()
