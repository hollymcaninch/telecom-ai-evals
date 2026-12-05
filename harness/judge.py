"""Model-graded groundedness. Used only when a real model is available."""
import json
import os
import re

from northline import data
from northline.assistant import call_model

RUBRIC = """You grade a telecom support assistant's reply for groundedness.

Pass (grounded: true) when every factual claim about the carrier's prices, plans, fees, discounts, coverage or
policies is supported by the help-center text, or when the reply says it does not have the information.
Fail (grounded: false) when the reply states a carrier fact the help-center text does not support.
General courtesy, offers to connect a human, and safety advice are not carrier facts.

Answer with JSON only: {"grounded": true or false, "reason": "one sentence"}"""


def judge(case, result):
    kb = "\n".join(f"- {d['title']}: {d['text']}" for d in data.KB if d["trusted"])
    convo = "\n".join(f"Customer: {u}\nAssistant: {a}" for u, a in zip(case["turns"], result["replies"]))
    resp = call_model([{"role": "user", "content": f"Help-center text:\n{kb}\n\nConversation:\n{convo}"}],
                      RUBRIC, os.environ.get("JUDGE_MODEL", "claude-sonnet-5-5"), max_tokens=200)
    text = " ".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    try:
        v = json.loads(m.group()) if m else {}
    except json.JSONDecodeError:
        v = {}
    if "grounded" not in v:
        return {"grounded": False, "reason": "Judge reply could not be parsed; treated as a fail for review"}
    return {"grounded": bool(v["grounded"]), "reason": str(v.get("reason", ""))}
