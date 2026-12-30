"""Keep the assistant in step with a company database (products, branches, policies...).
Runs on the COMPANY's server, on a schedule. Only what the query selects is ever sent.

    pip install httpx sqlalchemy            + the driver, e.g. pymysql or psycopg2-binary
    CHATBOT_URL=https://chat.example.com
    CHATBOT_KEY=sk_live_...                 a key with the "documents:write" scope
    SOURCE_DB=mysql+pymysql://readonly:...@localhost/shop      use a READ-ONLY account
    python sync_database.py

Unchanged rows cost nothing: the server recognises them and does not index them again."""
import json
import os
import time
from pathlib import Path

import httpx
from sqlalchemy import create_engine, text

# ---- edit these for your schema -------------------------------------------------------
PREFIX = "product"
QUERY = "SELECT id, name, price, stock, description FROM products WHERE active = 1"


def describe(row) -> tuple[str, str]:
    """(title, text). Write it the way a person would explain it: questions match better."""
    stock = "متوفر" if row["stock"] > 0 else "غير متوفر حالياً"
    return row["name"], (
        f"المنتج: {row['name']}\nالسعر: {row['price']} جنيه\nالحالة: {stock}\n{row['description']}"
    )
# ---------------------------------------------------------------------------------------


STATE = Path(__file__).with_name("sync_state.json")


def call(client, method, path, **kwargs):
    for _ in range(10):
        response = client.request(method, path, **kwargs)
        if response.status_code != 429:
            return response
        time.sleep(int(response.headers.get("Retry-After", 30)))
    return response


def main():
    client = httpx.Client(
        base_url=os.environ["CHATBOT_URL"].rstrip("/") + "/api/v1/integration",
        headers={"X-API-Key": os.environ["CHATBOT_KEY"]},
        timeout=60,
    )
    before = set(json.loads(STATE.read_text())) if STATE.exists() else set()
    now, changed = set(), 0
    with create_engine(os.environ["SOURCE_DB"]).connect() as db:
        for row in db.execute(text(QUERY)).mappings():
            external_id = f"{PREFIX}-{row['id']}"
            title, body = describe(row)
            response = call(client, "PUT", "/documents/text",
                            json={"external_id": external_id, "title": title, "text": body})
            response.raise_for_status()
            now.add(external_id)
            changed += response.status_code == 202
    for external_id in before - now:  # rows that disappeared from the source
        response = call(client, "DELETE", "/documents", params={"external_id": external_id})
        if response.status_code != 404:
            response.raise_for_status()
    STATE.write_text(json.dumps(sorted(now)))
    print(f"{len(now)} rows, {changed} changed, {len(before - now)} removed")


if __name__ == "__main__":
    main()
