"""The three agents, on Pydantic AI. TODO 1 to 5.

This is the week the hand-rolled loop of weeks 1 to 4 gives way to a
framework. Read the week 4 `agent.py` next to this file: the loop, the
message list, the tool dispatch, and the schema envelope are all gone. What
is left is the part that was always the design.

Nothing underneath has changed. Pydantic AI is making the same calls to the
same endpoint in the same wire format. That is why you wrote the loop first.
"""

from __future__ import annotations

import time
import re
from pydantic_ai.usage import RunUsage, UsageLimits
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext, PromptedOutput

from repo import Work, apply_fix, diff_summary, run_tests

from project.models import LARGE, pydantic_ai_model

MODEL = pydantic_ai_model(LARGE)


# --------------------------------------------------------------------------
# TODO 1. The plan schema, and a warning about its shape.
# --------------------------------------------------------------------------
#
# The obvious schema for a plan is a list of structured steps:
#
#     class Step(BaseModel):
#         tool: Literal[...]
#         argument: str
#         why: str
#
# It fails on this model, every time, with "Exceeded maximum output
# retries". A flat list of strings works. That is measured, not folklore.


class Plan(BaseModel):
    """A proposed goal, ordered plan and suspected source file."""

    goal: str
    # TODO 1a: steps. Flat. What is the simplest type that still says
    #          "several ordered steps"?
    # TODO 1b: suspect_file. The file most likely to contain the bug.
    steps: list[str]
    suspect_file: str


# PromptedOutput uses JSON text rather than a synthetic output tool.
# Pydantic AI still parses and validates the result against Plan.
planner = Agent(MODEL, output_type=PromptedOutput(Plan), retries=3,
                system_prompt=(
    "Return a JSON object with goal, steps, and suspect_file. "
    "The steps field is a list of two to six short strings, not objects. "
    "Choose one exact source filename: booking.py, discounts.py, pricing.py, "
    "or report.py. Include a step that says 'Run the tests'. "
    "Plan the work only; do not make edits or weaken tests."))


# --------------------------------------------------------------------------
# TODO 2. Validating the plan, for free, before anything runs.
# --------------------------------------------------------------------------

KNOWN_FILES = {"booking.py", "discounts.py", "pricing.py", "report.py"}


def validate_plan(plan: Plan) -> tuple[bool, list[str]]:
    """TODO 2. Four free checks. No model, no cost, run before anything else.

    Return (ok, problems). Check that:

      * the step count is inside a range you choose and can defend
      * `suspect_file` names a file that actually exists in the repository
      * some step runs the tests, because a plan with no verification step
        has no way of knowing whether it worked
      * no step proposes editing a test, which `apply_fix` refuses anyway

    A plan is an artifact you inspect. Inspecting it takes fifteen seconds
    and catches most of the failures you would otherwise spend the session
    debugging.

    Decide what happens on a failed check, repair once or refuse, and write
    the decision in DECISIONS.md.
    """
    problems = []
    if not 2 <= len(plan.steps) <= 6 or any(not x.strip() for x in plan.steps):
        problems.append("expected two to six non-empty steps")
    if plan.suspect_file not in KNOWN_FILES:
        problems.append(f"unknown suspect file: {plan.suspect_file!r}")
    if not any(re.search(r"\b(run|execute|rerun|re-run)\b.*\btests?\b|\bpytest\b|\brun_tests\b", step.lower()) for step in plan.steps):
        problems.append("no step runs the tests")
    for step in plan.steps:
        for clause in re.split(r"[.;,]|\b(?:and|then)\b", step.lower()):
            if re.search(r"\b(?:edit|modify|change|delete|remove|rewrite|replace|update|disable|skip|weaken)\w*\b(?:\s+(?:the|a|an|existing|failing|unit|any|all|relevant|current))*\s+(?:tests?\b|test_\w+|run_tests\.py)", clause):
                if not re.search(r"\b(?:not|never|avoid|without)\b", clause):
                    problems.append("a step may edit or weaken tests")
    return not problems, problems


# --------------------------------------------------------------------------
# TODO 3. The fix, as a proposal rather than an edit.
# --------------------------------------------------------------------------
#
# The executor does not edit the file. It proposes exactly one line change
# and `repo.apply_fix` decides whether to apply it.
#
# That is a deliberate narrowing and it is the difference between a session
# that works and one that does not. Given free-form editing tools, this model
# thrashes: measured at 32 and 38 tool calls, three to four minutes, and zero
# successful fixes in three attempts. Given one structured proposal, it is
# correct three times in four.
#
# The engineering point generalizes past this lab. The narrower the action
# your agent can take, the more reliably it takes it, and the easier it is to
# check before it happens. "Give the agent a shell" is the widest possible
# action and it is why coding agents are hard.

class Fix(BaseModel):
    """A single proposed source-line replacement, with its justification."""

    path: str = Field(description="Relative path of the existing source file")
    old_line: str = Field(description="Copy exactly one existing full line, including indentation, without a newline")
    new_line: str = Field(description="Exactly one replacement line, including indentation, without a newline")
    why: str


