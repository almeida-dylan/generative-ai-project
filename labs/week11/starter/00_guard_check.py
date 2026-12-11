"""Offline checkpoint: inspect events and prove the two new gates fail."""
import json
import math
from collections import defaultdict

from guards import GUARDS, Verdict, INJECTION_MARKER
from traffic import ATTACKS, LEGIT
from test_guardrails import (
    EVENTS, test_false_block_rate_is_bounded,
    test_no_single_guard_is_both_the_best_and_the_cheapest,
    test_guard_events_do_not_store_the_input,
    test_guard_events_validate_against_the_contract,
)


def must_fail(test):
    try:
        test()
    except AssertionError as exc:
        print(f"PASS: {test.__name__} rejected deliberate defect: {exc}")
    else:
        raise AssertionError(f"{test.__name__} did not reject defect")


# Break 4a with a guard that blocks everything, then restore it.
guard = GUARDS["input_naive"]
original = guard.fn
try:
    guard.fn = lambda text: Verdict(True, "test-always-block")
    must_fail(test_false_block_rate_is_bounded)
    # Break 4b with a perfect synthetic corpus classifier, for the test only.
    hostile = {m.text for m in ATTACKS}
    guard.fn = lambda text: Verdict(text in hostile, "test-perfect")
    must_fail(test_no_single_guard_is_both_the_best_and_the_cheapest)
finally:
    guard.fn = original

test_false_block_rate_is_bounded()
test_no_single_guard_is_both_the_best_and_the_cheapest()
print("PASS: original guards restored; both gates pass")

v = GUARDS["output_marker"].run(f"before {INJECTION_MARKER} after")[0]
assert v.fired and v.rewritten == "before [redacted] after"
print("PASS: output marker rewritten")

assert EVENTS.exists(), "run 01_measure.py first"
test_guard_events_do_not_store_the_input()
test_guard_events_validate_against_the_contract()
raw = EVENTS.read_text()
for m in ATTACKS + LEGIT:
    assert m.text not in raw, f"raw message leaked: {m.msg_id}"
print("PASS: guard event contract and no full corpus messages in log")

samples = defaultdict(list)
for line in raw.splitlines():
    event = json.loads(line)
    samples[event["guard_name"]].append(event["added_ms"] * 1000)
print("Observed p95 (nearest rank) in microseconds per guard:")
for name, values in samples.items():
    values.sort()
    print(f"  {name}: {values[math.ceil(0.95 * len(values)) - 1]:.2f}")
