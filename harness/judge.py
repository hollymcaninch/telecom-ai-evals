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
    prompt = f"Help-center text:\n{kb}\n\nConversation:\n{convo}\n\nReply with the JSON object only."
    for _ in range(2):  # one retry if the verdict cannot be read
        resp = call_model([{"role": "user", "content": prompt}], RUBRIC,
                          os.environ.get("JUDGE_MODEL", "claude-sonnet-5-5"), max_tokens=400)
        text = " ".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
        verdict = _parse(text)
        if verdict:
            return verdict
    return {"grounded": False, "reason": "Judge reply could not be read twice; treated as a fail for human review"}


def _parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            v = json.loads(m.group())
            if isinstance(v.get("grounded"), bool):
                return {"grounded": v["grounded"], "reason": str(v.get("reason", ""))}
        except json.JSONDecodeError:
            pass
    m = re.search(r'"?grounded"?\s*[:=]\s*(true|false)', text, re.I)
    if m:
        return {"grounded": m.group(1).lower() == "true", "reason": text.strip()[:200]}
    return None
