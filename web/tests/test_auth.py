import re

import pytest
from werkzeug.security import check_password_hash

from study.db import get_db


def submit(client, path, username="同学一", password="sample-pass"):
    page = client.get("/" if path == "/logout" else path)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]
    return client.post(path, data={
        "csrf_token": token, "username": username, "password": password,
    })


def test_account_lifecycle(client, app):
    assert client.get("/").location == "/login"
    assert submit(client, "/register").location == "/"
    assert "同学一" in client.get("/").text
    assert client.get("/logout").status_code == 405
    assert submit(client, "/logout").location == "/login"
    assert client.get("/").location == "/login"
    assert app.test_cli_runner().invoke(args=["init-db"]).exit_code == 0
    with app.app_context():
        row = get_db().execute("SELECT * FROM users").fetchone()
        assert check_password_hash(row["password_hash"], "sample-pass")
    assert submit(client, "/login", password="wrong-pass").status_code == 400
    assert client.get("/").location == "/login"
    assert submit(client, "/login").location == "/"


def test_duplicate_and_separate_sessions(app, client):
    submit(client, "/register")
    other = app.test_client()
    assert "已被使用" in submit(other, "/register", " 同学一 ").text
    assert other.get("/").location == "/login"
    submit(other, "/register", "同学二")
    assert "同学二" in other.get("/").text
    assert "同学二" not in client.get("/").text


@pytest.mark.parametrize("username,password", [
    (" ", "password"), ("a" * 33, "password"), ("test", "short"), ("test", "a" * 129),
])
def test_invalid_registration(client, username, password):
    assert submit(client, "/register", username, password).status_code == 400
    assert client.get("/").location == "/login"


@pytest.mark.parametrize("path", ["/register", "/login", "/logout"])
def test_missing_csrf(client, path):
    assert client.post(path).status_code == 400


def test_deleted_account(client, app):
    submit(client, "/register")
    with app.app_context(), get_db() as db:
        db.execute("DELETE FROM users")
    assert client.get("/").location == "/login"
