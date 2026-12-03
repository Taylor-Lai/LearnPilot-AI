"""Loopback-only chat completions endpoint used by the simulated acceptance suites."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from simulated_tutor import simulate_completion

MODEL = "learnpilot-local-fixture"


@contextmanager
def local_tutor_endpoint():
    counts = {"stream": 0, "sync": 0, "rejected": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 -- http.server dispatches by HTTP verb
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 2_000_000:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(size))
                message = data["messages"][-1]
                if data.get("model") != MODEL or message["role"] != "user":
                    raise ValueError("Unexpected model or message")
                content = json.dumps(simulate_completion(message["content"]), ensure_ascii=False)
            except (KeyError, IndexError, TypeError, ValueError, NotImplementedError):
                counts["rejected"] += 1
                self.send_error(422, "Unsupported acceptance fixture")
                return

            if data.get("stream"):
                counts["stream"] += 1
                events = []
                for start in range(0, len(content), 23):
                    choice = {"delta": {"content": content[start : start + 23]}, "finish_reason": None}
                    events.append("data: " + json.dumps({"choices": [choice]}, ensure_ascii=False))
                events.append('data: {"choices":[{"delta":{},"finish_reason":"stop"}]}')
                body = ("\n\n".join([*events, "data: [DONE]"]) + "\n\n").encode()
                mime = "text/event-stream"
            else:
                counts["sync"] += 1
                body = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]}).encode()
                mime = "application/json"
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", counts
        finally:
            server.shutdown()
            thread.join()
