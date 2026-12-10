"""Week 6, checkpoint 1 and measured memory comparison.

Run from the repository root. All residents and facts below are synthetic.
The checkpoint uses a separate persistent file, not the MCP server store.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from memory import MemoryStore

CHECKPOINT = Path("artifacts/week06_memory_checkpoint.json")
SUBJECT = "week06-demo-resident"
FACTS = {
    "reference": "The case reference is HD-2026-0881.",
    "issue": "The case issue is a broken heater.",
    "service": "The case service is Facilities.",
}
QUERY = "case reference issue service"
QUESTION = "What is my open case reference, issue and responsible service?"
EXPECTED = ("hd-2026-0881", "broken heater", "facilities")


def seed(store: MemoryStore) -> None:
    for kind, text in FACTS.items():
        store.write(SUBJECT, kind, text)
    store.write("other-demo-resident", "reference", "The case reference is PRIVATE-OTHER.")


def checkpoint() -> None:
    store = MemoryStore.load(CHECKPOINT)
    if store.search(SUBJECT, QUERY):
        print("Restart: recalled existing facts from disk:", store.search(SUBJECT, QUERY))
    else:
        seed(store)
        print("First run: wrote facts to disk.")
    results = store.search(SUBJECT, QUERY)
    assert len(results) == 3 and not any("PRIVATE-OTHER" in f for f in results)
    assert len(store.search(SUBJECT, QUERY, k=1)) == 1
    assert store.search(SUBJECT, QUERY, k=0) == []
    assert store.search("missing-subject", QUERY) == []
    first = store.write(SUBJECT, "temporary", "case old temporary fact")
    second = store.write(SUBJECT, "temporary", "case new temporary fact")
    assert first != second and second.startswith("fact-") and len(second) == 37
    assert not store.forget(first) and store.forget(second)
    assert not store.forget(second)
    assert all("temporary" not in f for f in MemoryStore.load(CHECKPOINT).search(SUBJECT, QUERY, 20))
    with TemporaryDirectory() as d:
        path = Path(d) / "expiry.json"
        old = MemoryStore.load(path)
        old.write(SUBJECT, "old", "case expired fact")
        old.facts[0].written_at = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
        old.save()
        assert not MemoryStore.load(path).facts
    print("PASS: random handle, subject scope, k, overwrite, forget, expiry")
    print("Checkpoint facts:", len(store.facts))


def measure() -> None:
    from openai import OpenAI
    from project.models import BASE_URL, API_KEY, LARGE
    from project.trace import TraceRecorder, local_conditions

    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
    store = MemoryStore.load(CHECKPOINT)
    if not store.search(SUBJECT, QUERY):
        raise SystemExit("Run the checkpoint first.")
    system = ("You are a help desk assistant. Answer in English. Use only facts "
              "given in this conversation or remembered context. If any requested "
              "information is missing, ask for it. Never invent a case reference, "
              "issue or service. Keep the answer concise.")

    def run(k: int, allow_followup: bool) -> dict:
        facts = store.search(SUBJECT, QUERY, k=k)
        messages = [{"role": "system", "content": system + "\nRemembered context:\n" + "\n".join(facts)},
                    {"role": "user", "content": QUESTION}]
        mode = f"k={k}"
        rec = TraceRecorder(6, "W06-memory-demo", local_conditions(LARGE.name, 0.0, k=k, memory=bool(k)), QUESTION)
        total_in = total_out = turns = 0
        answer = ""
        success = False
        for _ in range(2 if allow_followup else 1):
            with rec.step("model", LARGE.name) as step:
                reply = client.chat.completions.create(model=LARGE.name, messages=messages,
                                                        temperature=0, max_tokens=200)
                answer = reply.choices[0].message.content or ""
                if reply.usage is None:
                    raise RuntimeError("The endpoint did not return token usage")
                inp, out = reply.usage.prompt_tokens, reply.usage.completion_tokens
                step.tokens(inp, out)
            turns += 1
            total_in += inp
            total_out += out
            if turns == 1:
                first_input = inp
            print(f"{mode} turn {turns}: {answer}")
            success = all(value in answer.casefold() for value in EXPECTED)
            if success or not allow_followup or turns == 2:
                break
            messages.extend([{"role": "assistant", "content": answer},
                             {"role": "user", "content": "Here are my details: " + " ".join(FACTS.values())}])
        result = {"k": k, "first_input_tokens": first_input, "input_tokens": total_in,
                  "output_tokens": total_out, "total_tokens": total_in + total_out,
                  "turns": turns, "passed": success}
        rec.finish(answer, "ok" if success else "degraded", **result)
        return result

    off = run(0, True)
    on = run(3, True)
    one = run(1, False)
    for name, result in (("memory off", off), ("memory on", on), ("k=1 probe", one)):
        print(name, json.dumps(result))
    print("Extra input tokens, k=1 vs k=0:", one["first_input_tokens"] - off["first_input_tokens"])
    print("Extra input tokens, k=3 vs k=0:", on["first_input_tokens"] - off["first_input_tokens"])
    print("Turns are model responses; the same synthetic resident supplies missing facts once.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure", action="store_true")
    args = parser.parse_args()
    measure() if args.measure else checkpoint()
