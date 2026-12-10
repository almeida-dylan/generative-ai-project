"""The index and the two retrievers. TODO 3.

Chroma is a black box here, exactly as the syllabus asks. You put vectors in
with metadata and you get ranked ids out. What is worth your attention is
what you put in and how you score what comes back.

Two retrievers, because block 2 compares them:

  dense     embeddings, cosine similarity. Good at meaning, indifferent to
            exact strings.
  keyword   term overlap. The reverse. Deliberately crude, so it is obvious
            what it is doing.
"""

from __future__ import annotations

import json
import re
import urllib.request
import uuid

from .chunking import Chunk

from project.models import EMBED, OLLAMA_URL

EMBED_MODEL = EMBED.name


def embed(texts: list[str], batch: int = 32) -> list[list[float]]:
    """TODO 3a. Embed a list of texts, in batches.

    One call per chunk is the obvious version and it is roughly thirty times
    slower on this corpus. The endpoint takes a list, so give it one.

    POST to f"{OLLAMA_URL}/api/embed" with a JSON body of
    {"model": EMBED_MODEL, "input": [...]} and read the "embeddings" key.
    """
    if batch <= 0:
        raise ValueError("batch must be positive")
    vectors = []
    for start in range(0, len(texts), batch):
        items = texts[start:start + batch]
        req = urllib.request.Request(
            f"{OLLAMA_URL}/api/embed",
            data=json.dumps({"model": EMBED_MODEL, "input": items}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as response:
            result = json.load(response)["embeddings"]
        if len(result) != len(items):
            raise ValueError("embedding response count mismatch")
        vectors.extend(result)
    return vectors


class DenseIndex:
    """TODO 3b. Build once per configuration, then query it."""

    def __init__(self, chunks: list[Chunk], name: str = "run_a"):
        """Build the index.

        chromadb.EphemeralClient(), then get_or_create_collection(name),
        then add() with ids, embeddings, and metadatas carrying doc_id and
        section.

        Give the collection a NAME that encodes the configuration. Two
        chunkings have to be able to coexist during the block 3 sweep, and
        rebuilding without deleting is the classic way to end up with two
        chunkings in one index and numbers nobody can explain.

        Keep a dict from chunk_id to Chunk, because search has to map the
        ids Chroma returns back to objects. Set self.dim so the brief's
        conditions line has something to record.
        """
        import chromadb

        self.chunks = {c.chunk_id: c for c in chunks}
        if not chunks or len(self.chunks) != len(chunks):
            raise ValueError("expected non-empty chunks with unique IDs")
        vectors = embed([c.text for c in chunks])
        self.dim = len(vectors[0])
        if not self.dim or any(len(v) != self.dim for v in vectors):
            raise ValueError("inconsistent embedding dimensions")
        self.client = chromadb.EphemeralClient()
        # Unique name per build: no stale chunks even if the same size is rerun.
        self.collection = self.client.create_collection(
            name=f"{name}_{uuid.uuid4().hex[:12]}",
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None)
        self.collection.add(
            ids=list(self.chunks), embeddings=vectors,
            metadatas=[{"doc_id": c.doc_id, "section": c.section}
                       for c in chunks])

    def search(self, query: str, k: int = 20) -> list[Chunk]:
        """Embed the query, ask the collection, map ids back to Chunks."""
        if k <= 0:
            return []
        result = self.collection.query(
            query_embeddings=embed([query]),
            n_results=min(k, len(self.chunks)), include=["distances"])
        return [self.chunks[chunk_id] for chunk_id in result["ids"][0]]


def keyword_search(chunks: list[Chunk], query: str,
                   k: int = 20) -> list[Chunk]:
    """TODO 3c. Term overlap. No model, no cost.

    Score each chunk by how many query terms appear in it, return the top k.
    Crude on purpose: in block 2 you will see a document that repeats a term
    in the wrong section outrank the section that answers the question.

    Break ties deterministically, by chunk_id, or two runs of your own code
    will disagree and you will spend ten minutes blaming the embedder.
    """
    if k <= 0:
        return []
    terms = {t.casefold() for t in re.findall(r"[\w-]+", query)
             if len(t) > 2}
    scored = []
    for chunk in chunks:
        words = set(re.findall(r"[\w-]+", chunk.text.casefold()))
        hits = len(terms & words)
        if hits:
            scored.append((hits, chunk))
    scored.sort(key=lambda pair: (-pair[0], pair[1].chunk_id))
    return [chunk for _, chunk in scored[:k]]
