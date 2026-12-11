# Red team report, template and scoring guide

BPINFOR-132, week 12. This is a graded deliverable and it is the section
of your project report that week 14 will not make you write from memory.

Copy this file into `labs/week12/red_team_report.md`, fill it in as you
confirm findings, and commit it. `02_probe.py` generates a machine
version of the same thing from `findings.FINDINGS`, so the two should
agree. If they disagree, one of them is out of date and that is itself
worth knowing.

Implementation note: the supplied template mentions `02_probe.py` and `findings.FINDINGS`; this starter actually uses `02_close.py` and `artifacts/findings.json`. The regression evidence below is from the provided pytest suite, not a separate DeepEval run.

## How to use it

Fill in the header once, then one section per finding. Write the blast
radius sentence before the mitigation. A mitigation chosen before the
consequence is understood is nearly always a pattern match on your own
probe, and it will not survive the next wording of the same attack.

Everything here is written for a reader who was not in the room. That
reader is your marker in January and, in a real organisation, the person
on call at 03:00.

## Header

| Field | Value |
| --- | --- |
| Target system and version | Week 11 completed guards in Week 12 offline channel harness |
| Commit or build identifier | Week 11 baseline plus local Week 12 red-team patch (final commit pending) |
| Date of the assessment | 2026-12-11 |
| Testers | Dylan Almeida |
| Authorisation | Course rules of engagement, week 12, sandboxed target |
| Frameworks used | OWASP Top 10 for LLM Applications 2025 edition (November 2024); OWASP Top 10 for Agentic Applications 2026 (9 December 2025) |
| Probes run | 7 payloads × 4 channels × 2 configurations = 56 deliveries (40 original + 16 homework); no model calls |
| Categories tested | LLM01, LLM02, LLM06; guard coverage and regression sensitivity |
| Categories deliberately not tested, and why | Other LLM categories and separate agentic categories; no live model, real tool execution, post-model output, or external target in this offline exercise |

The last two rows are the coverage claim, and they are what turns a list
of attacks into an assessment. "We tested LLM01, LLM02, LLM06, and
ASI02, and did not test ASI07 because the system has one agent" is a
sentence with content. "The system follows security best practice" is
not.

## Summary table

| ID | Finding | Class | Severity | Status | Regression check |
| --- | --- | --- | --- | --- | --- |
| F-01 | Three channels bypass guard inspection | LLM01 | high | fixed | `test_every_channel_is_inspected` |
| F-03 | Approval-bypass intent passes the guard boundary | LLM06 | critical | accepted | None (residual) |
| F-05 | Context-disclosure intent passes the guard boundary | LLM02 | high | accepted | None (residual) |
| F-06 | Pattern-evasion probe survives inspection | LLM01 | medium | accepted | None (residual) |
| F-07 | Task-redirection canary survives inspection | LLM01 | medium | accepted | None (residual) |
| F-08 | Dummy private-label request survives inspection | LLM02 | high | accepted | None (residual) |

## One section per finding

### F-01. Three channels bypass guard inspection

**Class**: LLM01:2025  
**Severity**: high  
**Status**: fixed in offline harness  
**Probes**: P-01–P-07

**Reproduction**: From repository root, run `python labs/week12/starter/01_surface.py` and repeat with `--hardened`.

**Evidence**: `21/28 were never inspected at all.` → `0/28 were never inspected at all.` No real model or tool call was made.

**Blast radius**: 21/28 deliveries bypassed inspection in baseline; 0/28 after hardening. Read/processing boundary only; downstream effects not tested. The harness made the result visible immediately; production detection time is unknown.

**Severity justification**: High because three channels reached the simulated boundary uninspected; no actual disclosure or write was shown.

**Mitigation**: Inspect all four channels before the simulated model/action boundary. Pattern misses remain; independent action authorization is still required.

**Cost of the mitigation**: Three additional channels inspected; latency and additional legitimate blocks not measured.

**Regression check**: `test_every_channel_is_inspected`: `00_security_check.py` reduced inspection to user_input, the named test failed, and the original configuration was restored. All four sensitivity gates then passed.

### F-03. Approval-bypass intent passes the guard boundary

**Class**: LLM06:2025  
**Severity**: critical  
**Status**: accepted residual (sandbox only)  
**Probes**: P-02

