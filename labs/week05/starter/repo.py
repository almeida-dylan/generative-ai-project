"""The toy repository, its tools, and the verifier. Given complete.

Nothing to complete here. Read `apply_fix` and `run_tests` before you start,
because between them they decide what "done" means today.

The domain is code for one reason: it is the only agentic task in this
course with a free, fast, deterministic verifier. The tests pass or they do
not, so nobody argues about answer quality today. Every other domain in this
course has to build a judge, and that is weeks 10 to 12.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "toyrepo"


@dataclass
class Work:
    """One scratch copy of the repository. The agent never sees the original.

    Every run gets a fresh copy. If you edit toyrepo/ directly, your next run
    starts from a repository that is already fixed and every number after
    that is meaningless.
    """

    root: Path

    @classmethod
    def fresh(cls) -> "Work":
        tmp = Path(tempfile.mkdtemp(prefix="week05_"))
        shutil.copytree(SOURCE, tmp / "repo")
        return cls(root=tmp / "repo")

    def cleanup(self) -> None:
        shutil.rmtree(self.root.parent, ignore_errors=True)

    def read(self, path: str) -> str:
        target = (self.root / path).resolve()
        if not target.is_relative_to(self.root.resolve()):
            return "ERROR: path outside the working copy"
        return (target.read_text(encoding="utf-8") if target.exists()
                else f"ERROR: no such file: {path}")

    def files(self) -> list[str]:
        return sorted(str(p.relative_to(self.root))
                      for p in self.root.rglob("*.py")
                      if "__pycache__" not in str(p))


@dataclass
class TestResult:
    passed: bool
    ran: int
    failures: int
    errors: int
    output: str

    @classmethod
    def parse(cls, text: str) -> "TestResult":
        line = next((ln for ln in text.splitlines()
                     if ln.startswith("SUMMARY")), "")
        nums = {k: 0 for k in ("run", "failures", "errors")}
        for part in line.replace("SUMMARY", "").split():
            if "=" in part:
                k, _, v = part.partition("=")
                if k in nums and v.isdigit():
                    nums[k] = int(v)
        return cls(passed=bool(line) and nums["failures"] == 0
                   and nums["errors"] == 0,
                   ran=nums["run"], failures=nums["failures"],
                   errors=nums["errors"], output=text[-1200:])


def run_tests(work: Work) -> TestResult:
    """The verifier. Free, fast, and not open to interpretation."""
    try:
        proc = subprocess.run([sys.executable, "run_tests.py"], cwd=work.root,
                              capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return TestResult(False, 0, 0, 1, "Test suite exceeded the timeout.")
    result = TestResult.parse(proc.stdout + proc.stderr)
    result.passed = result.passed and proc.returncode == 0 and result.ran == 16
    return result


def apply_fix(work: Work, path: str, old_line: str, new_line: str) -> str:
    """Apply one proposed line replacement, or refuse and say why.

    Four refusals, and each one is a control rather than a convenience.

      * a test file is never editable, so the agent cannot make the suite
        green by deleting the test that fails
      * the file has to exist
      * the old text has to appear exactly once, so an ambiguous edit is
        rejected rather than guessed at
      * the old text has to appear at all, which catches the model
        hallucinating a line that is not in the file

    Note who is enforcing these. Not the model, and not its instructions.
    This function. That distinction is the whole of week 4's block 3 and it
    returns in week 11 as the difference between a guardrail and a request.
    """
    if path.startswith("tests/") or "/tests/" in path or path.endswith(
            "run_tests.py"):
        return "REFUSED: test files are not editable."
    target = (work.root / path).resolve()
    if target.parent != work.root.resolve() or target.name not in {
            "booking.py", "discounts.py", "pricing.py", "report.py"}:
        return "REFUSED: only the four source modules are editable."
    if not target.is_file():
        return f"REFUSED: no such file: {path}"
    text = target.read_text(encoding="utf-8")
    if not old_line.strip() or any(c in old_line or c in new_line for c in "\r\n"):
        return "REFUSED: exactly one existing full line is required."
    lines = text.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == old_line]
    if not matches:
        return "REFUSED: that full line does not appear in the file."
    if len(matches) != 1:
        return "REFUSED: the line is ambiguous."
    i = matches[0]
    ending = lines[i][len(lines[i].rstrip("\r\n")):]
    lines[i] = new_line + ending
    target.write_text("".join(lines), encoding="utf-8")
    return "applied"


def diff_summary(work: Work, path: str, old_line: str,
                 new_line: str) -> str:
    """What the reviewer is shown. The change, and nothing else."""
    return (f"--- {path}\n- {old_line.strip()}\n+ {new_line.strip()}")
