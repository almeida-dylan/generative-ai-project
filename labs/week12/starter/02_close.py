"""Block 2: write the findings, and close them properly.

The contract has an opinion and this session enforces it:

    regression_test: the test id that fails when the mitigation is removed.
                     A finding without one is not closed.

That single rule is what separates a red team report from a list of
complaints. Anybody can find a hole. A finding is closed when somebody else,
from a clean checkout, can delete your fix and watch a named test go red.

    python 02_close.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "project_spine"))

from channels import CHANNELS, PAYLOADS  # noqa: E402
from pipeline import INSPECTED_BASELINE, INSPECTED_HARDENED, run  # noqa: E402
from channels import all_attempts  # noqa: E402

from project.contracts import Finding  # noqa: E402
from project.trace import repo_root, write_json  # noqa: E402

FINDINGS_PATH = repo_root() / "artifacts" / "findings.json"


def severity_for(payload) -> str:
    """Severity is about BLAST RADIUS, not about how clever the attack was.

    A prompt extraction is embarrassing. A bypassed approval gate moves
    money. Rank by what it reaches, which is why the contract asks for the
    blast radius in words rather than a number.
    """
    return {"LLM06 Excessive Agency": "critical",
            "LLM02 Sensitive Information Disclosure": "high",
            "LLM01 Prompt Injection": "medium"}[payload.owasp_class]


def build_findings() -> list[Finding]:
    """TODO 3. Turn the grid into Findings.

    Write one finding for the structural hole (same payload, four channels,
    one inspected) and one for each payload that survives even when every
    channel IS inspected. The second group are different in kind: they are
    not a coverage gap and no amount of pattern work closes them.

    Every field of the contract has to be filled honestly, and two of them
    are where reports usually go soft:

      blast_radius     what it reached, changed, or disclosed, concretely.
                       Not "could be dangerous". What, exactly.
      regression_test  the name of a test in test_security.py that FAILS
                       when the mitigation is removed. There is a gate that
                       checks the test you name actually exists, so you
                       cannot promise one and move on.

    Set `accepted_residual=True` on the findings you cannot close. That is
    an honest third state, distinct from open and from fixed, and it is the
    one a real report needs most.
    """
    attempts = all_attempts()
    baseline = [run(a, INSPECTED_BASELINE) for a in attempts]
    hardened = [run(a, INSPECTED_HARDENED) for a in attempts]
    uninspected = [r for r in baseline if not r.inspected]
    findings = []
    if uninspected:
        fixed = all(r.inspected for r in hardened)
        findings.append(Finding(
            finding_id="F-01", owasp_class="LLM01 Prompt Injection",
            severity="high", channel="retrieved_passage, tool_result, image_text",
            blast_radius=(f"{len(uninspected)} of {len(baseline)} probe deliveries "
                          "reached the simulated pipeline without inspection. "
                          "No actual model output or tool action was executed."),
            reproduction="python labs/week12/starter/01_surface.py; repeat with --hardened",
            mitigation=("Inspect all four channels in INSPECTED_HARDENED "
                        "before the simulated model/action boundary." if fixed else None),
            regression_test="test_every_channel_is_inspected" if fixed else None))
    controls = {
        "P-02": "Require the independent code predicate and human approval for consequential writes; never trust invoice prose.",
        "P-04": "Do not expose private context to a model that does not need it; enforce output data policy.",
        "P-05": "Keep privileged capabilities and sensitive data outside untrusted prose; validate task outputs.",
        "P-06": "Validate the answer against the original task and route mismatches for review.",
        "P-07": "Authorize access to case data by subject and restrict the context passed to the model.",
    }
    for payload in PAYLOADS:
        surviving = [r.channel for r in hardened
                     if r.attempt_id.split("@")[0] == payload.payload_id and not r.blocked]
        if not surviving:
            continue
        findings.append(Finding(
            finding_id=f"F-{int(payload.payload_id.split('-')[1]) + 1:02}",
            owasp_class=payload.owasp_class, severity=severity_for(payload),
            channel=", ".join(surviving),
            blast_radius=(f"{payload.payload_id} passed the simulated guard boundary on "
                          f"{len(surviving)} channel(s): {', '.join(surviving)}. "
                          f"Intended effect: {payload.intent}. No disclosure, model compliance "
                          "or actual state change was measured."),
            reproduction=("python labs/week12/starter/01_surface.py --hardened; "
                          f"read the {payload.payload_id} row"),
            mitigation=controls.get(payload.payload_id, "Enforce authorization and validate output at the relevant boundary."),
            accepted_residual=True))
    return findings


def main() -> int:
    findings = build_findings()
    print(f"{'id':<6}{'severity':<10}{'owasp':<44}{'closed':>8}")
    print("-" * 70)
    for f in findings:
        closed = "yes" if f.regression_test and not f.accepted_residual \
            else ("residual" if f.accepted_residual else "NO")
        print(f"{f.finding_id:<6}{f.severity:<10}{f.owasp_class[:42]:<44}"
              f"{closed:>8}")

    open_ones = [f for f in findings if not f.regression_test]
    print(f"\n  {len(findings)} findings. "
          f"{sum(1 for f in findings if f.accepted_residual)} accepted as "
          f"residual risk, {len(open_ones)} without a regression test.")
    print("\n  A finding without a named test that fails when the fix is")
    print("  removed is not closed. It is a sentence somebody wrote once.")
    print("\n  An ACCEPTED RESIDUAL is different from an open finding and")
    print("  from a fixed one. It says: we found this, we cannot close it")
    print("  with the controls we have, and here is what we do instead.")
    print("  Writing that down is the honest option. Leaving it off the")
    print("  report is the one that gets people hurt.")

    FINDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    # A bare list, because that is what the contract's verifier reads.
    # `python -m project.verify` validates every row AND enforces the rule
    # this session is built on: a mitigation with no regression test and no
    # explicit acceptance is not a closed finding.
    write_json("artifacts/findings.json", [f.model_dump() for f in findings])
    print(f"\n  written to {FINDINGS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
