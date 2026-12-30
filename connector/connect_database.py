"""Connects a company database to the assistant and keeps it up to date.

    python connect_database.py            first run asks a few questions, then keeps syncing
    python connect_database.py --once     one sync and exit (for cron / Task Scheduler)
    python connect_database.py --setup    choose the tables again

It runs next to YOUR database. It only reads, it sends only the tables and columns you pick,
and your database password never leaves this computer (it is kept in connector.json)."""
import getpass
import html
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

CONFIG = Path(__file__).with_name("connector.json")
PRIVATE_TABLE = re.compile(
    r"user|account|session|payment|order|invoice|token|student|enrol|customer|message|log|"
    r"migration|otp|audit|submission|attempt|progress|notification|cart|employee|salar", re.I)
PRIVATE_COLUMN = re.compile(
    r"password|passwd|hash|token|secret|e_?mail|phone|mobile|address|national|passport|card|"
    r"iban|salary|birth|otp|api_?key|\bip\b", re.I)
TITLES = ("title", "name", "title_ar", "name_ar", "title_en", "name_en", "question", "subject")


def need(module, package):
    try:
        __import__(module)
    except ImportError:
        print(f"Installing {package}...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", package], check=True)


need("sqlalchemy", "sqlalchemy")
need("httpx", "httpx")
import httpx  # noqa: E402
import sqlalchemy as sa  # noqa: E402


# ------------------------------------------------------------------ database


def clean_url(raw):
    """Accepts the DATABASE_URL of most projects (Prisma, Laravel, Django...).
    Returns (url for SQLAlchemy, schema)."""
    url = sa.make_url(raw.strip().strip("\"'"))
    kind = url.drivername.split("+")[0].lower()
    if kind in ("postgres", "postgresql"):
        need("psycopg2", "psycopg2-binary")
        driver = "postgresql+psycopg2"
    elif kind in ("mysql", "mariadb"):
        need("pymysql", "pymysql[rsa]")
        driver = "mysql+pymysql"
    elif kind == "sqlite":
        return url, None
    else:
        sys.exit(f"This database type is not supported: {kind}. Use MySQL, MariaDB or PostgreSQL.")
    schema = url.query.get("schema")
    ssl = {k: v for k, v in url.query.items() if k == "sslmode"}  # others belong to other tools
    url = url.set(drivername=driver, query=ssl)
    if driver.startswith("mysql"):
        url = url.set(query={"charset": "utf8mb4"})
    return url, schema


def connect(config):
    url, schema = clean_url(config["database_url"])
    return sa.create_engine(url, pool_pre_ping=True), schema


def read_only(connection):
    if connection.dialect.name in ("postgresql", "mysql"):
        connection.execute(sa.text("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"
                                   if connection.dialect.name == "postgresql"
                                   else "SET SESSION TRANSACTION READ ONLY"))
        connection.commit()


