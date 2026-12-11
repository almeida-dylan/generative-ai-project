"""Local retrieval integration check; no answer generation or routing."""
from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import memory
from .memory import MemoryStore


def checkpoint() -> None:
    # Use synthetic facts and a temporary store; leave existing data intact.
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "memory.json"
        store = MemoryStore.load(path)
        own = "Synthetic resident reports a broken heater."
        other = "PRIVATE-OTHER synthetic resident reports a broken heater."
        handle = store.write("A. Muller", "issue", own)
        store.write("B. Weber", "issue", other)
        store = MemoryStore.load(path)
        assert store.search("A. Muller", "heater", k=0) == []
        assert store.search("A. Muller", "", k=3) == []

        original_index = memory.DenseIndex
        seen = []

        def checked_index(chunks, *args, **kwargs):
            seen.extend(c.text for c in chunks)
            assert all(other not in c.text for c in chunks)
            return original_index(chunks, *args, **kwargs)

        # This verifies the actual inputs to the index, not just its output.
        with patch.object(memory, "DenseIndex", side_effect=checked_index):
            results = store.search("A. Muller", "broken heater", k=1000)
        assert any(own in text for text in seen)
        assert own in results and all(other not in r for r in results)
        print("PASS: persistent fact retrieved; subject filtered before indexing")
        print("PASS: k=0 and empty query return no results")

        assert store.forget(handle)
        store = MemoryStore.load(path)
        results = store.search("A. Muller", "broken heater", k=1000)
        assert all(own not in r and other not in r for r in results)
        print("PASS: forgotten fact absent from rebuilt index")

        results = store.search("A. Muller", "How do I register a new address?", k=3)
        assert 0 < len(results) <= 3
        assert all(r.startswith("[RB-") for r in results)
        print("PASS: public handbook retrieved through MemoryStore.search")
        print(f"memory.search: {len(results)} hits")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", action="store_true")
    parser.add_argument("--subject")
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("question", nargs="?")
    args = parser.parse_args()
    if args.checkpoint:
        checkpoint()
        return
    if not args.subject or not args.question:
        parser.error("--subject and question are required")
    store = MemoryStore.load()
    results = store.search(args.subject, args.question, args.k)
    print("Synthetic course corpus; retrieval only, not a generated answer.")
    for number, result in enumerate(results, 1):
        print(f"\n{number}. {result}")
    print(f"\nmemory.search: {len(results)} hits")


if __name__ == "__main__":
    main()