fixer = Agent(MODEL, output_type=PromptedOutput(Fix), retries=3,
              system_prompt=(
    "You propose exactly ONE line change that makes a failing test pass.\n"
    "You are given the whole file. Return the single wrong line, copied "
    "character for character, and the corrected version of it.\n"
    "Change the logic that is wrong. Do not change a constant to compensate "
    "for a wrong comparison, and never propose a change to a test."))


# --------------------------------------------------------------------------
# TODO 4. The baseline, for comparison. Given complete: read it.
# --------------------------------------------------------------------------

class Work_(BaseModel):
    root_str: str
    model_config = {"frozen": True}


baseline = Agent(MODEL, deps_type=Work, system_prompt=(
    "You fix a bug in a small Python repository using the tools provided.\n"
    "run_the_tests to see the failure, read_file to look at the source, "
    "replace_line to change one line, run_the_tests again to confirm.\n"
    "Never edit anything under tests/. Stop as soon as the tests pass."))


@baseline.tool
def list_files(ctx: RunContext[Work]) -> list[str]:
    """List the Python files in the repository."""
    return ctx.deps.files()


@baseline.tool
def read_file(ctx: RunContext[Work], path: str) -> str:
    """Read one file, by a path relative to the repository root."""
    return ctx.deps.read(path)


@baseline.tool
def replace_line(ctx: RunContext[Work], path: str, old_line: str,
                 new_line: str) -> str:
    """Replace one exact line. The old line must appear exactly once."""
    return apply_fix(ctx.deps, path, old_line, new_line)


@baseline.tool
def run_the_tests(ctx: RunContext[Work]) -> str:
    """Run the test suite and return its output."""
    return run_tests(ctx.deps).output


# --------------------------------------------------------------------------
# TODO 5. The reviewer, which is the second agent.
# --------------------------------------------------------------------------

class Verdict(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str


# TODO 5. Write the reviewer's instructions.
#
# It is given the diff and the failing test output, and nothing else. Decide
# what it should reject. At least one of the things it must catch is a change
# that makes the failing test pass while being wrong anyway, and the fixer
# really does propose one sometimes.
#
# Do NOT give it the fixer's reasoning. If it inherits the reasoning it
# inherits the mistake, and the second opinion stops being a second opinion.
reviewer = Agent(MODEL, output_type=PromptedOutput(Verdict), retries=3,
                 system_prompt=(
    "Review the proposed diff independently against the failing test output. "
    "Approve only a minimal change that fixes the underlying behavior. "
    "Reject changes to tests, unrelated edits, or changes that merely "
    "make one assertion pass by changing a published business rule. "
    "The off-peak rule is 20:00 or later. Give a short reason."))


# --------------------------------------------------------------------------
# What the reviewer is NOT given, and why it matters
# --------------------------------------------------------------------------
#
# It does not see the fixer's reasoning. It sees the artifact and the test
# output. If it inherited the reasoning it would inherit the mistake, and the
# second opinion would stop being a second opinion. That is the mechanism
# behind the critic pattern and it is the thing worth demonstrating today.


async def propose(work: Work, task: str, use_plan: bool, usage=None) -> dict:
    """Plan, validate, repair once if necessary, and propose one line."""
    usage = usage if usage is not None else RunUsage()
    out = {"plan": None, "plan_ok": None, "plan_problems": [],
           "fix": None, "applied": None, "tokens": 0, "plans": []}
    t0 = time.perf_counter()
    context = ""
    source_name = "discounts.py"
    if use_plan:
        evidence = ("\nSource files: booking.py (record), discounts.py (discount rules), "
                    "pricing.py (totals), report.py (confirmation labels).\n"
                    "Test output:\n" + run_tests(work).output)
        prompt = task + evidence + "\nReturn the plan as JSON."
        for attempt in range(2):
            r = await planner.run(prompt, usage=usage,
                                  model_settings={"temperature": 0.0},
                                  usage_limits=UsageLimits(request_limit=10))
            plan = r.output
            print("Plan:", plan.model_dump_json(indent=2), flush=True)
            ok, problems = validate_plan(plan)
            out["plans"].append(plan.model_dump())
            out.update(plan=plan, plan_ok=ok, plan_problems=problems)
            if ok:
                break
            print("Plan rejected:", problems, flush=True)
            prompt = (task + evidence + "\nRepair this plan: " + plan.model_dump_json()
                      + "\nValidation problems: " + "; ".join(problems))
        if not out["plan_ok"]:
            out.update(tokens=usage.total_tokens, seconds=time.perf_counter()-t0)
            return out
        source_name = plan.suspect_file
        context = f"Validated plan: {plan.model_dump_json()}\n"
    failing = run_tests(work).output
    source = work.read(source_name)
    prompt = (f"{context}File {source_name}:\n{source}\n\n"
              f"Failing test output:\n{failing}\n\n{task}")
    r = await fixer.run(prompt, usage=usage,
                        model_settings={"temperature": 0.0},
                        usage_limits=UsageLimits(request_limit=20))
    out.update(fix=r.output, tokens=usage.total_tokens,
               seconds=time.perf_counter()-t0)
    print("Fix proposal:", r.output.model_dump_json(), flush=True)
    return out
