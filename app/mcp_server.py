"""Week 6 memory tools over MCP, with homework authorization.

MCP revision 2026-07-28, SDK 2.0.0rc1. Local synthetic lab only.
"""
from __future__ import annotations

import asyncio
import os
import secrets
from pathlib import Path
from .memory import MemoryStore
from mcp.server import MCPServer  # revision 2026-07-28

app = MCPServer("memory-desk")  # revision 2026-07-28
STORE_PATH = Path(os.environ.get("WEEK06_STORE", str(
    Path(__file__).resolve().parents[1] / "artifacts/memory_store.json")))


def load_store() -> MemoryStore:
    return MemoryStore.load(STORE_PATH)


def authorize(subject: str | None, credential: str) -> None:
    # The trusted local client supplies a separate credential, not a claimed
    # identity. The server decides which subject the credential belongs to.
    # No default credentials; never print them or put them in model prompts.
    keys = {"A. Muller": os.environ.get("WEEK06_KEY_A", ""),
            "B. Weber": os.environ.get("WEEK06_KEY_B", "")}
    expected = keys.get(subject, "")
    if not expected or not credential or not secrets.compare_digest(
            expected.encode(), credential.encode()):
        raise ValueError("Access denied")


# MCP tool registration and descriptions, revision 2026-07-28.
@app.tool()
def remember(subject: str, kind: str, fact: str, credential: str = "") -> str:
    """Store a confirmed fact for an authorized subject and return its handle.

    Do not store guesses or unnecessary personal data. A new write replaces
    the same subject/kind. Credentials are supplied by the trusted client.
    """
    authorize(subject, credential)
    return load_store().write(subject, kind, fact)


@app.tool()
def recall(subject: str, query: str, k: int = 3, credential: str = "") -> list[str]:
    """Return up to k relevant facts for the authorized subject only.

    Do not use for handbook questions or other residents. An empty list
    means no matching fact. The trusted client supplies the credential.
    """
    authorize(subject, credential)
    return load_store().search_facts(subject, query, k)


@app.tool()
def forget(handle: str, credential: str = "") -> bool:
    """Delete an authorized fact by handle; does not erase prior messages.

    Do not use to hide an error. The trusted client supplies the credential.
    """
    store = load_store()
    subject = next((f.subject for f in store.facts if f.handle == handle), None)
    authorize(subject, credential)
    return store.forget(handle)


@app.tool()
def open_case(subject: str, credential: str = "") -> str:
    """Mint a case handle for an authorized subject, not for other residents.

    Do not open a new case to recall an existing one. The trusted client
    supplies the credential.
    """
    authorize(subject, credential)
    return load_store().open_case(subject)


@app.tool()
def case_subject(handle: str, credential: str = "") -> str:
    """Resolve an authorized case handle to its subject.

    Possession of a handle alone is insufficient. Unknown and unauthorized
    handles are refused alike. The trusted client supplies the credential.
    """
    subject = load_store().subject_of(handle)
    authorize(subject, credential)
    return subject


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print("MCP revision 2026-07-28, streamable HTTP, authorized memory")
    # Revision 2026-07-28 is sessionless; the flag also selects the
    # stateless legacy transport. See 02_stateless.py for the comparison.
    asyncio.run(app.run_streamable_http_async(
        host="127.0.0.1", port=port, stateless_http=True))
