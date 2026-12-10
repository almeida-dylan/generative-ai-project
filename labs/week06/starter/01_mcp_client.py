"""Block 2, first half: call the memory tools over MCP. TODO 6.

    python mcp_server.py &          # in one terminal
    PORT=8001 python mcp_server.py & # and a second instance
    python 01_mcp_client.py

Three things happen here and the third is the one to watch.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from mcp.client import Client  # SDK v2, revision 2026-07-28.

SUBJECT = "A. Muller"
STORE_PATH = Path(os.environ.get("WEEK06_STORE", str(
    Path(__file__).resolve().parents[3] / "artifacts/memory_store.json")))
FACT = "The resident reported a broken heater."


def text_of(result) -> str:
    # SDK v2, revision 2026-07-28: snake_case result attributes.
    if getattr(result, "is_error", False):
        raise RuntimeError(f"MCP tool error: {result}")
    content = getattr(result, "content", result)
    if isinstance(content, list) and content:
        return "\n".join(getattr(part, "text", str(part)) for part in content)
    return str(content)


def scalar(result) -> str:
    text = text_of(result)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("result"), str):
        return value["result"]
    return text


async def call(port: int, tool: str, **args):
    # Revision 2026-07-28: each call carries its own request context.
    async with Client(f"http://127.0.0.1:{port}/mcp") as client:
        args.setdefault("credential", os.environ["WEEK06_KEY_A"])
        return await client.call_tool(tool, args)


async def main() -> int:
    """TODO 6. Three steps, and the third has a warning attached.

    1. Connect to :8000 and print the tool catalog. Seeing it arrive over
       HTTP is what makes the boundary real: these tools are not in this
       process.

    2. Call open_case and then remember on :8000. Watch
       artifacts/memory_store.json change while it runs.

    3. Redeem the SAME handle on :8001, the second instance, and recall from
       it.

    The warning: step 3 on its own does not prove the protocol is stateless.
    It would work under the old session-based protocol too, because each
    call opens its own connection and the state is on disk. It shows that a
    file is a file. 02_stateless.py is the demonstration that actually
    distinguishes the two, and it is the next thing you run.
    """
    # Revision 2026-07-28: catalog discovery through the SDK v2 client.
    async with Client("http://127.0.0.1:8000/mcp") as client:
        result = await client.list_tools()
    tools = getattr(result, "tools", result)
    names = sorted(t.name for t in tools)
    print("Tools discovered on 8000:", names)
    assert names == ["case_subject", "forget", "open_case", "recall", "remember"]

    before = STORE_PATH.read_text() if STORE_PATH.exists() else None
    handle = scalar(await call(8000, "open_case", subject=SUBJECT))
    assert handle.startswith("case-")
    fact_handle = scalar(await call(8000, "remember", subject=SUBJECT,
                                    kind="issue", fact=FACT))
    print("Case handle on 8000:", handle)
    print("Fact handle on 8000:", fact_handle)
    assert fact_handle.startswith("fact-")
    after = STORE_PATH.read_text()
    saved = json.loads(after)
    assert before != after and saved["cases"].get(handle) == SUBJECT
    assert any(f["handle"] == fact_handle and f["text"] == FACT
               for f in saved["facts"])
    print("PASS: artifacts/memory_store.json changed")
    print("Stored fact:", FACT)

    subject = scalar(await call(8001, "case_subject", handle=handle))
    assert subject == SUBJECT
    print("Same handle resolved on 8001:", subject)
    recalled = text_of(await call(8001, "recall", subject=subject,
                                  query="broken heater", k=3))
    print("Recall on 8001:", recalled)
    assert FACT in recalled
    print("PASS: both instances share the persisted state")
    print("This proves shared application state, not protocol statelessness.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
