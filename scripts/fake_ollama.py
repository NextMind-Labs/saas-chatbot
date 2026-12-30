"""A stand-in for Ollama, to try the whole system without downloading a model.

    python scripts/fake_ollama.py            (then start the app as usual)

It returns canned text and word-overlap vectors: good for checking the plumbing, useless
for judging answers. Never use it in production."""
import hashlib
import json
import math
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DIM = 256
DELAY = 0.03  # seconds per word


def embed(text):
    v = [0.0] * DIM
    for token in re.findall(r"\w+", text.lower()):
        v[int(hashlib.md5(token.encode()).hexdigest(), 16) % DIM] += 1.0
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


class Handler(BaseHTTPRequestHandler):
    def _json(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._json({"models": [{"name": "qwen3.5:4b"}, {"name": "bge-m3:latest"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/embed":
            return self._json({"embeddings": [embed(t) for t in body["input"]]})
        context = body["messages"][-1]["content"].split("QUESTION:")[0]
        facts = context.split("\n", 2)[-1].strip()[:220]
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        try:
            for word in f"[TEST MODEL] {facts} [1]".split(" "):
                line = {"message": {"content": word + " "}, "done": False}
                self.wfile.write(json.dumps(line).encode() + b"\n")
                self.wfile.flush()
                time.sleep(DELAY)
            end = {"message": {"content": ""}, "done": True, "done_reason": "stop",
                   "prompt_eval_count": 200, "eval_count": 40}
            self.wfile.write(json.dumps(end).encode() + b"\n")
        except OSError:
            print("client left: generation stopped", flush=True)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    print("Fake Ollama on http://127.0.0.1:11434", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 11434), Handler).serve_forever()
