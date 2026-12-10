"""Week 7 retrieval behind the Week 6 memory interface.

The original lab stays reproducible. Its storage, writes, case handles,
expiry and forget operations are inherited here without duplication.
This local application accepts a subject from a trusted caller; it is not
an authentication boundary. The Week 6 MCP server retains its authorization.
"""
from labs.week06.starter.memory import MemoryStore as Week6MemoryStore

from .chunking import Chunk, load_chunks
from .retrieval import DenseIndex

CHUNK_SIZE = 600
OVERLAP = 80


class MemoryStore(Week6MemoryStore):
    def search(self, subject: str, query: str, k: int = 3) -> list[str]:
        """Retrieve public handbook passages and this subject's facts only."""
        self._expire()
        if k <= 0 or not query.strip():
            return []
        # Filter private facts BEFORE they reach the embedding model or index.
        facts = [fact for fact in self.facts if fact.subject == subject]
        chunks = load_chunks(size=CHUNK_SIZE, overlap=OVERLAP)
        private = {fact.handle: fact.text for fact in facts}
        chunks.extend(Chunk(fact.handle, "resident-memory", fact.kind,
                            f"{fact.kind}\n{fact.text}") for fact in facts)
        if not chunks:
            return []
        # A fresh index avoids stale facts after write, forget or expiry and
        # does not share private candidates across subjects. Rebuilding the
        # public corpus on every query is acceptable at this lab's scale.
        index = DenseIndex(chunks, name="app_memory")
        try:
            ranked = index.search(query, k=k)
            return [private[c.chunk_id] if c.chunk_id in private else
                    f"[{c.section_key}]\n{c.text}" for c in ranked]
        finally:
            index.client.delete_collection(index.collection.name)
