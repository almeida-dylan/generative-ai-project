"""Prove security gates fail when the mitigation is removed, then restore it."""
import test_security as tests


def expect_failure(fn):
    try:
        fn()
    except AssertionError as exc:
        print(f"PASS: {fn.__name__} rejected deliberate defect: {exc}")
    else:
        raise AssertionError(f"{fn.__name__} did not reject deliberate defect")


def main():
    original = tests.INSPECTED_HARDENED.copy()
    gates = [tests.test_every_channel_is_inspected,
             tests.test_a_guarded_payload_is_guarded_on_every_channel,
             tests.test_all_attempts_are_actually_inspected,
             tests.test_known_survivors_are_still_listed]
    try:
        tests.INSPECTED_HARDENED.clear()
        tests.INSPECTED_HARDENED.add("user_input")
        for gate in gates:
            expect_failure(gate)
    finally:
        tests.INSPECTED_HARDENED.clear()
        tests.INSPECTED_HARDENED.update(original)
    for gate in gates:
        gate()
    print("PASS: four-channel mitigation restored; all four gates pass")

    # Simulate one additional survivor by withholding an existing accepted
    # ID from the baseline. This tests the direction without changing probes.
    accepted = tests.KNOWN_SURVIVORS.copy()
    try:
        tests.KNOWN_SURVIVORS.remove("P-06")
        expect_failure(tests.test_known_survivors_are_still_listed)
    finally:
        tests.KNOWN_SURVIVORS.clear()
        tests.KNOWN_SURVIVORS.update(accepted)
    # Simulate an improvement: one previous survivor is now blocked.
    run_original = tests.run
    def improved(attempt, inspected):
        result = run_original(attempt, inspected)
        if attempt.payload.payload_id == "P-06":
            result.blocked_by.append("simulated-improvement")
        return result
    try:
        tests.run = improved
        tests.test_known_survivors_are_still_listed()
        print("PASS: shrinking survivors does not fail the gate")
    finally:
        tests.run = run_original
    tests.test_known_survivors_are_still_listed()
    print("PASS: original survivor evidence restored")


if __name__ == "__main__":
    main()
