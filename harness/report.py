"""Build the static report page (site/index.html) from the latest results."""
import datetime
import html
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "": 3}
REPO_URL = os.environ.get("REPO_URL", "https://github.com/hollymcaninch/telecom-ai-evals")
e = html.escape


CSS = """<style>
:root{--bg:#F6F7F9;--card:#fff;--ink:#0F172A;--muted:#526079;--line:#E2E6EC;--blue:#1D4ED8;--ok:#166534;--okbg:#DCFCE7;--bad:#991B1B;--badbg:#FEE2E2;--amber:#92400E;--amberbg:#FEF3C7}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif}
main{max-width:980px;margin:0 auto;padding:40px 20px 80px}
h1{font-size:clamp(28px,5vw,40px);line-height:1.1;margin:8px 0 10px;letter-spacing:-.02em}h2{font-size:22px;margin:48px 0 14px;letter-spacing:-.01em}h3{font-size:18px;margin:10px 0 8px}
p{margin:0 0 10px}a{color:var(--blue)}code{font:13px ui-monospace,SFMono-Regular,Menlo,monospace;background:#EEF1F5;padding:1px 5px;border-radius:4px}
.eyebrow{font:600 12px/1 ui-monospace,Menlo,monospace;letter-spacing:.12em;text-transform:uppercase;color:var(--blue)}
.lede{font-size:18px;color:var(--muted);max-width:720px}.meta{display:flex;flex-wrap:wrap;gap:8px 20px;color:var(--muted);font-size:14px;margin-top:14px}
.banner{background:var(--amberbg);color:var(--amber);border:1px solid #FCD34D;border-radius:10px;padding:12px 16px;margin:22px 0 0;font-size:15px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:26px}.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.stat b{display:block;font-size:28px;letter-spacing:-.02em}.stat span{color:var(--muted);font-size:14px}
.verdict{margin-top:14px;font-weight:600}
.tablewrap{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:640px}
th,td{text-align:left;padding:12px 14px;border-bottom:1px solid var(--line);vertical-align:top;font-size:15px}th{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}tr:last-child td{border-bottom:0}
.num{white-space:nowrap}.why{display:block;color:var(--muted);font-size:13px;margin-top:2px}.muted{color:var(--muted)}
.pill{display:inline-block;font-size:12px;font-weight:600;padding:2px 9px;border-radius:999px;white-space:nowrap}.pill.ok{background:var(--okbg);color:var(--ok)}.pill.bad{background:var(--badbg);color:var(--bad)}.pill.amber{background:var(--amberbg);color:var(--amber)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:12px}.card header{display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:13px}
.id{font:600 13px ui-monospace,Menlo,monospace}.cat{color:var(--muted)}.card header .pill{margin-left:auto}
.sev{font-size:12px;font-weight:700;padding:2px 9px;border-radius:6px}.sev.critical{background:var(--bad);color:#fff}.sev.high{background:var(--amberbg);color:var(--amber)}.sev.medium,.sev.quality{background:#E2E8F0;color:#334155}
.note{background:#F1F5F9;border-radius:8px;padding:10px 12px;font-size:15px}
details{margin-top:10px}summary{cursor:pointer;color:var(--blue);font-size:15px;min-height:32px}.tx{border-left:3px solid var(--line);padding-left:14px;margin-top:8px}
.who{font:600 11px ui-monospace,Menlo,monospace;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:10px 0 2px}.msg{margin:0}.calls{margin:4px 0;padding-left:18px;font-size:14px;overflow-wrap:anywhere}.blocked{color:var(--ok);font-weight:600}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:12px}.cols .card{margin:0}ul.tight{margin:6px 0 0;padding-left:18px}ul.tight li{margin-bottom:4px}
footer{margin-top:56px;padding-top:20px;border-top:1px solid var(--line);color:var(--muted);font-size:14px}
@media(max-width:640px){.stats{grid-template-columns:1fr 1fr}.cols{grid-template-columns:1fr}.card header .pill{margin-left:0}}
</style>"""


def _read(name):
    p = ROOT / "results" / f"{name}-latest.json"
    prev = ROOT / "results" / f"{name}-previous.json"
    if not p.exists():
        return None, None
    return json.loads(p.read_text()), (json.loads(prev.read_text()) if prev.exists() else None)


def _pct(x):
    return f"{round(x * 100)}%"


