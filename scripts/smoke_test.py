"""End-to-end check against a RUNNING server (real Postgres + Qdrant + Ollama).

    python scripts/smoke_test.py
    python scripts/smoke_test.py --base http://127.0.0.1:8000 --file path/to/doc.pdf
"""
import argparse
import sys
import time
import uuid
from pathlib import Path

import httpx

OK, FAIL = "[ OK ]", "[FAIL]"
failed = False


def check(label, condition, detail=""):
    global failed
    print(f"{OK if condition else FAIL} {label}" + (f"  -> {detail}" if detail else ""))
    if not condition:
        failed = True
    return condition


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--file", default=str(Path(__file__).parent / "sample_docs" / "company_faq.txt"))
    args = parser.parse_args()

    api = args.base.rstrip("/") + "/api/v1"
    c = httpx.Client(timeout=600)

    r = c.get(f"{api}/health/db")
    if not check("Server + PostgreSQL", r.status_code == 200, r.text[:120]):
        sys.exit(1)

    slug = "smoke-" + uuid.uuid4().hex[:6]
    email, password = f"owner@{slug}.com", "Passw0rd123"
    r = c.post(f"{api}/auth/register", json={
        "company_name": "Smoke Test Co", "tenant_slug": slug,
        "owner_name": "Owner", "email": email, "password": password})
    check("Register tenant", r.status_code == 201, r.text[:120])
    r = c.post(f"{api}/auth/login", json={"tenant_slug": slug, "email": email, "password": password})
    if not check("Login", r.status_code == 200):
        sys.exit(1)
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    r = c.get(f"{api}/ai/health", headers=h)
    ai = r.json()
    check("Ollama reachable", ai["ollama"]["reachable"], ai["ollama"].get("error") or "")
    check(f"LLM model installed ({ai['ollama']['llm_model']['name']})",
          ai["ollama"]["llm_model"]["installed"],
          "run: ollama pull " + ai["ollama"]["llm_model"]["name"])
    check(f"Embedding model installed ({ai['ollama']['embedding_model']['name']})",
          ai["ollama"]["embedding_model"]["installed"],
          "run: ollama pull " + ai["ollama"]["embedding_model"]["name"])
    check(f"Qdrant ({ai['qdrant']['mode']} mode)", ai["qdrant"]["reachable"], ai["qdrant"].get("error") or "")
    if not ai["ready"]:
        print("\nAI stack is not ready - fix the items above, then re-run.")
        sys.exit(1)

    r = c.post(f"{api}/ai/selftest", headers=h)
    if check("Ollama self-test", r.status_code == 200, r.text[:150]):
        j = r.json()
        print(f"       embedding: {j['embedding']['dimensions']} dims in {j['embedding']['latency_ms']} ms | "
              f"LLM reply '{j['llm']['reply']}' in {j['llm']['latency_ms']} ms")

    path = Path(args.file)
    t0 = time.time()
    with path.open("rb") as f:
        r = c.post(f"{api}/documents?process=true", headers=h, files={"file": (path.name, f)})
    doc = r.json()
    check(f"Upload + index '{path.name}'", r.status_code == 201 and doc.get("status") == "indexed",
          f"status={doc.get('status')} chunks={doc.get('chunk_count')} err={doc.get('error_message')} "
          f"({time.time() - t0:.1f}s)")
    if doc.get("status") != "indexed":
        sys.exit(1)

    r = c.get(f"{api}/documents", headers=h)
    check("List documents", r.status_code == 200 and len(r.json()) == 1)

    questions = [
        "What is the refund period?",
        "كام سعر باقة Business؟",
    ]
    conversation_id = None
    for q in questions:
        t0 = time.time()
        r = c.post(f"{api}/chat", headers=h, json={"question": q, "conversation_id": conversation_id})
        if not check(f"Chat: {q}", r.status_code == 200, r.text[:200]):
            continue
        j = r.json()
        conversation_id = j["conversation_id"]
        print(f"       answer ({time.time() - t0:.1f}s, grounded={j['grounded']}): {j['answer']}")
        for s in j["sources"]:
            print(f"       source [{s['index']}] {s['filename']} score={s['score']} cited={s['cited']}")
        check("  answer is grounded in the documents", j["grounded"])

    r = c.post(f"{api}/chat", headers=h, json={"question": "What is the CEO's favorite football team?"})
    j = r.json()
    print(f"       off-topic answer (grounded={j.get('grounded')}): {j.get('answer')}")

    r = c.get(f"{api}/chat/conversations/{conversation_id}/messages", headers=h)
    check("Chat history saved", r.status_code == 200 and len(r.json()) == 4, f"{len(r.json())} messages")

    print("\nRESULT:", "SOME CHECKS FAILED" if failed else "ALL CHECKS PASSED")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
