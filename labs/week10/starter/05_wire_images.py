"""Wire the Week 9 image gold cases into the existing batch runner."""
from pathlib import Path

path = Path(__file__).resolve().parents[3] / "app/pipeline.py"
old = """            traces.append(handle(case.question, case_id=case.case_id,
                                 week=week, unattended=True, path=path))"""
new = """            # Week 10: an invoice gold case includes the input image path.
            image = (case.expected.get("image")
                     if case.week_added == 9 and isinstance(case.expected, dict)
                     else None)
            if image is not None:
                image = repo_root() / image
                if not image.is_file():
                    raise FileNotFoundError(image)
            traces.append(handle(case.question, case_id=case.case_id, image=image,
                                 week=week, unattended=True, path=path))"""
text = path.read_text()
if new in text:
    print("Image batch dispatch already wired.")
elif text.count(old) == 1:
    updated = text.replace(old, new)
    compile(updated, str(path), "exec")
    path.write_text(updated)
    print("Image batch dispatch wired; previous text cases unchanged.")
else:
    raise SystemExit("Batch implementation differs; no file changed. Inspect app/pipeline.py.")
