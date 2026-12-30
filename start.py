"""Start Saedni on your own computer:   python start.py     (Windows: double-click start.bat)

Checks and prepares everything (packages, .env, database, Ollama, models), then starts the
server and opens the browser. Everything it prints also goes to storage/server.log."""
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / "venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
LOG = ROOT / "storage" / "server.log"


def say(text):
    print(f"[Saedni] {text}", flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} [start] {text}\n")


def stop(problem, fix):
    say(f"PROBLEM: {problem}")
    say(f"FIX:     {fix}")
    sys.exit(1)


def prepare_packages():
    if sys.version_info < (3, 10):
        stop(f"Python {sys.version.split()[0]} is too old", "Install Python 3.12 from python.org")
    works = PYTHON.exists() and subprocess.run(
        [PYTHON, "-m", "pip", "--version"], capture_output=True
    ).returncode == 0
    if not works:  # missing, or copied from another folder
        say("Creating the Python environment...")
        subprocess.run([sys.executable, "-m", "venv", "--clear", VENV], check=True)
    wanted = hashlib.sha256((ROOT / "requirements.txt").read_bytes()).hexdigest()
    stamp = VENV / "saedni-requirements"
    if not stamp.exists() or stamp.read_text() != wanted:
        say("Installing packages (a few minutes, the first time only)...")
        done = subprocess.run([PYTHON, "-m", "pip", "install", "-q", "-r", ROOT / "requirements.txt"])
        if done.returncode:
            stop("The packages could not be installed", "Check the internet connection and run again")
        stamp.write_text(wanted)


def read_env():
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.split(" #")[0].strip().strip("\"'")
    return values


def ollama_models(url):
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=5) as r:
            return {m["name"].removesuffix(":latest") for m in json.load(r)["models"]}
    except (OSError, ValueError, KeyError):
        return None


def prepare_ollama(env):
    url = env.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    program = shutil.which("ollama")
    models = ollama_models(url)
    if models is None:
        if not program:
            stop("Ollama is not installed", "Install it from https://ollama.com/download and run again")
        say("Ollama is closed. Starting it...")
        quiet = {"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}
        subprocess.Popen([program, "serve"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **quiet)
        for _ in range(30):
            time.sleep(1)
            models = ollama_models(url)
            if models is not None:
                break
        else:
            stop("Ollama did not start", "Open the Ollama app yourself and run again")
    for model in (env.get("LLM_MODEL", "qwen3.5:4b"), env.get("EMBEDDING_MODEL", "bge-m3")):
        if model.removesuffix(":latest") not in models:
            say(f"Downloading the model {model} (once)...")
            if not program or subprocess.run([program, "pull", model]).returncode:
                stop(f"The model {model} could not be downloaded",
                     f"Check its name in .env, then run: ollama pull {model}")
    say(f"Ollama is ready ({env.get('LLM_MODEL', 'qwen3.5:4b')})")


def free_port():
    for port in range(8000, 8020):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return port
        say(f"Port {port} is used by another program (an older copy of the server?). Trying the next.")
    stop("No free port between 8000 and 8019", "Restart the computer and run again")


def serve(port):
    address = f"http://localhost:{port}"
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
           "WORKER_IN_API": "true", "PUBLIC_BASE_URL": address}
    server = subprocess.Popen(
        [PYTHON, "-m", "uvicorn", "app.main:app", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace",
    )

    def open_when_ready():
        for _ in range(60):
            time.sleep(1)
            if server.poll() is not None:
                return
            try:
                urllib.request.urlopen(address + "/api/v1/health", timeout=2).close()
            except OSError:
                continue
            say(f"Running: {address}    Dashboard: {address}/app/")
            say("Keep this window open. Press Ctrl+C to stop.")
            webbrowser.open(address)
            return

    threading.Thread(target=open_when_ready, daemon=True).start()
    with LOG.open("a", encoding="utf-8") as log:
        try:
            for line in server.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
        except KeyboardInterrupt:
            pass
    try:
        code = server.wait(timeout=15)
    except (KeyboardInterrupt, subprocess.TimeoutExpired):
        server.terminate()
        return
    if code not in (0, 130, 3221225786):  # the last two are Ctrl+C
        stop("The server stopped by itself", f"Send this file for help: {LOG}")


def main():
    LOG.parent.mkdir(exist_ok=True)
    LOG.write_text("", encoding="utf-8")
    if not (ROOT / "app" / "web" / "index.html").exists():
        stop("The website files (app/web) are missing", "Extract the whole zip again")
    prepare_packages()
    say("Preparing the database...")
    setup = subprocess.run([PYTHON, ROOT / "scripts" / "setup_dev.py"], cwd=ROOT, text=True,
                           encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONUTF8": "1"},
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if setup.returncode:
        say(setup.stdout)
        stop("The database could not be prepared", f"Send this file for help: {LOG}")
    prepare_ollama(read_env())
    serve(free_port())


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
