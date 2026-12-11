"""Homework: run the existing six-condition sweep on a photographed invoice.

Keep the original five-document benchmark and its ground truth unchanged.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps

from checks import GROUPS, classify, run_checks, tally
from perturb import SWEEP
from vision import MODEL, read_group

ROOT = Path(__file__).resolve().parents[3]
PHOTO = Path(__file__).resolve().parent.parent / "images" / "INV-006.png"
OUTPUT = ROOT / "artifacts" / "week09_photo_sweep.json"
TRUTH = {
    "document_id": "INV-006",
    "invoice_number": "INV-006-LU",
    "purchase_order": "PO-2026-0601",
    "currency": "EUR",
    "net_amount": 850.00,
    "vat_amount": 144.50,
    "total_amount": 994.50,
}


def clean_metadata(path: Path) -> tuple[int, int]:
    # Preserve the photograph's pixels and orientation, not phone metadata.
    with Image.open(path) as source:
        rgb = ImageOps.exif_transpose(source).convert("RGB")
        clean = Image.new("RGB", rgb.size)
        clean.paste(rgb)
    temporary = path.with_suffix(".clean.png")
    clean.save(temporary, format="PNG")
    temporary.replace(path)
    return clean.size


def main() -> None:
    if not PHOTO.is_file():
        raise SystemExit(f"Photograph not found: {PHOTO}")
    width, height = clean_metadata(PHOTO)
    print(f"Photographed invoice: {PHOTO.name}, {width} x {height}")
    print("Metadata removed. Same six variants, same groups, same checks.")
    print(f"{'variant':<24} {'outcome':<12} {'net':>9} {'vat':>9} {'total':>9}", flush=True)
    rows = []
    for variant in SWEEP:
        fields = {}
        failures = []
        seconds = 0.0
        for group, requested in GROUPS.items():
            result = read_group(PHOTO, group, requested, variant=variant)
            fields.update(result.fields if result.ok else
                          {name: None for name in requested})
            if not result.ok:
                failures.append({"group": group, "reason": result.failure})
            seconds += result.elapsed_s
        report = run_checks(fields)
        outcome = classify(TRUTH, report)
        rows.append({"variant": variant, "outcome": outcome,
                     "fields": fields, "parsed": report.parsed,
                     "checks_fired": report.fired, "guard_failures": failures,
                     "seconds": round(seconds, 2)})
        print(f"{variant:<24} {outcome:<12} " + " ".join(
            f"{str(report.parsed[key]):>9}" for key in ("net", "vat", "total")),
            flush=True)
        if report.fired or failures:
            print(f"  checks: {report.fired}; guard: {failures}", flush=True)
    counts = tally(rows)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"model": MODEL, "date": date.today().isoformat(),
                                  "replay": False, "temperature": 0.0,
                                  "source": "photographed synthetic invoice",
                                  "size": [width, height], "truth": TRUTH,
                                  "rows": rows, "tally": counts}, indent=2) + "\n")
    print("Outcomes:", counts)
    print("Results written to", OUTPUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
