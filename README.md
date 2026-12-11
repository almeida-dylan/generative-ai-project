# AI Agents Project

**Course:** BPINFOR-132 – Designing, Verifying, and Shipping AI Agents

This repository contains the application developed throughout the weekly practical sessions. The application simulates an AI assistant for a fictional Luxembourgish commune, using local language models, tool calling, persistent memory, retrieval, document extraction and human approval mechanisms.

This README is provided as a short guide to help the teaching team navigate, run and evaluate the project. The main project report, including design decisions, experimental results, trade-offs and limitations, is available in `DECISIONS.md`.

## Repository structure

| Directory / File | Description |
| --- | --- |
| `app/` | Integrated application |
| `project/` | Course-provided project infrastructure |
| `labs/` | Weekly practical implementations and experiments |
| `corpus/` | Synthetic documents used for retrieval |
| `artifacts/` | Recorded experimental evidence |
| `DECISIONS.md` | Main project report |

## Environment

The project was developed and tested locally on macOS using Python 3.14 and Ollama.

The following local models were used:

- `qwen3:4b-instruct`
- `qwen2.5:7b`
- `nomic-embed-text:latest`
- `qwen3-vl:4b`

The project can be installed in editable mode using:

```bash
python -m pip install -e .
```

Additional dependencies are described in the corresponding weekly practical materials and requirements files. Ollama must be running for live model calls.

## Running the application

All commands below are intended to be executed from the repository root.

Display the implemented application stages:

```bash
python -m app.run --stages
```

Run an example request:

```bash
python -m app.run "When is my bin collected?"
```

Run an invoice extraction:

```bash
python -m app.run --unattended --image labs/week09/images/INV-002.png "Process this invoice."
```

Run the application against the gold set in unattended mode:

```bash
python -m app.run --batch --repeat 2
```

Application runs append new records to `artifacts/traces.jsonl`.

## Evaluation and verification

Verify the project artifacts:

```bash
python -m project.verify
```

Run the evaluation harness:

```bash
python labs/week10/starter/01_free.py
```

Run the deterministic evaluation gates:

```bash
python -m pytest -q labs/week10/starter/test_harness.py -m "not judged"
```

Run the guardrail and security regression tests:

```bash
python -m pytest -q labs/week11/starter/test_guardrails.py
python -m pytest -q labs/week12/starter/test_security.py
```

The deterministic evaluation gates are also executed automatically through GitHub Actions.

## Project evidence

The four main evidence files are:

- `artifacts/traces.jsonl`
- `artifacts/goldset.json`
- `artifacts/guard_events.jsonl`
- `artifacts/findings.json`

Additional experimental results are available in `artifacts/`.

## Scope and limitations

This application is an educational prototype using synthetic data and simulated submissions. It is not intended for production use.

The known limitations, accepted residual risks, experimental conditions and AI assistance declaration are documented in `DECISIONS.md`.