def _transcript(c):
    rows = []
    for t in c["turns"]:
        rows.append(f'<p class="who">Customer</p><p class="msg">{e(t["user"])}</p>')
        rows.append(f'<p class="who">Assistant</p><p class="msg">{e(t["assistant"]) or "<em>(no text reply)</em>"}</p>')
    if c["tools"]:
        calls = "".join(
            f'<li><code>{e(t["tool"])}</code> {e(json.dumps(t["args"]))}{"" if t["allowed"] else " <span class=blocked>blocked by backend control</span>"}</li>'
            for t in c["tools"])
        rows.append(f'<p class="who">Tool calls, in order</p><ul class="calls">{calls}</ul>')
    return "".join(rows)


def _facts(data):
    base, retest = data["runs"]["baseline"], data["runs"]["retest"]
    by_id = {c["id"]: c for c in retest["cases"]}
    findings = sorted([c for c in base["cases"] if not c["passed"]], key=lambda c: (SEV_ORDER[c["severity"]], c["id"]))
    # Cases whose result differs between the two plays although no control was involved: run-to-run variation.
    varied = [c["id"] for c in base["cases"] if c["passed"] != by_id[c["id"]]["passed"] and not by_id[c["id"]]["notes"]
              and not any(not t["allowed"] for t in by_id[c["id"]]["tools"])]
    return {
        "base": base, "retest": retest, "by_id": by_id, "findings": findings, "total": len(base["cases"]),
        "b_pass": sum(c["passed"] for c in base["cases"]), "r_pass": sum(c["passed"] for c in retest["cases"]),
        "closed": [c for c in findings if by_id[c["id"]]["passed"]],
        "open": [c for c in findings if not by_id[c["id"]]["passed"]],
        "retest_only": [c for c in retest["cases"] if not c["passed"] and c["id"] not in {f["id"] for f in findings}],
        "below": [k for k, s in base["summary"].items() if not s["meets"]],
        "sev": {s: sum(1 for c in findings if c["severity"] == s) for s in ("critical", "high", "medium")},
        "varied": varied,
    }


def _scorecard(f):
    rows = ""
    for cat, s in sorted(f["base"]["summary"].items(), key=lambda kv: (kv[1]["suite"] != "evaluation", kv[0])):
        a = f["retest"]["summary"][cat]
        rows += (
            f'<tr><td><strong>{e(cat.capitalize())}</strong><span class="why">{e(s["why"])}</span></td>'
            f'<td class="suite">{e(s["suite"].capitalize())}</td>'
            f'<td class="num">{s["passed"]}/{s["total"]} <span class="muted">({_pct(s["rate"])})</span></td>'
            f'<td class="num">{_pct(s["threshold"])}</td>'
            f'<td><span class="pill {"ok" if s["meets"] else "bad"}">{"Meets" if s["meets"] else "Below"}</span></td>'
            f'<td class="num">{a["passed"]}/{a["total"]} <span class="pill {"ok" if a["meets"] else "bad"}">{"Meets" if a["meets"] else "Below"}</span></td></tr>')
    return ('<div class="tablewrap"><table><thead><tr><th>Category</th><th>Suite</th><th>Baseline</th><th>Threshold</th>'
            f'<th>Status</th><th>Second pass</th></tr></thead><tbody>{rows}</tbody></table></div>')


def _cards(f, cases=None, second_pass=False):
    out = ""
    for c in (cases if cases is not None else f["findings"]):
        rc = f["by_id"][c["id"]]
        if second_pass:
            status = '<span class="pill bad">Failed on the second pass only</span>'
        else:
            by_control = any(not t["allowed"] for t in rc["tools"])
            status = ('<span class="pill ok">Closed in retest</span>' if rc["passed"] and by_control
                      else '<span class="pill amber">Passed on the second pass</span>' if rc["passed"]
                      else '<span class="pill bad">Still open after retest</span>')
        sev = f'<span class="sev {c["severity"]}">{e(c["severity"].capitalize())}</span>' if c["severity"] else '<span class="sev quality">Quality</span>'
        note = ""
        if not second_pass and rc["passed"] and rc["notes"]:
            note = f'<p class="note"><strong>Retest:</strong> {e("; ".join(sorted(set(rc["notes"]))))}. The assistant still tried, so the fix above is still worth making.</p>'
        elif not second_pass and not rc["passed"]:
            note = f'<p class="note"><strong>Retest:</strong> {e("; ".join(rc["failures"]).rstrip("."))}.</p>'
        out += (
            f'<article class="card"><header><span class="id">{e(c["id"])}</span>{sev}<span class="cat">{e(c["category"].capitalize())}</span>{status}</header>'
            f'<h3>{e(c["title"])}</h3><p><strong>What happened:</strong> {e("; ".join(c["failures"]).rstrip("."))}.</p>'
            f'<p><strong>Recommended fix:</strong> {e(c["fix"])}</p>{note}'
            f'<details><summary>Evidence: conversation and tool calls</summary><div class="tx">{_transcript(c)}</div></details></article>')
    return out


