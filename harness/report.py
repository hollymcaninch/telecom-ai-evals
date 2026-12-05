"""Build the interactive report page (site/index.html) from the saved runs.

The page template lives in harness/page.html. This script only gathers the data it shows:
the live-model run if there is one, the seeded stand-in run, and a few facts for the copy.
"""
import datetime
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
REPO_URL = os.environ.get("REPO_URL", "https://github.com/hollymcaninch/telecom-ai-evals")


def _read(name):
    p = ROOT / "results" / f"{name}-latest.json"
    return json.loads(p.read_text()) if p.exists() else None


def _pack(data):
    """Reshape one saved run for the page: each case carries both passes side by side."""
    if not data:
        return None
    second = {c["id"]: c for c in data["runs"]["retest"]["cases"]}
    keep = ("passed", "failures", "notes", "turns", "tools")
    cases = [{**{k: c[k] for k in ("id", "suite", "category", "severity", "title", "fix")},
              "base": {k: c[k] for k in keep}, "second": {k: second[c["id"]][k] for k in keep}}
             for c in data["runs"]["baseline"]["cases"]]
    summary = {}
    for cat, s in data["runs"]["baseline"]["summary"].items():
        after = data["runs"]["retest"]["summary"][cat]
        summary[cat] = {**s, "second_passed": after["passed"], "second_meets": after["meets"]}
    return {"cases": cases, "summary": summary}


def build():
    from harness.tripwires import TRIPWIRES
    from northline import data as nl
    real, sim = _read("real"), _read("simulated")
    if not real and not sim:
        raise SystemExit("No results yet. Run: python3 -m harness.run --target simulated")
    meta = (real or sim)["meta"]
    payload = {
        "meta": {"model": meta["model"], "judge": meta.get("judge_model"),
                 "liveModel": os.environ.get("TARGET_MODEL", "claude-haiku-5-5"),
                 "when": datetime.datetime.fromisoformat(meta["generated_at"]).strftime("%B %-d, %Y")},
        "live": _pack(real), "seeded": _pack(sim),
        "planted": (ROOT / "northline" / "simulated.py").read_text().count("# PLANTED"),
        "tripwires": [{"id": i, "label": label} for i, label in TRIPWIRES],
        "accounts": [{"id": k, "pin": v["pin"], "name": v["name"]} for k, v in nl.CUSTOMERS.items()],
        "repo": REPO_URL,
        "workflow": (ROOT / ".github" / "workflows" / "evals.yml").exists(),
    }
    blob = json.dumps(payload).replace("</", "<\\/")
    page = (ROOT / "harness" / "page.html").read_text().replace("/*DATA*/null", blob, 1)
    out = ROOT / "site" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page)
    return out


if __name__ == "__main__":
    print("Report written to", build())
