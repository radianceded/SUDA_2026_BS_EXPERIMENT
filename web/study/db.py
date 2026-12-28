import sqlite3
from pathlib import Path

import click
from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db():
    """Create missing tables without deleting existing data."""

    Path(current_app.instance_path).mkdir(parents=True, exist_ok=True)
    db = get_db()
    # 按 users -> tasks -> focus 顺序执行；tasks.sql 由 B 合入后可自动生效
    for name in ("users.sql", "tasks.sql", "focus.sql"):
        path = Path(__file__).with_name(name)
        if path.exists():
            db.executescript(path.read_text(encoding="utf-8"))
    click.echo("Database initialized.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.command("init-db")(init_db)
