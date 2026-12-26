from pathlib import Path
import sqlite3
from functools import wraps

from flask import Blueprint, g, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db

bp = Blueprint("auth", __name__)


@bp.before_app_request
def load_user():
    g.user = None
    if "user_id" in session:
        g.user = get_db().execute(
            "SELECT id, username FROM users WHERE id = ?", (session["user_id"],)
        ).fetchone()
        if g.user is None:
            session.clear()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


@bp.route("/register", endpoint="register", methods=["GET", "POST"])
@bp.route("/login", endpoint="login", methods=["GET", "POST"])
def credentials():
    registering = request.endpoint == "auth.register"
    username = request.form.get("username", "").strip()
    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        if not 1 <= len(username) <= 32 or not 8 <= len(password) <= 128:
            error = "用户名需为 1–32 个字符，密码需为 8–128 个字符。"
        elif registering:
            db = get_db()
            try:
                with db:
                    cursor = db.execute(
                        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                        (username, generate_password_hash(password)),
                    )
                return sign_in(cursor.lastrowid)
            except sqlite3.IntegrityError:
                error = "这个用户名已被使用。"
        else:
            user = get_db().execute(
                "SELECT id, password_hash FROM users WHERE username = ?", (username,)
            ).fetchone()
            if user and check_password_hash(user["password_hash"], password):
                return sign_in(user["id"])
            error = "用户名或密码错误。"

    return render_template(
        "credentials.html", registering=registering, username=username, error=error
    ), 400 if error else 200


def sign_in(user_id):
    session.clear()
    session["user_id"] = user_id
    return redirect("/")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@bp.get("/")
@login_required
def index():
    return render_template("index.html")


@bp.get("/frog.png")
def frog():
    return send_file(Path(bp.root_path).parents[1] / "Assets" / "idle-00.png")
