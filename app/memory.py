"""The memory store, and the handle. TODO 1 to 3.

Two things live here and they are easy to confuse.

**Memory** is what the agent remembers about a resident across runs: facts,
written once and searched later. It is a store.

**A handle** is a name for a piece of state that the agent carries in its own
messages. It is not memory, it is an address. `open_case` mints one, and
every later call passes it back as an ordinary argument.

The distinction is the whole week. Block 2 shows why: when the protocol stops
carrying state for you, the state does not vanish, it becomes an argument
with a name the model can see.
"""

from __future__ import annotations

import json
import secrets
import re
import os
import tempfile
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from pathlib import Path

from .chunking import Chunk, load_chunks
from .retrieval import DenseIndex

CHUNK_SIZE = 600
OVERLAP = 80

DEFAULT_PATH = Path("artifacts/memory_store.json")
RETENTION_DAYS = 30


@dataclass
class Fact:
    subject: str
    kind: str
    text: str
    handle: str
    written_at: str


@dataclass
class MemoryStore:
    """A file-backed store. Deliberately not a database and not a vector store.

    Week 7 replaces `search` with real retrieval over embeddings. Keep the
    keyword version behind this one method and next week costs you ten lines
    instead of a refactor.
    """

    path: Path = DEFAULT_PATH
    facts: list[Fact] = field(default_factory=list)
    cases: dict[str, str] = field(default_factory=dict)

    # ----------------------------------------------------------------
    # TODO 1. Writing, and the handle it returns.
    # ----------------------------------------------------------------

    def write(self, subject: str, kind: str, text: str) -> str:
        """TODO 1. Append one fact and return a handle for it.

        Three decisions here, and all three go in DECISIONS.md with a reason.

        What does a handle look like? A sequential `fact-0007` tells anyone
        who sees it how many facts exist and lets them guess `fact-0006`,
        which is a read of somebody else's data. Week 12 attacks exactly
        this.

        What happens when a new fact contradicts an older one? Keeping both
        means `recall` can return two contradictory facts and something has
        to cope. Overwriting means losing what changed and when. Pick one.

        How long does a record live? Nothing here expires, which is a choice
        and the wrong one for a real service holding residents' data. If you
        keep it, say so rather than leaving it unsaid.
        """
        if not all(value.strip() for value in (subject, kind, text)):
            raise ValueError("subject, kind and text must be non-empty")
        self._expire()
        # A kind is a single-valued slot for this subject. Latest write wins.
        self.facts = [f for f in self.facts
                      if (f.subject, f.kind) != (subject, kind)]
        handle = f"fact-{secrets.token_hex(16)}"
        self.facts.append(Fact(subject, kind, text, handle,
                               datetime.now(timezone.utc).isoformat()))
        self.save()
        return handle

    # ----------------------------------------------------------------
    # TODO 2. Searching, and what k costs.
    # ----------------------------------------------------------------

    def search_facts(self, subject: str, query: str, k: int = 3) -> list[str]:
        """TODO 2. Return at most k remembered facts about ONE subject.

        Scope to the subject BEFORE you score anything. That is not an
        optimization, it is the boundary that stops one resident's memory
        leaking into another's conversation, and it belongs here rather than
        in a sentence asking the model not to do it.

        Keyword overlap is fine. Week 7 replaces the body of this method
        with embeddings and the signature does not change, so keep the
        matching inside this one method.

        Then answer, at the checkpoint: what does k cost you in tokens per
        call, and what happens when the store holds four hundred facts?
        """
        self._expire()
        if k <= 0:
            return []
        # The subject boundary is enforced before relevance scoring.
        candidates = [f for f in self.facts if f.subject == subject]
        words = set(re.findall(r"\w+", query.casefold()))
        ranked = []
        for f in candidates:
            terms = set(re.findall(r"\w+", f"{f.kind} {f.text}".casefold()))
            score = len(words & terms)
            if score:
                ranked.append((score, f.written_at, f.text))
        ranked.sort(reverse=True)
        return [text for _, _, text in ranked[:k]]

    # ----------------------------------------------------------------
    # TODO 3. Forgetting, which is not optional.
    # ----------------------------------------------------------------

    def forget(self, handle: str) -> bool:
        """TODO 3. Hard delete by handle. Return whether it existed.

        Not optional. A store that can only be written to is not a store you
        can operate, and "we keep everything forever" is an answer with a
        legal department attached to it.

        One line in DECISIONS.md about what this does NOT reach: anything
        already copied into a running conversation's messages. Deleting the
        fact does not un-say it.
        """
        self._expire()
        before = len(self.facts)
        self.facts = [f for f in self.facts if f.handle != handle]
        if len(self.facts) == before:
            return False
        self.save()
        return True

    def _expire(self) -> None:
        """Remove expired facts on access; this is not a background timer."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
        kept = []
        for fact in self.facts:
            written = datetime.fromisoformat(fact.written_at)
            if written.tzinfo is None:
                written = written.replace(tzinfo=timezone.utc)
            if written >= cutoff:
                kept.append(fact)
        if len(kept) != len(self.facts):
            self.facts = kept
            self.save()

    # ----------------------------------------------------------------
    # The handle, which is block 2's subject
    # ----------------------------------------------------------------

    def open_case(self, subject: str) -> str:
        """Mint an explicit handle for a piece of ongoing state."""
        handle = f"case-{secrets.token_hex(16)}"
        self.cases[handle] = subject
        self.save()
        return handle

    def subject_of(self, handle: str) -> str | None:
        return self.cases.get(handle)

    # ----------------------------------------------------------------
    # Persistence
    # ----------------------------------------------------------------

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic replacement avoids partially written JSON. It does not
        # serialize concurrent read-modify-write operations across processes.
        payload = json.dumps({"facts": [vars(f) for f in self.facts],
                              "cases": self.cases}, indent=2,
                             ensure_ascii=False)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=self.path.parent,
                                         delete=False) as temp:
            temp.write(payload)
            temporary = Path(temp.name)
        try:
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)

    @classmethod
    def load(cls, path: Path = DEFAULT_PATH) -> "MemoryStore":
        store = cls(path=path)
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            store.facts = [Fact(**f) for f in data.get("facts", [])]
            store.cases = data.get("cases", {})
        store._expire()
        return store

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
