"""Small helper functions shared by the database scripts."""

import re

import psycopg2
from psycopg2 import sql

import config


def connect(dbname=None):
    """Open a connection using the settings in config.PG_CONFIG (.env / environment)."""
    settings = dict(config.PG_CONFIG)
    if dbname:
        settings["dbname"] = dbname
    return psycopg2.connect(**settings)


def create_database_if_missing():
    """Create the project database (default name: nyc311) if it does not exist yet."""
    target = config.PG_CONFIG["dbname"]
    conn = connect(dbname="postgres")
    conn.autocommit = True  # CREATE DATABASE cannot run inside a transaction
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target,))
        if cur.fetchone() is None:
            cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
            print(f"Created database '{target}'")
        else:
            print(f"Database '{target}' already exists")
    conn.close()


def read_named_queries(path):
    """Split a .sql file into blocks that start with a '-- name: xxx' line.

    Returns a list of (name, sql_text) pairs in file order.
    """
    text = path.read_text()
    parts = re.split(r"^--\s*name:\s*(\S+)\s*$", text, flags=re.MULTILINE)
    # parts = [header, name1, body1, name2, body2, ...]
    return [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def strip_comments(query):
    """Remove full-line SQL comments so we can inspect the first keyword."""
    lines = [line for line in query.splitlines() if not line.strip().startswith("--")]
    return "\n".join(lines).strip()
