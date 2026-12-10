"""Blocks 1 and 2. Index, retrieve, diagnose. TODO 4 and 5.

    python 01_retrieve.py --replay     # the recorded table, instant
    python 01_retrieve.py              # your own index, about 30 seconds

The written answers are at the bottom, and the second one is the reason this
session exists.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date
from pathlib import Path

from chunking import load_chunks
from goldset import GOLD, validate
from metrics import score
from retrieval import DenseIndex, keyword_search, EMBED_MODEL

from project.contracts import GoldCase, GoldSet
from project.fixtures import find_fixture, load_or_reference
from project.trace import write_json

LAB = "week07_rag_pipeline"
K = 5


def run_live(size: int = 600, overlap: int = 80) -> dict:
    chunks = load_chunks(size=size, overlap=overlap)
    start = time.perf_counter()
    index = DenseIndex(chunks, name=f"s{size}_o{overlap}")
    elapsed = time.perf_counter() - start
    meta = {"chunks": len(chunks), "dim": index.dim,
            "embed_model": EMBED_MODEL, "chunk_size": size,
            "overlap": overlap, "k": K, "index_seconds": elapsed,
            "date": date.today().isoformat(), "source": "live"}
    print(f"{len(chunks)} chunks, {index.dim} dimensions, "
          f"{elapsed:.3f}s indexing, size={size}, overlap={overlap}, "
          f"model={EMBED_MODEL}, k={K}\n")
    rows = []
    for question in GOLD:
        dense = index.search(question.question, k=len(chunks))
        keyword = keyword_search(chunks, question.question, k=len(chunks))
        d = score(dense, question, k=K)
        kw = score(keyword, question, k=K)
        rows.append({
            "qid": question.qid, "question": question.question,
            "tags": list(question.tags), "answerable": question.answerable,
            "dense_rank": d.rank, "dense_recall": d.recall_at_k,
            "keyword_rank": kw.rank, "keyword_recall": kw.recall_at_k,
            "top5": d.retrieved, "keyword_top5": kw.retrieved,
        })
    return {"meta": meta, "k": K, "rows": rows}


def report(rows):
    print(f"{'qid':<5}{'dense rank':>12}{'kw rank':>9}"
          f"{'dense R@5':>12}{'kw R@5':>9}   tags")
    for row in rows:
        if not row["answerable"]:
            print(f"{row['qid']:<5} unanswerable (retrieval cannot score refusal)")
            continue
        print(f"{row['qid']:<5}{str(row['dense_rank']):>12}"
              f"{str(row['keyword_rank']):>9}{row['dense_recall']:>12.2f}"
              f"{row['keyword_recall']:>9.2f}   {','.join(row['tags'])}")


def checkpoint():
    from chunking import Chunk, chunk_sections
    from corpus_loader import Section
    from goldset import GoldQuestion, resolve_by_section
    from metrics import rank_of_first_gold, recall_at_k
    assert not validate(), "missing gold sections"
    chunks = load_chunks()
    sample = next(c for c in chunks if c.section == "Deadline")
    print(f"{len(chunks)} chunks; sample: {sample.chunk_id}\n{sample.text}")
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all(c.text.startswith(c.section + "\n") for c in chunks)
    assert all(resolve_by_section(q.gold_sections, chunks) == [] or
               all(resolve_by_section(q.gold_sections, chunks)) for q in GOLD)
    example = chunk_sections([Section("A", "Title", "Fees", "abcdefghij")], 6, 2)
    assert [c.text for c in example] == ["Fees\nabcdef", "Fees\nefghij", "Fees\nij"]
    q = GoldQuestion("demo", "question", ("A::Fees", "B::Rules"))
    ranked = [Chunk("x", "X", "Other", "x"), *example,
              Chunk("b", "B", "Rules", "b")]
    assert rank_of_first_gold(ranked, q) == 2
    assert recall_at_k(ranked, q, 4) == 0.5
    assert recall_at_k(ranked, q, 5) == 1.0
    assert rank_of_first_gold([], q) is None
    assert recall_at_k([], q) == 0.0
    print("PASS: section identity, overlap, gold anchors, rank 2, section recall 0.5 then 1.0")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true")
    mode.add_argument("--checkpoint", action="store_true")
    mode.add_argument("--sweep", action="store_true")
    ap.add_argument("--size", type=int, default=600)
    ap.add_argument("--overlap", type=int, default=80)
    args = ap.parse_args()
    if args.checkpoint:
        return checkpoint()
    if args.replay:
        path = find_fixture("reference_runs.json", __file__, lab=LAB)
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        print("replay:", payload["meta"])
        report(payload["rows"])
        write_json("artifacts/week07_retrieval_replay.json", payload)
    else:
        sizes = [300, 600, 1200] if args.sweep else [args.size]
        results = []
        for size in sizes:
            payload = run_live(size, args.overlap)
            report(payload["rows"])
            write_json(f"artifacts/week07_retrieval_s{size}_o{args.overlap}.json", payload)
            if size == 600 and args.overlap == 80:
                write_json("artifacts/week07_retrieval.json", payload)
            results.append(payload)
        if args.sweep:
            print("\nQuestions that move across chunk sizes (300, 600, 1200):")
            moved = 0
            for rows in zip(*(p["rows"] for p in results)):
                if not rows[0]["answerable"]:
                    continue
                values = [(r["dense_rank"], r["keyword_rank"],
                           r["dense_recall"], r["keyword_recall"]) for r in rows]
                if len(set(values)) > 1:
                    moved += 1
                    print(rows[0]["qid"], rows[0]["question"], values)
            print(f"{moved} questions moved; tuples: dense rank, keyword rank, dense recall, keyword recall")
            write_json("artifacts/week07_chunk_sweep.json", {"runs": results})

    # TODO 4. Read the table and answer three questions in DECISIONS.md.
    #   a. Ten of eleven questions rank the gold chunk first. Is that
    #      evidence that your pipeline is good, or that the task is easy?
    #      Answer honestly, in one sentence.
    #   b. One question fails on BOTH retrievers. Say why, and say whether
    #      any chunk size would fix it.
    #   c. Name the question where dense beats keyword by the most, and say
    #      what about that question makes meaning beat words.
    #
    # TODO 5. Correct the gold set from your own measurement.
    #
    # Q02's note in goldset.py claims that a rare exact token is where dense
    # retrieval loses and keyword search wins. Your table says otherwise.
    # Rewrite the note to match the evidence, in goldset.py, and record the
    # correction here.
    #
    # This is not busywork and it is not a trick. Course material is written
    # by people who reasoned about what should happen, and reasoning is what
    # measurement is for checking. You have just falsified a claim in your
    # own gold set, on your own data, and the right response is to fix the
    # claim rather than to quietly score around it.
    existing, source = load_or_reference("goldset.json", lab=LAB)
    print(f"\ngold set loaded from: {source}")
    goldset = GoldSet.model_validate(existing)
    already = {c.case_id for c in goldset.cases}
    for question in GOLD:
        if question.qid in already:
            continue
        goldset.cases.append(GoldCase(
            case_id=question.qid, week_added=7, question=question.question,
            expected={"gold_sections": list(question.gold_sections)},
            expected_behavior=(
                "answers from the named sections and cites them"
                if question.answerable
                else "refuses, because the corpus cannot answer it"),
            slice_tags=["task:retrieval", *question.tags],
            must_refuse=not question.answerable))
    write_json("artifacts/goldset.json", goldset)
    print(f"gold set now holds {len(goldset.cases)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
