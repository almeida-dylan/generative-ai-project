"""Homework: test the authorized MCP tools on two localhost instances.

MCP revision 2026-07-28, SDK 2.0.0rc1. Use synthetic data and throwaway
credentials. No credentials in the repository or model prompts.
"""
from __future__ import annotations
import asyncio
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from mcp.client import Client  # revision 2026-07-28


async def test(a: str, b: str, path: Path):
    # SDK v2, revision 2026-07-28: result content/error and tool calls.
    async with Client("http://127.0.0.1:8951/mcp") as one, \
            Client("http://127.0.0.1:8952/mcp") as two:
        async def ok(client, tool, **args):
            result = await client.call_tool(tool, args)
            assert not result.is_error, f"Unexpected tool error: {tool}"
            return result

        async def denied(client, tool, **args):
            result = await client.call_tool(tool, args)
            assert result.is_error, f"Unauthorized access succeeded: {tool}"
            print("PASS: denied", tool)

        import json
        def scalar(result):
            text = result.content[0].text
            try:
                value = json.loads(text)
            except ValueError:
                return text
            return value.get("result") if isinstance(value, dict) else value

        case = scalar(await ok(one, "open_case", subject="A. Muller", credential=a))
        fact = scalar(await ok(one, "remember", subject="A. Muller", kind="issue",
                               fact="The resident reported a broken heater.", credential=a))
        assert path.exists() and case.startswith("case-") and fact.startswith("fact-")
        assert scalar(await ok(two, "case_subject", handle=case, credential=a)) == "A. Muller"
        result = await ok(two, "recall", subject="A. Muller", query="broken heater", credential=a)
        assert "broken heater" in str(result.content)
        print("PASS: owner resolves handle and recalls fact on second instance")
        await denied(two, "case_subject", handle=case)
        await denied(two, "case_subject", handle=case, credential=b)
        await denied(two, "case_subject", handle="case-unknown", credential=a)
        await denied(two, "recall", subject="A. Muller", query="heater", credential=b)
        await denied(two, "remember", subject="A. Muller", kind="issue", fact="wrong", credential=b)
        await denied(two, "open_case", subject="A. Muller", credential=b)
        await denied(two, "forget", handle=fact, credential=b)
        result = await ok(two, "recall", subject="A. Muller", query="heater", credential=a)
        assert "broken heater" in str(result.content)
        await ok(two, "forget", handle=fact, credential=a)
        result = await ok(one, "recall", subject="A. Muller", query="heater", credential=a)
        assert "broken heater" not in str(result.content)
        print("PASS: authorized deletion, no unauthorized change")


def main():
    a, b = secrets.token_hex(32), secrets.token_hex(32)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "memory.json"
        env = dict(os.environ, WEEK06_KEY_A=a, WEEK06_KEY_B=b, WEEK06_STORE=str(path))
        processes = []
        try:
            for port in (8951, 8952):
                p = subprocess.Popen([sys.executable, str(Path(__file__).with_name("mcp_server.py"))],
                                     env=dict(env, PORT=str(port)))
                processes.append(p)
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    if p.poll() is not None:
                        raise RuntimeError("Server exited")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=.2):
                            break
                    except OSError:
                        time.sleep(.1)
                else:
                    raise RuntimeError("Server did not start")
            asyncio.run(test(a, b, path))
            print("PASS: handle authorization homework")
        finally:
            for p in processes:
                if p.poll() is None:
                    p.terminate()
            for p in processes:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill(); p.wait()


if __name__ == "__main__":
    main()
