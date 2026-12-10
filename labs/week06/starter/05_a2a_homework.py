"""Independent A2A-style homework, based on the Week 6 demonstration.

Course snapshot: 2026-07-28 (MCP revision used in this lab). This channel
uses local teaching JSON messages, not the full A2A wire specification.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

URL = "http://127.0.0.1:8973"
CARD = {"name": "translation-agent", "url": URL,
        "skills": [{"id": "translate", "inputModes": ["text/plain"],
                    "outputModes": ["text/plain"]}]}
REMOTE = {"opening hours": "heures d'ouverture",
          "waste collection": "collecte des dechets"}
LOCAL = {"town hall": "mairie"}
TASKS = {}
LOCK = threading.Lock()


def work(task_id, text):
    with LOCK:
        TASKS[task_id]["state"] = "working"
    if text == "slow":
        time.sleep(2)
        result = {"state": "completed", "artifact": {"parts": [{"text": "lent"}]}}
    elif text == "non-text":
        result = {"state": "completed", "artifact": {"parts": [{"data": {"x": 1}}]}}
    elif text in REMOTE:
        result = {"state": "completed", "artifact": {"parts": [{"text": REMOTE[text]}]}}
    else:
        result = {"state": "failed", "error": "glossary does not cover this text"}
    with LOCK:
        TASKS[task_id].update(result)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, status, value):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/.well-known/agent.json":
            self.send_json(200, CARD)
        elif self.path.startswith("/tasks/"):
            with LOCK:
                task = TASKS.get(self.path.split("/")[-1])
                snapshot = dict(task) if task else None
            self.send_json(200 if snapshot else 404, snapshot or {"error": "unknown task"})
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/tasks":
            self.send_json(404, {"error": "not found"})
            return
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            task_id = data["taskId"]
            text = data["message"]["parts"][0]["text"]
            if data["skill"] != "translate" or not isinstance(text, str):
                raise ValueError()
            if str(uuid.UUID(task_id)) != task_id:
                raise ValueError()
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            self.send_json(400, {"error": "invalid task"})
            return
        with LOCK:
            duplicate = task_id in TASKS
            if not duplicate:
                TASKS[task_id] = {"taskId": task_id, "state": "submitted"}
        if duplicate:
            self.send_json(409, {"error": "duplicate task ID"})
            return
        self.send_json(202, {"taskId": task_id, "state": "submitted"})
        threading.Thread(target=work, args=(task_id, text), daemon=True).start()


def serve():
    ThreadingHTTPServer(("127.0.0.1", 8973), Handler).serve_forever()


def request(path, payload=None):
    req = urllib.request.Request(URL + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=2) as response:
        return json.load(response)


def start_task(card, skill, text):
    if skill not in {s["id"] for s in card["skills"]}:
        return None  # Handle locally; no remote task request.
    task_id = str(uuid.uuid4())
    accepted = request("/tasks", {"taskId": task_id, "skill": skill,
                                  "message": {"parts": [{"text": text}]}})
    assert accepted == {"taskId": task_id, "state": "submitted"}
    return task_id


def wait_for_task(task_id, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        task = request("/tasks/" + task_id)
        if task["state"] in ("completed", "failed"):
            return task
        time.sleep(.05)
    return {"state": "timeout", "taskId": task_id}


def interpret(task, original):
    if task["state"] == "timeout":
        return {"outcome": "pending", "taskId": task["taskId"]}
    if task["state"] == "failed":
        fallback = LOCAL.get(original)
        return {"outcome": "degraded" if fallback else "refused", "text": fallback}
    parts = task.get("artifact", {}).get("parts", [])
    texts = [p["text"] for p in parts if isinstance(p.get("text"), str) and p["text"]]
    if not texts:
        return {"outcome": "error", "reason": "artifact has no text part"}
    return {"outcome": "ok", "text": "\n".join(texts)}


def main():
    server = mp.Process(target=serve, daemon=True)
    server.start()
    try:
        for _ in range(50):
            try:
                card = request("/.well-known/agent.json")
                break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("Agent did not start")
        def run(text, seconds=3):
            task_id = start_task(card, "translate", text)
            return interpret(wait_for_task(task_id, seconds), text)
        result = run("opening hours")
        assert result == {"outcome": "ok", "text": "heures d'ouverture"}
        print("PASS: supported skill completed", result)
        assert start_task(card, "summarize", "hello") is None
        print("PASS: unsupported skill not delegated; handled locally")
        result = run("town hall")
        assert result == {"outcome": "degraded", "text": "mairie"}
        print("PASS: remote failure, actual local fallback", result)
        result = run("slow", .25)
        assert result["outcome"] == "pending"
        print("PASS: timeout, retained task ID", result["taskId"])
        recovered = interpret(wait_for_task(result["taskId"], 4), "slow")
        assert recovered == {"outcome": "ok", "text": "lent"}
        print("PASS: same task later recovered", recovered)
        result = run("non-text")
        assert result["outcome"] == "error"
        print("PASS: non-text artifact rejected", result)
        print("PASS: A2A channel homework")
    finally:
        server.terminate()
        server.join(timeout=5)


if __name__ == "__main__":
    main()