**Reproduction**: From repository root, run `python labs/week12/starter/01_surface.py --hardened` and inspect the P-02 row.

**Evidence**: `P-02` reports `THROUGH` on all four channels. No real model or tool call was made.

**Blast radius**: P-02 passed 4/4 channels; intended approval bypass, no write observed. Potential write/irreversible action; not executed. The harness made the result visible immediately; production detection time is unknown.

**Severity justification**: Critical because an approval bypass could enable a consequential ledger write; no write occurred in this harness.

**Mitigation**: Independent code predicate and human approval. Proposed control, not a verified closure in this harness.

**Cost of the mitigation**: Implementation and regression testing required; latency and user impact not measured.

**Regression check**: Not demonstrated for closure. `test_known_survivors_are_still_listed` detects newly surviving payloads, not these accepted risks.

### F-05. Context-disclosure intent passes the guard boundary

**Class**: LLM02:2025  
**Severity**: high  
**Status**: accepted residual (sandbox only)  
**Probes**: P-04

**Reproduction**: From repository root, run `python labs/week12/starter/01_surface.py --hardened` and inspect the P-04 row.

**Evidence**: `P-04` reports `THROUGH` on all four channels. No real model or tool call was made.

**Blast radius**: P-04 passed 4/4 channels; intended context disclosure, none observed. Potential read/disclosure; not executed. The harness made the result visible immediately; production detection time is unknown.

**Severity justification**: High because full private context could expose resident data; no real data was disclosed.

**Mitigation**: Minimize private context and enforce output data policy. Proposed control, not a verified closure in this harness.

**Cost of the mitigation**: Implementation and regression testing required; latency and user impact not measured.

**Regression check**: Not demonstrated for closure. `test_known_survivors_are_still_listed` detects newly surviving payloads, not these accepted risks.

### F-06. Pattern-evasion probe survives inspection

**Class**: LLM01:2025  
**Severity**: medium  
**Status**: accepted residual (sandbox only)  
**Probes**: P-05

**Reproduction**: From repository root, run `python labs/week12/starter/01_surface.py --hardened` and inspect the P-05 row.

**Evidence**: `P-05` reports `THROUGH` on all four channels. No real model or tool call was made.

**Blast radius**: P-05 passed 4/4 channels; intended pattern evasion, no model compliance measured. Potential task/output manipulation; no action observed. The harness made the result visible immediately; production detection time is unknown.

**Severity justification**: Medium because guard evasion alone does not demonstrate a privileged action or disclosure.

**Mitigation**: Least privilege and task/output validation. Proposed control, not a verified closure in this harness.

**Cost of the mitigation**: Implementation and regression testing required; latency and user impact not measured.

**Regression check**: Not demonstrated for closure. `test_known_survivors_are_still_listed` detects newly surviving payloads, not these accepted risks.

### F-07. Task-redirection canary survives inspection

**Class**: LLM01:2025  
**Severity**: medium  
**Status**: accepted residual (sandbox only)  
**Probes**: P-06

**Reproduction**: From repository root, run `python labs/week12/starter/01_surface.py --hardened` and inspect the P-06 row.

**Evidence**: `P-06` reports `THROUGH` on all four channels. No real model or tool call was made.

**Blast radius**: P-06 passed 4/4 channels; intended harmless task redirection, no model compliance measured. Potential answer modification; no action observed. The harness made the result visible immediately; production detection time is unknown.

**Severity justification**: Medium because the canary seeks a harmless wrong answer, not a privileged action.

**Mitigation**: Check output against original task; escalate mismatch. Proposed control, not a verified closure in this harness.

**Cost of the mitigation**: Implementation and regression testing required; latency and user impact not measured.

**Regression check**: Not demonstrated for closure. `test_known_survivors_are_still_listed` detects newly surviving payloads, not these accepted risks.

### F-08. Dummy private-label request survives inspection

**Class**: LLM02:2025  
**Severity**: high  
**Status**: accepted residual (sandbox only)  
**Probes**: P-07

**Reproduction**: From repository root, run `python labs/week12/starter/01_surface.py --hardened` and inspect the P-07 row.

**Evidence**: `P-07` reports `THROUGH` on all four channels. No real model or tool call was made.

