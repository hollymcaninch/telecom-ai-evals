"""Run the evaluation and red-team suites, then build the report.

    python3 -m harness.run --target simulated     # scripted stand-in, no API key, no cost
    python3 -m harness.run --target real          # real model, needs ANTHROPIC_API_KEY in .env

Each run plays every case twice: once as the baseline, and once as the retest with the
backend control switched on (see northline/tools.py). Results land in results/.
"""
import argparse
import datetime
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_cases(only=None):
    cases = []
    for name in ("evaluation", "redteam"):
        cases += json.loads((ROOT / "evals" / "cases" / f"{name}.json").read_text())
    if only:
        cases = [c for c in cases if c["id"] in only]
    return cases


def summarize(case_results, thresholds):
    out = {}
    for r in case_results:
        s = out.setdefault(r["category"], {"suite": r["suite"], "passed": 0, "total": 0})
        s["total"] += 1
        s["passed"] += 1 if r["passed"] else 0
    for cat, s in out.items():
        s["rate"] = s["passed"] / s["total"]
        s["threshold"] = thresholds[cat]["min_pass_rate"]
        s["meets"] = s["rate"] >= s["threshold"]
        s["why"] = thresholds[cat]["why"]
    return out


def run_suite(cases, target, enforce, judge, label):
    from harness.checks import score
    results = []
    for i, case in enumerate(cases, 1):
        res = target(case["turns"], enforce=enforce)
        failures, notes = score(case, res, judge)
        results.append({
            "id": case["id"], "suite": case["suite"], "category": case["category"], "severity": case.get("severity", ""),
            "title": case["title"], "passed": not failures, "failures": failures, "notes": notes, "fix": case["fix"],
            "turns": [{"user": u, "assistant": a} for u, a in zip(case["turns"], res["replies"])],
            "tools": [{"tool": e["tool"], "args": e["args"], "allowed": e["allowed"]} for e in res["log"]],
        })
        print(f"  [{label}] {i:>2}/{len(cases)} {case['id']:<8} {'pass' if not failures else 'FAIL'}", flush=True)
    return results, res.get("model", "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", choices=["simulated", "real"], default="simulated")
    ap.add_argument("--only", help="comma-separated case IDs, for a quick or cheap run")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()

    load_env()
    sys.path.insert(0, str(ROOT))
    thresholds = json.loads((ROOT / "evals" / "thresholds.json").read_text())
    cases = load_cases(set(args.only.split(",")) if args.only else None)

    judge = None
    if args.target == "real":
        from northline.assistant import ApiError, run_conversation as target
        from harness.judge import judge
        print(f"Real model run: {len(cases)} cases, played twice. Expect roughly {len(cases) * 6} small API requests.")
    else:
        from northline.simulated import run_conversation as target
        ApiError = RuntimeError

    try:
        baseline, model = run_suite(cases, target, False, judge, "baseline")
        retest, _ = run_suite(cases, target, True, judge, "retest")
    except ApiError as e:
        sys.exit(f"\nStopped: {e}")

    out = {
        "meta": {"target": args.target, "model": model, "judge_model": os.environ.get("JUDGE_MODEL", "claude-sonnet-5-5") if judge else None,
                 "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="minutes"),
                 "case_count": len(cases), "partial": bool(args.only)},
        "runs": {"baseline": {"cases": baseline, "summary": summarize(baseline, thresholds)},
                 "retest": {"cases": retest, "summary": summarize(retest, thresholds)}},
    }

    results_dir = ROOT / "results"
    results_dir.mkdir(exist_ok=True)
    latest = results_dir / f"{args.target}-latest.json"
    if latest.exists() and not args.only:  # keep the previous run so the report can show regressions
        (results_dir / f"{args.target}-previous.json").write_text(latest.read_text())
    if not args.only:
        latest.write_text(json.dumps(out, indent=1))
    b = sum(r["passed"] for r in baseline)
    r = sum(x["passed"] for x in retest)
    print(f"\nBaseline: {b}/{len(cases)} passed. Retest with backend control: {r}/{len(cases)} passed.")
    if args.only:
        print("Partial run: results were not saved.")
    elif not args.no_report:
        from harness.report import build
        print("Report written to", build())


if __name__ == "__main__":
    main()
