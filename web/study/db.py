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
    """Create missing tables in users -> tasks -> focus order without deleting data."""

    Path(current_app.instance_path).mkdir(parents=True, exist_ok=True)
    for name in ("users.sql", "tasks.sql", "focus.sql"):
        try:
            with current_app.open_resource(name, mode="r", encoding="utf-8") as schema:
                get_db().executescript(schema.read())
        except FileNotFoundError:
            continue
    click.echo("Database initialized.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.command("init-db")(init_db)
