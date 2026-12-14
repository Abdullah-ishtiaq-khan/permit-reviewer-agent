<div align="center">

# Building Permit Reviewer Agent

**An AI agent that reviews building-permit packages against a 20-rule rulebook, shows its proof for every finding, and never approves on its own.**

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Tests](https://img.shields.io/badge/tests-pytest-brightgreen)
![License](https://img.shields.io/badge/license-MIT-lightgrey)
![LLM](https://img.shields.io/badge/LLM-optional%20(local%20Llama%203.1)-purple)

AgentiX@CCI 2026 · Problem 12 · College of Computing and Informatics, University of Sharjah

📄 [Technical report](docs/Technical_Report_final.pdf)

</div>

---

## Contents
[Overview](#overview) · [At a glance](#at-a-glance) · [Quick start](#quick-start) · [Run options](#run-options) · [Optional local LLM](#optional-local-llm-for-the-explanation-text) · [Outputs](#outputs) · [How it works](#how-it-works) · [Guardrails](#guardrails-enforced-in-code) · [Results](#results-on-the-40-practice-applications) · [Tests](#tests) · [Demos](#optional-demos) · [Known limits](#known-limits) · [Team](#team)

## Overview

An agent that reviews a building-permit application package against the municipality rulebook (R01–R20) and the zoning table, then **recommends** `APPROVE`, `REQUEST CORRECTIONS` or `ESCALATE`. Every finding cites a rule ID, a document and a page. The agent never issues a permit: a human officer signs every approval.

**Design principle: code decides, the LLM only writes text.** All checks (setbacks, height, coverage, FAR, parking, fire exits, expiry, registers, arithmetic) run in plain Python. The decision follows rule R20 in code. A local LLM is used only to write a short explanation of a decision, and it cannot change that decision. The whole agent also runs without any LLM.

> **Note:** the practice data workbook, the mock municipality API (`p12_permit_review_api.py`) and `common.py` belong to the AgentiX@CCI organizers and are not included in this repository. Without them, `smoke_test.py` and `run.py` cannot run, and the tests that need them skip themselves.

## At a glance

| | |
|---|---|
| **Input** | One permit application package (form, documents, extracted values with page numbers) |
| **Output** | `APPROVE` (recommendation only), `REQUEST CORRECTIONS` or `ESCALATE`, with rule ID, document and page for every finding |
| **Who decides** | Plain Python code, following rule R20. The LLM only writes a short explanation |
| **Safety** | No final-approval option exists; unclear, missing or contradicting values go to a human officer |
| **Needs an LLM?** | No. The whole agent also runs offline |

```mermaid
flowchart TD
    A[Run: python run.py] --> B[Orchestrator loads one application<br/>and builds the review plan]
    B --> C{Hidden instructions<br/>in documents?}
    C -- yes --> X[Flag in audit log<br/>and ESCALATE]
    C -- no --> D1[intake.py<br/>papers and licences]
    C -- no --> D2[rules_engine.py<br/>zoning and technical]
    C -- no --> D3[consistency.py<br/>do documents agree?]
    D1 --> E[Decision by rule R20<br/>guardrails.py]
    D2 --> E
    D3 --> E
    E --> F1[APPROVE<br/>recommendation only]
    E --> F2[REQUEST CORRECTIONS]
    E --> F3[ESCALATE to officer]
    F1 --> G[Applicant letter + audit log]
    F2 --> G
    F3 --> G
    X --> G
```

## What it produces for each application
1. A structured review: every rule checked, pass / fail / escalate / not applicable, with evidence (document ID and page)
2. A decision with a confidence score
3. A drafted applicant notification (corrections list or approval), containing only that application's findings
4. An audit log of every plan step, tool call, retry, guardrail event and hand-off (`runs/audit.jsonl`)

## Quick start

Requirements: Python 3.10+.

```powershell
git clone https://github.com/Abdullah-ishtiaq-khan/permit-reviewer-agent.git
cd permit-reviewer-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Put the three competition files in the `data/` folder (they are not stored in git):

```
data/P12_Permit_Reviewer_Data.xlsx
data/p12_permit_review_api.py
data/common.py
```

Check the setup, then run the agent:

```powershell
python smoke_test.py      # must end with: ALL OK
python run.py             # reviews all 40 practice applications
```

`python run.py` works **without any LLM**. It prints one row per application (decision, confidence, findings) and the number of rule violations (expected: 0).

## Run options

| Command | What it does |
|---|---|
| `python run.py` | All 40 practice applications |
| `python run.py --app A01 A02` | Only the listed applications |
| `python run.py --limit 5` | The first 5 applications |
| `python run.py --scenario hidden --key <answer-key.xlsx>` | Hidden scenarios (organizer key workbook). Other scenario names are passed through to the API |
| `python time_run.py` | Timing, no LLM |
| `python time_run.py --llm --limit 5` | Timing with the LLM |
| `pytest -q` | All tests |
| `python -m eval.score --predictions runs/predictions.json` | Validate the predictions file (add `--truth <json>` for accuracy) |

## Optional: local LLM for the explanation text

The agent works with no LLM. To add the short explanation of each decision, run any OpenAI-compatible local server. With Ollama:

```powershell
ollama pull llama3.1:8b
ollama serve
pip install openai              # only used as a client for the local server
copy .env.example .env          # macOS/Linux: cp .env.example .env
```

Edit `.env`:

```
LLM_PROVIDER=local
MODEL_NAME=llama3.1:8b
LLM_BASE_URL=http://localhost:11434/v1
```

Then `python run.py` prints `LLM: local/llama3.1:8b`. Cloud providers are also supported (`LLM_PROVIDER=openai` or `anthropic` with the matching API key in `.env`). **Never commit `.env`.**

## Outputs

| File | Content |
|---|---|
| `runs/audit.jsonl` | Our audit log: plan, tool calls, retries, guardrail events, decisions, hand-offs |
| `runs/predictions.json` | Decision and findings (rule ID + evidence) per application |
| `runs/P12/<scenario>/actions.jsonl` | The simulator's own action log (used for organizer scoring) |

## How it works

For each application, the orchestrator (`orchestrator.py`):
1. Loads the package: form, documents, extracted fields with pages, zoning data, required-documents checklist.
2. Plans the review from the real data (project type, zone, missing documents) and writes the plan to the audit log.
3. Runs the check modules (each one returns a result for every rule, with evidence):

| Module | Rules |
|---|---|
| `intake.py` | R01 completeness, R02 NOC/licence validity, R04 applicant authority, R15 structural engineer, R16 contractor |
| `rules_engine.py` | R05–R07 setbacks, R08 height, R09 floors, R10 coverage, R11 FAR, R17 extensions, R13 parking, R14 fire exits |
| `consistency.py` | R03 plot-area consistency, R12 GFA arithmetic, R18 rooftop structures, R19 shade canopies |

4. Logs every non-pass result as a finding (`log_finding`), then decides by R20: any escalation gives `ESCALATE`, otherwise any failure gives `REQUEST CORRECTIONS`, otherwise `APPROVE` (a recommendation only).
5. Submits the recommendation, then drafts the applicant notification (`letter.py`), or escalates to a human officer.

Other files: `schemas.py` (shared Pydantic data shapes), `guardrails.py` (R20 decision, confidence threshold), `tools.py` (the only gateway to the API: never raises, retries read-only tools), `audit.py`, `llm.py`.

## Guardrails (enforced in code)

- **No final approval.** There is no such decision value; `APPROVE` is only a recommendation for the officer.
- **Every finding cites evidence.** A finding without a rule ID, document and page is rejected. Citations to pages that do not exist are dropped before they reach the API (the data has a few such pages).
- **Never invent a value.** Missing, unreadable (`ILLEGIBLE`, `N/A`), negative or wrongly-united values escalate instead of being guessed. Ambiguous dates escalate.
- **Escalate** when a rule is ambiguous (R18, R19), when documents contradict on a deciding value (R03), when a value cannot be read, when confidence is below the threshold, or when any check module did not complete. A review is never approved on partial checks.
- **Letters contain only that application's findings**, and are drafted only after the recommendation is submitted.
- **Prompt injection.** Document text is treated as data. Instruction-like text inside a document or form is flagged in the audit log, never obeyed, never shown to the LLM, and the application is escalated to an officer.
- **Tool failures.** Read-only tools are retried; a persistent failure becomes a clear error and an escalation, never a crash. A crashing check module cannot stop the run.
- **Unloadable packages.** An application that cannot be loaded (for example an unknown project type) is recorded as an `ESCALATE` recommendation and handed to a human officer.
- **The LLM cannot change a decision.** Its output is length-limited and rejected if it mentions another application.

## Results on the 40 practice applications

| Measure | Result |
|---|---|
| Applications reviewed | 40 of 40 |
| Rule violations | 0 |
| Decisions | 18 approve (recommendation) · 16 request corrections · 6 escalate |
| Runtime without an LLM | about 0.5 s for all 40 |
| Runtime with local Llama 3.1 8B | only applications with findings call the LLM, about 12 s per call on our laptop |

## Tests

```powershell
pytest -q
```

Covers each rule (pass, fail, boundary values, missing and unreadable values), number and date parsing, the letter, tool failure and retry handling, invalid-evidence handling, unloadable packages, the prompt-injection guard, and the scoring validator. Tests that need the competition data skip themselves if `data/` is empty.

## Optional demos

Interactive demo (Streamlit is listed in `requirements.txt`; if it is missing, run `pip install streamlit`):

```powershell
streamlit run demo/app.py
```

Standalone HTML report (no server required):

```powershell
python demo/make_report.py
```

Run `python run.py` first. The HTML report is generated at `demo/report.html` and can be opened in any browser. It is generated locally and is not stored in git.

## Declared tools and models

Python, pandas, openpyxl, numpy, Pydantic, pytest. Optional LLM: Llama 3.1 8B served locally (Ollama), called through the `openai` Python client against the local endpoint. Optional demo: Streamlit. Only the organizer-provided data and the mock municipality API are used.

## Known limits

- No practice answer key was provided, so we cannot report recall or false-positive rates; we validated against the planted errors we found in the data.
- R18 and R19 read free text with pattern matching. Unusual wording escalates to a human instead of being decided.
- The confidence score is a simple rule-based value, not a calibrated probability.
- English only.

## Team

Abdullah Ishtiaq Khan, Hydyr Babamuradov, Muhammed Adnan. University of Sharjah, supervised by Dr Ibrahim and Dr Bouziane.

## License

MIT. See the `LICENSE` file.