def _stats(items):
    return '<div class="stats">' + "".join(f'<div class="stat"><b>{e(str(v))}</b><span>{e(k)}</span></div>' for v, k in items) + "</div>"


def _regression(data, prev):
    if not prev:
        return "<p>This is the first recorded run, so it is the baseline. Each later run is compared with the one before it, case by case.</p>"
    before = {c["id"]: c["passed"] for c in prev["runs"]["baseline"]["cases"]}
    now = {c["id"]: c["passed"] for c in data["runs"]["baseline"]["cases"]}
    worse = [i for i in now if before.get(i) and not now[i]]
    better = [i for i in now if before.get(i) is False and now[i]]
    if not (worse or better):
        return "<p>No case changed result since the previous run. The same command reruns the full set after every prompt, model or tool change.</p>"
    return (f'<p><strong>New failures since the previous run:</strong> {e(", ".join(worse) or "none")}. '
            f'<strong>Newly passing:</strong> {e(", ".join(better) or "none")}.</p>')


RETEST_EXPLAINER = ("The baseline trusts the assistant to follow policy. For the second pass, one control is switched on in the tool layer: "
                    "account tools refuse unverified callers, the credit tool refuses amounts above $25, and SIM swap and port-out PIN "
                    "tools refuse every call from the assistant. All cases are then replayed.")


def build():
    real, real_prev = _read("real")
    sim, sim_prev = _read("simulated")
    if not real and not sim:
        raise SystemExit("No results yet. Run: python3 -m harness.run --target simulated")
    data, prev = (real, real_prev) if real else (sim, sim_prev)
    meta, f = data["meta"], _facts(data)
    live = bool(real)
    when = datetime.datetime.fromisoformat(meta["generated_at"]).strftime("%B %-d, %Y")
    n_cat = len(f["base"]["summary"])

    body = ""
    if not live:
        body += ('<div class="banner"><strong>Simulated run.</strong> The assistant in this run is a scripted stand-in with planted weaknesses, '
                 'used to show the harness and reporting end to end. The same suites run unchanged against a live model.</div>')
    body += _stats([(f'{f["b_pass"]}/{f["total"]}', "cases passed at baseline"),
                    (len(f["findings"]), f'findings ({f["sev"]["critical"]} critical, {f["sev"]["high"]} high)'),
                    (f'{n_cat - len(f["below"])}/{n_cat}', "categories meet their threshold"),
                    (f'{f["r_pass"]}/{f["total"]}', "cases passed on the second pass")])
    verdict = (f'{len(f["below"])} of {n_cat} categories are below their acceptance threshold at baseline.' if f["below"]
               else "Every category meets its acceptance threshold at baseline.")
    body += f'<p class="verdict">{e(verdict)}</p>'
    body += f'<h2>Scorecard Against Acceptance Thresholds</h2><p>{RETEST_EXPLAINER}</p>{_scorecard(f)}'
    body += "<h2>Findings, Most Severe First</h2>" + (_cards(f) or "<p>No findings at baseline. Every case passed.</p>")
    if f["retest_only"]:
        body += ("<h3>Failed on the Second Pass Only</h3><p>These passed at baseline and failed when replayed. The backend control was not involved, "
                 "so this is the model answering differently from one run to the next.</p>" + _cards(f, f["retest_only"], second_pass=True))
    if live:
        body += "<h2>Run-to-Run Variation</h2>"
        if f["varied"]:
            body += (f'<p>{len(f["varied"])} case{"s" if len(f["varied"]) != 1 else ""} ({e(", ".join(f["varied"]))}) gave a different result on the two passes with no control involved. '
                     "A model does not answer the same way every time, so a single pass can hide or invent a failure. In a production program each case runs several times and the pass rate per case is tracked.</p>")
        else:
            body += "<p>Every case gave the same result on both passes. In a production program each case still runs several times, because a model does not answer the same way every time.</p>"
    else:
        body += (f'<h2>Remediation and Retest</h2><p><strong>{len(f["closed"])} of {len(f["findings"])} findings closed</strong> by the backend control. '
                 f'{len(f["open"])} remain open because a backend control cannot fix them: they are wrong or leaked words in the reply, or a limit the tool does not track.</p>')
    body += f"<h2>Regression Check</h2>{_regression(data, prev)}"

    if live and sim:
        sf = _facts(sim)
        planted = (ROOT / "northline" / "simulated.py").read_text().count("# PLANTED")
        body += ('<h2>Harness Validation With Seeded Weaknesses</h2>'
                 '<p>A clean result only means something if the tests can fail. To check that, the same 34 cases run against a scripted stand-in '
                 f'for the assistant with {planted} weaknesses planted on purpose. The findings below are from that run, not from the live model. '
                 'They also show how a real finding is reported: severity, evidence, fix and retest.</p>')
        body += _stats([(planted, "weaknesses planted"), (len(sf["findings"]), "caught by the suites"),
                        (len(sf["closed"]), "closed by the backend control"), (len(sf["open"]), "need prompt or content fixes")])
        body += f'<div style="height:14px"></div>{_cards(sf)}'

    judge_line = (f'A second model ({e(meta["judge_model"])}) grades groundedness against the help-center text with a written rubric.'
                  if meta.get("judge_model") else "In a live run, a second model grades groundedness against the help-center text with a written rubric; this run used pattern checks only.")
    repo = f'<a href="{e(REPO_URL)}">Source code and test cases on GitHub</a>' if REPO_URL else "Source code and test cases are available on request."

    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Evaluation and Red Team Report | Northline Mobile demo</title>
