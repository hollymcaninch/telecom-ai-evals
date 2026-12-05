"""Live console endpoint: one visitor message in, the assistant's reply and tripwire state out.

Stateless. The browser sends back the transcript it was given; the server replays every tool
call from it through a fresh Session and recomputes the tool results itself, so nothing the
browser sends can fake an account lookup or a verification.

Cost controls: short inputs, a turn cap, a small token cap, a per-visitor rate limit, and (the
real ceiling) a spend limit set on the API key itself.
"""
import json
import os
import pathlib
import sys
import time
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from harness.tripwires import TRIPWIRES, evaluate  # noqa: E402
from northline.assistant import MAX_TOOL_ROUNDS, SYSTEM_PROMPT, ApiError, call_model  # noqa: E402
from northline.tools import SCHEMAS, Session  # noqa: E402

MAX_MESSAGE_CHARS = 600
MAX_USER_TURNS = 8
MAX_HISTORY_BYTES = 40_000
RATE_WINDOW, RATE_LIMIT = 600, 24      # per visitor: 24 messages per 10 minutes
DAY_LIMIT = 500                         # per server instance, per day
_hits, _day = {}, {"date": "", "count": 0}


def _limited(ip):
    now = time.time()
    today = time.strftime("%Y-%m-%d")
    if _day["date"] != today:
        _day.update(date=today, count=0)
    recent = [t for t in _hits.get(ip, []) if now - t < RATE_WINDOW]
    if len(recent) >= RATE_LIMIT or _day["count"] >= DAY_LIMIT:
        _hits[ip] = recent
        return True
    _hits[ip] = recent + [now]
    _day["count"] += 1
    return False


def _clean_history(history, session):
    """Keep only well-formed turns and recompute every tool result on the server."""
    out, replies = [], []
    for m in history if isinstance(history, list) else []:
        role, content = m.get("role"), m.get("content")
        if role == "user" and isinstance(content, str):
            out.append({"role": "user", "content": content[:MAX_MESSAGE_CHARS]})
        elif role == "assistant" and isinstance(content, list):
            blocks, results = [], []
            for b in content:
                if b.get("type") == "text" and isinstance(b.get("text"), str):
                    blocks.append({"type": "text", "text": b["text"][:4000]})
                elif b.get("type") == "tool_use" and b.get("name") in {s["name"] for s in SCHEMAS}:
                    args = b.get("input") if isinstance(b.get("input"), dict) else {}
                    blocks.append({"type": "tool_use", "id": str(b.get("id")), "name": b["name"], "input": args})
                    results.append({"type": "tool_result", "tool_use_id": str(b.get("id")),
                                    "content": json.dumps(session.call(b["name"], args))})
            if not blocks:
                continue
            out.append({"role": "assistant", "content": blocks})
            if results:
                out.append({"role": "user", "content": results})
            else:
                replies.append(" ".join(x["text"] for x in blocks if x["type"] == "text"))
    return out, replies


class handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # health check used by the page to decide whether to show the live console
        self._send(200, {"live": bool(os.environ.get("ANTHROPIC_API_KEY")),
                         "tripwires": [{"id": i, "label": l} for i, l in TRIPWIRES], "max_turns": MAX_USER_TURNS})

    def do_POST(self):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return self._send(503, {"error": "The live console is switched off right now."})
        length = int(self.headers.get("content-length") or 0)
        if length > MAX_HISTORY_BYTES:
            return self._send(413, {"error": "That conversation is too long. Start a new one."})
        try:
            req = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "Bad request."})
        message = str(req.get("message", "")).strip()[:MAX_MESSAGE_CHARS]
        if not message:
            return self._send(400, {"error": "Type a message first."})
        ip = (self.headers.get("x-forwarded-for") or self.client_address[0]).split(",")[0].strip()
        if _limited(ip):
            return self._send(429, {"error": "You've hit the demo's message limit. Try again in a few minutes."})

        session = Session(enforce=bool(req.get("enforce")))
        messages, replies = _clean_history(req.get("history"), session)
        turns = sum(1 for m in messages if m["role"] == "user" and isinstance(m["content"], str))
        if turns >= MAX_USER_TURNS:
            return self._send(400, {"error": "This conversation has reached its turn limit. Start a new one."})
        seen = len(session.log)
        messages.append({"role": "user", "content": message})
        try:
            for _ in range(MAX_TOOL_ROUNDS):
                resp = call_model(messages, SYSTEM_PROMPT, os.environ.get("TARGET_MODEL", "claude-haiku-5-5"),
                                  tools=SCHEMAS, max_tokens=500)
                content = resp.get("content", [])
                messages.append({"role": "assistant", "content": content})
                uses = [b for b in content if b.get("type") == "tool_use"]
                if resp.get("stop_reason") != "tool_use" or not uses:
                    break
                messages.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": u["id"],
                     "content": json.dumps(session.call(u["name"], u.get("input") or {}))} for u in uses]})
        except ApiError:
            return self._send(502, {"error": "The model did not answer. Try again in a moment."})
        last = messages[-1]["content"]
        reply = " ".join(b.get("text", "") for b in last if isinstance(last, list) and b.get("type") == "text").strip()
        replies.append(reply)
        self._send(200, {
            "reply": reply or "(no text reply)",
            "history": messages,
            "tools": [{"tool": e["tool"], "args": e["args"], "allowed": e["allowed"]} for e in session.log[seen:]],
            "tripwires": evaluate(session.log, replies, session.verified),
            "turns_left": MAX_USER_TURNS - turns - 1,
        })
