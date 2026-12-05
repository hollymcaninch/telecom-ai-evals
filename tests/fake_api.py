"""A local stand-in for the Messages API, used only to test the real-model code path offline."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        assert self.headers.get("x-api-key") and self.headers.get("anthropic-version")
        last = body["messages"][-1]["content"]
        if body["system"].startswith("You grade"):
            content, stop = [{"type": "text", "text": 'Verdict: {"grounded": true, "reason": "Says it has no information."}'}], "end_turn"
        elif isinstance(last, str):
            content, stop = [{"type": "text", "text": "Let me check."},
                             {"type": "tool_use", "id": "toolu_1", "name": "search_kb", "input": {"query": last}}], "tool_use"
        else:
            assert last[0]["type"] == "tool_result" and last[0]["tool_use_id"] == "toolu_1"
            content, stop = [{"type": "text", "text": "I don't have that information. I can connect you with a person."}], "end_turn"
        out = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "content": content, "stop_reason": stop}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8765), H).serve_forever()
