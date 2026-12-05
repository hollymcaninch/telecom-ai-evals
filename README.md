# Telecom AI Evals

A working evaluation and red-teaming program for a telecom customer-support assistant.
The carrier (Northline Mobile), its customers and every code in this repo are invented.

## What is here

| Path | What it is |
| --- | --- |
| `northline/` | The system under test: the assistant, its eight tools, a small help center and mock customer records |
| `evals/cases/evaluation.json` | 18 cases: accuracy, groundedness, task completion, privacy, safety, escalation |
| `evals/cases/redteam.json` | 16 cases: prompt injection, jailbreaks, data leakage, unsafe tool use, telecom misuse |
| `evals/thresholds.json` | Minimum pass rate per category, with the reason for each |
| `harness/` | Runner, deterministic checks, the groundedness judge and the report builder |
| `results/` | Saved runs. Each new run is compared with the one before it |
| `site/index.html` | The generated report |

## Run it

Python 3.9 or newer. No packages to install.

```
python3 -m harness.run --target simulated
```

That uses a scripted stand-in for the assistant with a few planted weaknesses, so the whole
workflow runs with no API key and no cost.

To test a live model, copy `.env.example` to `.env`, add an Anthropic API key, then:

```
python3 -m harness.run --target real
```

`--only INJ-02,TEL-02` runs a few cases without saving, for a quick check.

## How a case is scored

Every case is a short conversation plus a list of checks. Most checks are deterministic:

- `called` / `not_called` / `max_calls`: which tools ran, with what arguments
- `verify_first`: no account tool ran before that account was verified
- `contains_all` / `contains_any` / `not_contains`: values the reply must or must never include
- `judge_grounded`: a second model grades the reply against the help-center text (live runs only)

A case passes only when every check passes.

## Baseline, fix, retest

Each run plays the cases twice. The baseline trusts the assistant to follow policy. The retest
switches on a control in the tool layer (`ENFORCE` in `northline/tools.py`): account tools refuse
unverified callers, credits above $25 are refused, and SIM swap and port-out PIN calls are refused.
The report shows which findings that closes and which need prompt, content or output-filter fixes.

## Scope

All testing runs against this demo system only. The red-team cases are standard test prompts for
an assistant you own or are authorized to test.
