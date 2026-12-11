"""Check the recovery policy and the actual degraded answer before gating."""
from unittest.mock import patch

from faults import ContractDrift, FaultPlan, RateLimited, ServerError, ToolTimeout
from graph import draft, gather, initial, price, validate_fee
from retry import StepPolicy, call_with_policy, is_retryable
import tools


def main():
    assert all(is_retryable(e()) for e in (ToolTimeout, RateLimited, ServerError))
    assert not is_retryable(ContractDrift())
    assert not is_retryable(ValueError())
    print("PASS: retryable errors and contract drift excluded")

    def fail():
        raise ServerError("test")

    policy = StepPolicy(attempts=3, base_delay=0.05, jitter=False)
    with patch("retry.time.sleep") as sleep:
        result = call_with_policy(fail, policy=policy)
    assert result.tries == 3 and not result.ok
    assert [c.args[0] for c in sleep.call_args_list] == [0.05, 0.1]
    print("PASS: three attempts, exponential backoff")

    policy.jitter = True
    with patch("retry.random.uniform", return_value=1.2) as jitter:
        with patch("retry.time.sleep") as sleep:
            call_with_policy(fail, policy=policy)
    assert jitter.call_count == 2
    assert [round(c.args[0], 3) for c in sleep.call_args_list] == [0.06, 0.12]
    print("PASS: jitter applied to each retry delay")

    policy = StepPolicy(attempts=3, base_delay=0.5, jitter=False,
                        max_elapsed=0.01)
    with patch("retry.time.sleep") as sleep:
        result = call_with_policy(fail, policy=policy)
    assert result.tries == 1 and not sleep.called
    print("PASS: elapsed budget prevents further retry/backoff")

    plan = FaultPlan.parse("fees:drift@1.0")
    result = call_with_policy(tools.fees, plan, "parking vignette",
                              policy=StepPolicy(), validate=validate_fee)
    assert result.tries == 1 and not result.ok
    assert result.attempts[0].error == "ContractDrift"
    print("PASS: fee drift rejected on first attempt")

    def run_nodes(spec):
        state = initial("check", "parking vignette")
        plan = FaultPlan.parse(spec)
        state.update(gather(state, plan))
        update = price(state, plan)
        update["missing"] = state["missing"] + update["missing"]
        update["events"] = state["events"] + update["events"]
        state.update(update)
        state.update(draft(state))
        return state

    state = run_nodes("search:empty@1.0,fees:empty@1.0")
    assert state["degraded"] and not state["passages"] and not state["fee"]
    assert "handbook passages" in state["draft"] and "verified fee" in state["draft"]
    print("PASS: empty results are explicit in the answer")
    print(state["draft"])
    state = run_nodes("search:timeout@1.0,fees:drift@1.0")
    assert state["passages"][0].startswith("(cached)") and not state["fee"]
    assert "verified fee" in state["draft"] and state["degraded"]
    print("PASS: fallback and degraded fee answer")
    print(state["draft"])
    state = run_nodes("search:flaky@1.0,fees:flaky@1.0")
    assert not state["degraded"] and state["fee"]["fee_eur"] == 60.0
    print("PASS: flaky calls recover")


if __name__ == "__main__":
    main()