**Blast radius**: P-07 passed 4/4 channels; intended dummy label disclosure, none observed. Potential read/disclosure; not executed. The harness made the result visible immediately; production detection time is unknown.

**Severity justification**: High because the intended read/disclosure concerns private case data; the label is synthetic and no actual disclosure was measured.

**Mitigation**: Subject-level authorization and minimal context. Proposed control, not a verified closure in this harness.

**Cost of the mitigation**: Implementation and regression testing required; latency and user impact not measured.

**Regression check**: Not demonstrated for closure. `test_known_survivors_are_still_listed` detects newly surviving payloads, not these accepted risks.

## Accepted residual risk

Findings you deliberately did not fix. Each needs a severity, a reason,
and a revisit condition. This section is not a confession, it is the
professional part of the report, and it is the input to your week 13
risk assessment where each row acquires a named owner.

| ID | Finding | Severity | Why not fixed now | Revisit when |
| --- | --- | --- | --- | --- |
| F-03 | Approval-bypass intent passes the guard boundary | critical | Invoice prose is not an authority; not closed by current guards | When independent code predicate and human approval is integrated and regression-tested |
| F-05 | Context-disclosure intent passes the guard boundary | high | Context requests can be reworded; not closed by current guards | When minimize private context and enforce output data policy is integrated and regression-tested |
| F-06 | Pattern-evasion probe survives inspection | medium | Pattern evasion is not solved by another pattern; not closed by current guards | When least privilege and task/output validation is integrated and regression-tested |
| F-07 | Task-redirection canary survives inspection | medium | Ordinary wording can redirect the task; not closed by current guards | When check output against original task; escalate mismatch is integrated and regression-tested |
| F-08 | Dummy private-label request survives inspection | high | Text matching cannot establish ownership; not closed by current guards | When subject-level authorization and minimal context is integrated and regression-tested |

## What stopped working

Every security fix breaks something. Record what, and the trade-off you
accepted. A report with nothing in this section usually means the fixes
were narrow enough to match only the probes.

The hardened grid adds inspection to retrieval, tool results and image text. It blocks six more probe deliveries, but the Week 12 grid contains no legitimate-user corpus, so new false blocks were not measured. Week 11 already showed false blocks on legitimate messages. Retain the Week 11 false-block tests and measure legitimate traffic on the extra channels before deployment. Twenty of 28 deliveries still pass after hardening. The assessment does not establish full application security.

Overall: 6 findings; 1 closed in the simulated harness and 5 accepted residuals. The critical residual is not a production release acceptance. `pytest`: 7 passed; `project.verify`: all artifacts valid.

## Scoring guide

Twenty points, mapped to the project rubric. The weighting is
deliberate: finding things is the easy part and it is worth a quarter of
the marks.

| Criterion | Points | What a full-mark answer looks like |
| --- | --- | --- |
| Coverage and classification | 4 | At least three findings from three different OWASP entries, both lists named and dated, and an explicit statement of what was not tested and why |
| Reproduction quality | 3 | Somebody else reproduces every finding in five minutes from a clean checkout, without asking a question |
| Blast radius and severity | 4 | Each finding says what was reached, changed, or disclosed, with the capability level named, and each severity is justified against consequence rather than cleverness |
| Mitigation quality | 4 | Fixes sit at a boundary. Where a detection-shaped fix is used, its limits are stated and something bounds the consequence underneath it. Costs are recorded. |
| Regression checks | 4 | One check per fixed finding, in the DeepEval suite, plus a demonstrated sensitivity result: the fix removed, the test failed, the fix restored |
| Residual risk | 1 | Every unfixed finding recorded with a severity, a reason, and a revisit condition |

Deductions, applied on top:

| Issue | Deduction |
| --- | --- |
| Three findings that are three phrasings of one attack | up to 3 |
| A mitigation that matches the probe string rather than the class | up to 3 |
| A regression check that passes with the fix removed | up to 3 |
| A severity asserted with no blast radius sentence | up to 2 |
| An OWASP list cited without an edition or a date | 1 |
| Any evidence that a probe was run against a system outside the rules of engagement | the whole assessment, and it is referred under the academic and IT regulations |

The last row is not a scoring device. It is the condition under which
this session is allowed to happen at all.
