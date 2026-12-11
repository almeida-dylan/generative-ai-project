"""Inspect trace groups and deliberately exercise each judged gate offline."""
from collections import defaultdict, Counter
import test_harness as gates
import judge as J
from loader import source_of
from dimensions import _case_key, _condition_key


def main():
    groups = defaultdict(list)
    for t in gates.TRACES:
        groups[(_case_key(t), _condition_key(t))].append(t)
    repeated = [(k, v) for k, v in groups.items() if len(v) > 1 and k[0][1] == "app"]
    if repeated:
        key, rows = repeated[0]
        print("Repeated app case:", key, "outcomes:", [t["outcome"] for t in rows])
    print("Trace counts by week and source:", sorted(Counter((t["week"], source_of(t)) for t in gates.TRACES).items()))
    for w in (5, 8, 9):
        print("Lab case IDs, week", w, sorted({t["case_id"] for t in gates.TRACES if t["week"] == w and source_of(t) == "lab"}))
    assert J.load_recorded(), "Run the live judge first."
    original = J.THRESHOLD
    try:
        for fn, threshold in ((gates.test_judge_agrees_with_human_labels, .15), (gates.test_judge_makes_no_false_passes, .15), (gates.test_threshold_is_not_on_a_cliff, .45)):
            J.THRESHOLD = threshold
            try:
                fn()
            except AssertionError as exc:
                print(f"PASS: {fn.__name__} rejected threshold {threshold}: {exc}")
            else:
                raise AssertionError(f"Gate did not reject {threshold}: {fn.__name__}")
    finally:
        J.THRESHOLD = original
    print("Threshold restored:", J.THRESHOLD)

if __name__ == "__main__":
    main()
