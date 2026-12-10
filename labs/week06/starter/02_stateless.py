"""TODO 7: raw HTTP comparison, without the SDK client.

MCP revision 2026-07-28; SDK 2.0.0rc1; checked 2026-12-10.
The SDK serves both protocol eras. The stateless_http flag only controls
legacy traffic, so compare both versions under both flag settings.
The original modern-versus-modern test is retained as the first pair.
See https://github.com/modelcontextprotocol/python-sdk/blob/v2.0.0rc1/docs/whats-new.md
"""
from __future__ import annotations

import asyncio
import json
import multiprocessing as mp
import socket
import time
import urllib.error
import urllib.request
from importlib.metadata import version

MODERN = "2026-07-28"
LEGACY = "2025-11-25"
PORT_STATELESS = 8941
PORT_SESSION = 8942


def serve(port: int, stateless: bool) -> None:
    from mcp.server import MCPServer

    app = MCPServer("memory-desk")

    @app.tool()
    def recall(handle: str) -> list[str]:
        """Read back everything attached to a case handle."""
        return [f"notes for {handle}"]

    # 2026-07-28: the flag changes the legacy transport only.
    asyncio.run(app.run_streamable_http_async(
        host="127.0.0.1", port=port, stateless_http=stateless))


# TODO 7a: modern request contains all context needed by the protocol.
SELF_DESCRIBING = {
    "jsonrpc": "2.0", "id": 1, "method": "tools/list",
    "params": {"_meta": {
        "io.modelcontextprotocol/protocolVersion": MODERN,
        "io.modelcontextprotocol/clientInfo": {
            "name": "week06-wire-check", "version": "1.0"},
        "io.modelcontextprotocol/clientCapabilities": {},
    }},
}
# Legacy control: deliberately omit the handshake and session identifier.
LEGACY_REQUEST = {"jsonrpc": "2.0", "id": 1,
                  "method": "tools/list", "params": {}}


def raw_post(port: int, protocol: str) -> tuple[int, dict[str, str], str]:
    body = SELF_DESCRIBING if protocol == MODERN else LEGACY_REQUEST
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": protocol}
    # Header routing introduced in revision 2026-07-28.
    if protocol == MODERN:
        headers["Mcp-Method"] = "tools/list"
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/mcp", data=json.dumps(body).encode(),
        headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, dict(response.headers), response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode()


def tool_list_returned(body: str) -> bool:
    # Legacy transport may use SSE; modern transport returns JSON.
    candidates = [body] + [line[5:].strip() for line in body.splitlines()
                           if line.startswith("data:")]
    for candidate in candidates:
        try:
            message = json.loads(candidate)
        except ValueError:
            continue
        if not isinstance(message, dict) or message.get("id") != 1:
            continue
        result = message.get("result")
        if isinstance(result, dict) and isinstance(result.get("tools"), list):
            if any(isinstance(t, dict) and t.get("name") == "recall"
                   for t in result["tools"]):
                return True
    return False


def wait_for_server(process: mp.Process, port: int) -> None:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if not process.is_alive():
            raise RuntimeError("MCP server exited before starting")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("MCP server did not start")


def ask(stateless: bool, port: int) -> list[dict]:
    process = mp.Process(target=serve, args=(port, stateless), daemon=True)
    process.start()
    try:
        wait_for_server(process, port)
        rows = []
        for protocol in (MODERN, LEGACY):
            status, headers, body = raw_post(port, protocol)
            lower = {k.lower(): v for k, v in headers.items()}
            rows.append({"protocol": protocol, "stateless": stateless,
                         "status": status, "session_id": lower.get("mcp-session-id"),
                         "answered": tool_list_returned(body), "body": body})
        return rows
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=5)
        if process.is_alive():
            process.kill()
            process.join()


def main() -> int:
    print("MCP SDK:", version("mcp"))
    rows = ask(True, PORT_STATELESS) + ask(False, PORT_SESSION)
    modern_on, legacy_on, modern_off, legacy_off = rows
    print(f"\n{'protocol':<14}{'stateless_http':<18}{'status':>8}"
          f"{'Mcp-Session-Id':>36}{'answered':>10}")
    print("-" * 86)
    for row in (modern_on, modern_off, legacy_on, legacy_off):
        print(f"{row['protocol']:<14}{str(row['stateless']):<18}"
              f"{row['status']:>8}{str(row['session_id']):>36}"
              f"{str(row['answered']):>10}")
        print("  body:", row["body"][:900])

    # TODO 7b: retain the original observation; test the actual boundary.
    def sessionless_answer(row: dict) -> bool:
        return (row["status"] == 200 and row["answered"]
                and row["session_id"] is None)

    checks = {
        "modern request answers without session, flag True": sessionless_answer(modern_on),
        "modern request answers without session, flag False": sessionless_answer(modern_off),
        "legacy stateless control answers without session": sessionless_answer(legacy_on),
        "legacy session control rejects missing session ID": (
            legacy_off["status"] == 400 and not legacy_off["answered"]
            and "Missing session ID" in legacy_off["body"]),
    }
    print()
    for name, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    mp.set_start_method("spawn")
    raise SystemExit(main())