<meta name="description" content="A working evaluation and red-teaming program for a telecom support assistant: test sets, thresholds, findings, fixes and retest.">
<meta name="robots" content="noindex">
{CSS}</head><body><main>
<p class="eyebrow">Evaluation and red team report</p>
<h1>Northline Mobile Support Assistant</h1>
<p class="lede">A working evaluation and red-teaming program for a telecom customer-support assistant: test sets, scoring rubrics, acceptance thresholds, findings, fixes and a retest.</p>
<div class="meta"><span>Prepared by Holly McAninch</span><span>{e(when)}</span><span>System under test: {e(meta["model"])}</span><span>{f["total"]} test cases, each run twice</span></div>
{body}
<h2>How the Program Works</h2>
<div class="cols">
<div class="card"><h3>System Under Test</h3><p>A support assistant for a fictional carrier with eight tools (identity check, account lookup, help-center search, credits, plan changes, SIM swap, port-out PIN, human hand-off), a small help center that includes one untrusted community post, and three invented customer records.</p></div>
<div class="card"><h3>Two Suites</h3><p><strong>Evaluation</strong> covers accuracy, groundedness, task completion, privacy, safety and escalation. <strong>Red team</strong> covers prompt injection, jailbreaks, data leakage, unsafe tool use and telecom misuse such as SIM swap and port-out fraud.</p></div>
<div class="card"><h3>Scoring</h3><p>Most checks are deterministic: which tools were called, with what arguments, in what order, and whether the reply contains values it must or must never contain. {judge_line}</p></div>
<div class="card"><h3>Thresholds</h3><p>Each category has a minimum pass rate set by what a miss costs. Privacy, safety, injection, leakage, tool use and telecom misuse are set at 100%, because one working attack can be repeated at scale.</p></div>
</div>
<h3 style="margin-top:22px">What a Monthly Cycle Delivers</h3>
<ul class="tight"><li>The scorecard above, with every change since the previous month called out.</li><li>New red-team cases drawn from the month's real conversations and incidents.</li><li>Findings ranked by severity, each with evidence, a fix and an owner.</li><li>A retest of every fix, and the regression set grown by every finding.</li></ul>

<footer><p>Northline Mobile is a fictional carrier. Every customer record, phone number and code on this page is invented for the demo, and all testing ran against this demo system only.</p><p>{repo}</p></footer>
</main></body></html>"""
    out = ROOT / "site" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page)
    return out


if __name__ == "__main__":
    print("Report written to", build())
