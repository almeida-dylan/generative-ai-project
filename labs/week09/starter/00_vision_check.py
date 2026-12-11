"""Exercise guard, checks and image transformations without a model.
Use --think-false separately to observe the real model's response shape.
"""
import argparse
import json
import urllib.request
from pathlib import Path
from checks import GROUPS, run_checks, parse_amount
from perturb import SWEEP, apply_variant
from vision import guard, flat_schema, encode, ENDPOINT, MODEL, SYSTEM, TIMEOUT_S

IMAGES = Path(__file__).resolve().parent.parent / "images"

def checkpoint():
    fields = GROUPS["amounts"]
    bad = [
        ("", "long thinking", "length"),
        (" ", "some thinking", "stop"),
        ('{"net_amount": "', "", "stop"),
        (json.dumps({fields[0]: "1"}), "", "stop"),
        (json.dumps(dict.fromkeys(fields, "")), "", "stop"),
        ("[]", "", "stop"),
        (json.dumps(dict.fromkeys(fields)), "", "stop"),
    ]
    for content, thinking, reason in bad:
        parsed, failure = guard(content, thinking, reason, fields)
        assert parsed is None and failure
        print("PASS: guard refused", failure)
    rows = json.loads((IMAGES / "ground_truth.json").read_text())["documents"]
    for row in rows[:5]:
        values = {f: str(row[f]) if row[f] is not None else None
                  for g in GROUPS.values() for f in g}
        assert run_checks(values).clean, row["document_id"]
    print("PASS: all five reference records, including missing PO on INV-002")
    base = {"invoice_number": "INV-001-LU", "purchase_order": None,
            "currency": "EUR", "net_amount": "1180.80", "vat_amount": "200.74",
            "total_amount": "1381.54"}
    assert run_checks(base).clean
    print("PASS: internally consistent but wrong amounts pass all checks")
    for key, value in [("total_amount", "1000"), ("vat_amount", "0"),
                       ("currency", "USD"), ("total_amount", None),
                       ("invoice_number", "BAD")]:
        assert not run_checks(dict(base, **{key: value})).clean
    assert not run_checks(dict(base, net_amount="10000", vat_amount="1700",
                               total_amount="11700")).clean
    assert parse_amount("1 129.23") == 1129.23
    assert parse_amount("12 34 56") is None
    for variant in SWEEP:
        im = apply_variant(IMAGES / "INV-003.png", variant)
        print(f"PASS: {variant}: {im.width} x {im.height}")


def probe():
    fields = GROUPS["amounts"]
    payload = {"model": MODEL, "stream": False, "think": False,
               "format": flat_schema(fields), "options": {"temperature": 0.0},
               "messages": [{"role": "system", "content": SYSTEM},
                            {"role": "user", "content": "Read these fields: " + ", ".join(fields),
                             "images": [encode(IMAGES / "INV-001.png")]}]}
    req = urllib.request.Request(ENDPOINT, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as response:
        data = json.load(response)
    msg = data.get("message", {})
    print("done_reason:", data.get("done_reason"))
    print("content:", repr(msg.get("content")))
    print("thinking:", repr(msg.get("thinking")))
    print("guard:", guard(msg.get("content") or "", msg.get("thinking") or "",
                          data.get("done_reason", ""), fields))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--think-false", action="store_true")
    if ap.parse_args().think_false:
        probe()
    else:
        checkpoint()