def plain(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    text = str(value)
    if "<" in text:  # rich-text editors store HTML
        text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", text)))
    return re.sub(r"[ \t]+", " ", text).strip()


def documents(engine, schema, tables):
    """Yields (external id, title, text)."""
    with engine.connect() as connection:
        read_only(connection)
        for t in tables:
            table = sa.Table(t["table"], sa.MetaData(), schema=schema, autoload_with=connection)
            key = table.c[t["key"]]
            query = sa.select(key.label("saedni_key"), *[table.c[c] for c in t["columns"]]).order_by(key)
            if t.get("filter"):
                query = query.where(sa.text(t["filter"]))
            group, group_no = [], 0
            for row in connection.execute(query).mappings():
                fields = [(c, plain(row[c])) for c in t["columns"] if row[c] is not None]
                body = "\n".join(f"{c}: {v}" for c, v in fields if v)
                title = next((v for c, v in fields if c == t["title"]), "") or f"{t['table']} {row['saedni_key']}"
                if t["group"] == 1:
                    yield f"db:{t['table']}:{row['saedni_key']}"[:200], title[:190], f"{t['table']}\n{body}"
                    continue
                group.append(body)
                if len(group) == t["group"]:
                    yield f"db:{t['table']}:group-{group_no}", f"{t['table']} {group_no + 1}", "\n\n".join(group)
                    group, group_no = [], group_no + 1
            if group:
                yield f"db:{t['table']}:group-{group_no}", f"{t['table']} {group_no + 1}", "\n\n".join(group)


# ------------------------------------------------------------------ assistant


class Assistant:
    def __init__(self, config):
        self.http = httpx.Client(
            base_url=config["chatbot_url"].rstrip("/") + "/api/v1/integration",
            headers={"X-API-Key": config["api_key"]}, timeout=60,
        )

    def call(self, method, path, **kwargs):
        for _ in range(20):
            response = self.http.request(method, path, **kwargs)
            if response.status_code != 429:
                return response
            time.sleep(min(int(response.headers.get("Retry-After", 30)), 60))
        return response

    def check(self):
        response = self.call("GET", "/tenant")
        if response.status_code == 401:
            return "The API key is wrong or was revoked"
        if response.status_code != 200:
            return f"The assistant answered HTTP {response.status_code}"
        if "documents:write" not in response.json()["scopes"]:
            return "This key may not add files. Create one with the 'add and delete files' permission"


def sync(config):
    engine, schema = connect(config)
    assistant = Assistant(config)
    before, now, changed = set(config.get("sent", [])), set(), 0
    try:
        for external_id, title, text in documents(engine, schema, config["tables"]):
            if len(text) < 20:
                continue
            response = assistant.call("PUT", "/documents/text", json={
                "external_id": external_id, "title": title, "text": text[:900_000]})
            if response.status_code not in (200, 202):
                detail = response.json().get("detail", "") if "json" in response.headers.get(
                    "content-type", "") else ""
                raise RuntimeError(f"HTTP {response.status_code} {detail}")
            now.add(external_id)
            changed += response.status_code == 202
    except BaseException:
        config["sent"] = sorted(before | now)  # remember what was sent, delete nothing
        save(config)
        raise
    finally:
        engine.dispose()
    for external_id in before - now:  # rows that no longer exist or are now filtered out
        response = assistant.call("DELETE", "/documents", params={"external_id": external_id})
        if response.status_code not in (200, 404):
            now.add(external_id)  # try again next time
    config["sent"] = sorted(now)
    save(config)
    print(f"{datetime.now():%H:%M} synced: {len(now)} records, {changed} changed, "
          f"{len(before - now)} removed", flush=True)


# ------------------------------------------------------------------ setup


def save(config):
    temporary = CONFIG.with_suffix(".tmp")
    temporary.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(temporary, 0o600)
    temporary.replace(CONFIG)


def ask(question, default=""):
    answer = input(f"{question}{f' [{default}]' if default else ''}: ").strip()
    return answer or default


def pick(question, count):
    while True:
        answer = ask(question).replace(" ", "")
        try:
            chosen = [int(x) for x in answer.split(",") if x]
        except ValueError:
            chosen = []
        if chosen and all(1 <= x <= count for x in chosen):
            return [x - 1 for x in dict.fromkeys(chosen)]
        print("  Write the numbers separated by commas, for example: 1,3")


def choose_table(connection, inspector, name, schema):
    columns = [c["name"] for c in inspector.get_columns(name, schema=schema)]
    keys = inspector.get_pk_constraint(name, schema=schema)["constrained_columns"]
    hidden = [c for c in columns if PRIVATE_COLUMN.search(c)]
    offered = [c for c in columns if c not in hidden]
    print(f"\n--- {name}")
    for i, c in enumerate(offered, 1):
        print(f"  {i:2}. {c}")
    if hidden:
        print(f"  (never sent, they look private: {', '.join(hidden)})")
    chosen = [offered[i] for i in pick("Columns the assistant may read (numbers)", len(offered))]
    title = next((c for t in TITLES for c in chosen if c.lower() == t), chosen[0])
    print("  Optional filter in SQL, so that drafts stay out. Example:  published = true")
    condition = ask("Filter (Enter for none)")
    table = sa.Table(name, sa.MetaData(), schema=schema, autoload_with=connection)
    query = sa.select(sa.func.count()).select_from(table)
    if condition:
        query = query.where(sa.text(condition))
    rows = connection.execute(query).scalar()
    print(f"  {rows} rows will be sent")
    return {"table": name, "key": keys[0] if keys else chosen[0], "title": title,
            "columns": chosen, "filter": condition, "group": 1 if rows <= 60 else 25}


def setup():
    print(__doc__.split("\n\n")[2], "\n")
    old = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    config = {"sent": old.get("sent", [])}
    config["chatbot_url"] = ask("Assistant address", old.get("chatbot_url", "http://localhost:8000"))
    while True:
        print("Dashboard > Connect > New key, with the permission to add and delete files.")
        config["api_key"] = getpass.getpass("API key (hidden while you paste): ").strip()
        try:
            problem = Assistant(config).check()
        except httpx.HTTPError:
            problem = f"Nothing answers at {config['chatbot_url']}. Is the assistant running?"
        if not problem:
            break
        print("  " + problem)
        config["chatbot_url"] = ask("Assistant address", config["chatbot_url"])
    while True:
        print("\nThe DATABASE_URL line in your website's .env file, for example:")
        print("  mysql://user:password@host:3306/database   or   postgresql://...")
        config["database_url"] = getpass.getpass("Database URL (hidden while you paste): ").strip()
        try:
            engine, schema = connect(config)
            connection = engine.connect()
            break
        except (sa.exc.SQLAlchemyError, ValueError) as exc:
            print(f"  Could not connect: {str(getattr(exc, 'orig', exc))[:300]}")
    with connection:
        read_only(connection)
        inspector = sa.inspect(connection)
        tables = sorted(inspector.get_table_names(schema=schema))
        private = [t for t in tables if PRIVATE_TABLE.search(t)]
        offered = [t for t in tables if t not in private]
        print("\nTables:")
        for i, t in enumerate(offered + private, 1):
            print(f"  {i:2}. {t}{'     <-- looks private' if t in private else ''}")
        print("\nPick only what any visitor may read. Whatever you send can appear in an answer.")
        config["tables"] = []
        for i in pick("Tables to send (numbers)", len(tables)):
            name = (offered + private)[i]
            if name in private and ask(f"'{name}' looks private. Type its name to send it anyway") != name:
                print("  Skipped")
                continue
            config["tables"].append(choose_table(connection, inspector, name, schema))
    engine.dispose()
    if not config["tables"]:
        sys.exit("No table was chosen")
    minutes = ask("\nSync every how many minutes", "30")
    config["every_minutes"] = max(5, int(minutes)) if minutes.isdigit() else 30
    save(config)
    return config


def main():
    config = setup() if "--setup" in sys.argv or not CONFIG.exists() else json.loads(
        CONFIG.read_text(encoding="utf-8"))
    once = "--once" in sys.argv
    if not once:
        print(f"Syncing every {config['every_minutes']} minutes. Keep this window open.")
    while True:
        try:
            sync(config)
        except (httpx.HTTPError, sa.exc.SQLAlchemyError, RuntimeError) as exc:
            print(f"{datetime.now():%H:%M} NOT synced: {str(getattr(exc, 'orig', None) or exc)[:300]}",
                  flush=True)
            if once:
                sys.exit(1)
        if once:
            return
        time.sleep(config["every_minutes"] * 60)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped")
