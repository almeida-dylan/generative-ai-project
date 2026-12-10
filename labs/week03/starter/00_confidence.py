"""Inspect raw classifier decisions before choosing the policy floor."""

import argparse
from collections import Counter

from openai import OpenAI
from project.models import BASE_URL, API_KEY, SMALL
from project.fixtures import ReplayClient
from queries import QUERIES
from router import classify


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()
    client = (ReplayClient.from_lab("week03_routing_and_composition")
              if args.replay else OpenAI(base_url=BASE_URL, api_key=API_KEY))
    print("Source:", "replay" if args.replay else "live", "Model:", SMALL.name)
    values = []
    invalid = 0
    print(f"{'case':<8}{'gold':<12}{'predicted':<12}{'confidence':<12}evidence ok")
    for q in QUERIES:
        decision, _ = classify(client, q.text)
        if decision is None:
            invalid += 1
            print(f"{q.id:<8}{q.route:<12}INVALID")
            continue
        values.append(decision.confidence)
        evidence_ok = bool(decision.evidence.strip()) and decision.evidence in q.text
        print(f"{q.id:<8}{q.route:<12}{decision.route:<12}"
              f"{decision.confidence:<12.6g}{evidence_ok}")
    print(f"Valid: {len(values)}/24; invalid: {invalid}")
    if values:
        print(f"Min: {min(values):.6g}; max: {max(values):.6g}; "
              f"distinct: {len(set(values))}")
        print("Distribution:", sorted(Counter(values).items()))


if __name__ == "__main__":
    main()
