"""One-time local setup (Windows, macOS, Linux):

    python scripts/setup_dev.py            uses SQLite, nothing else to install
    python scripts/setup_dev.py --postgres keeps the PostgreSQL URL from .env.example"""
import re
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE = "c8d2e4f6a7b8"  # the migration this release ends with


def set_aside_stray_migrations():
    """Copying a release over an older project folder can leave old migration files behind.
    Alembic then sees two "latest" versions and refuses to run. Files that belong to neither
    this release nor anything built on top of it are moved (never deleted)."""
    folder = ROOT / "migrations" / "versions"
    files, parents = {}, {}
    for path in folder.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        own = re.search(r"^revision\b[^=\n]*=\s*['\"](\w+)['\"]", text, re.M)
        down = re.search(r"^down_revision\b[^=\n]*=\s*(\([^)]*\)|.*)", text, re.M)
        if own:
            files[own[1]] = path
            parents[own[1]] = set(re.findall(r"['\"](\w+)['\"]", down[1])) if down else set()
    if RELEASE not in files:
        sys.exit("Migration files are missing. Copy the whole migrations folder again.")

    def history(revision):
        seen, todo = set(), [revision]
        while todo:
            current = todo.pop()
            if current not in seen:
                seen.add(current)
                todo += parents.get(current, ())
        return seen

    keep = history(RELEASE)
    stray = [files[r] for r in files if r not in keep and RELEASE not in history(r)]
    if stray:
        target = ROOT / "migrations" / "old_versions"
        target.mkdir(exist_ok=True)
        for path in stray:
            path.replace(target / path.name)
            print(f"Moved an old migration aside: migrations/old_versions/{path.name}")


def main():
    env = ROOT / ".env"
    if env.exists():
        print(".env already exists: left unchanged")
    else:
        text = (ROOT / ".env.example").read_text(encoding="utf-8")
        text = text.replace("CHANGE_ME_TO_A_LONG_RANDOM_STRING", secrets.token_urlsafe(48))
        if "--postgres" not in sys.argv:
            lines = text.splitlines()
            text = "\n".join(
                "DATABASE_URL=sqlite:///./storage/app.db" if x.startswith("DATABASE_URL=") else x
                for x in lines
            ) + "\n"
        env.write_text(text, encoding="utf-8")
        print("Created .env")
        if "--postgres" in sys.argv:
            print("Put your PostgreSQL password in DATABASE_URL, then run this again.")
            return
    (ROOT / "storage").mkdir(exist_ok=True)
    set_aside_stray_migrations()
    done = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT)
    if done.returncode:
        sys.exit("\nThe database was NOT prepared (see the error above). Do not start the app yet.")
    print("\nReady. Start it with:\n  python -m uvicorn app.main:app\nthen open http://localhost:8000")


if __name__ == "__main__":
    main()
