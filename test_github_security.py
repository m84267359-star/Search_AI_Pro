from getpass import getpass
from contextlib import contextmanager
from uuid import uuid4
from unittest.mock import patch

from flask import Flask, session, request, jsonify
from flask_login import LoginManager, UserMixin
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from github_tools import history_routes

password = getpass("Enter test database password: ")

engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username="search_ai_test_user",
        password=password,
        host="localhost",
        port=5432,
        database="search_ai_pro_test"
    ),
    hide_parameters=True
)

app = Flask(__name__)
app.config.update(TESTING=True)
app.secret_key = uuid4().hex

manager = LoginManager(app)

class User(UserMixin):
    def __init__(self, uid):
        self.id = str(uid)

@manager.user_loader
def load_user(uid):
    with engine.connect() as conn:
        found = conn.execute(text(
            "SELECT id FROM users WHERE id=:uid"
        ), {"uid": int(uid)}).scalar()

    return User(found) if found is not None else None

@manager.unauthorized_handler
def unauthorized():
    return jsonify(error="Login required"), 401

from functools import wraps

def csrf_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("csrf") or (
            request.headers.get("X-CSRF-Token")
            != session.get("csrf")
        ):
            return jsonify(error="Invalid CSRF token"), 403

        return fn(*args, **kwargs)
    return wrapped

@contextmanager
def test_database_session(
    read_only=False, write_lock=False, **kwargs
):
    with engine.begin() as conn:
        if read_only:
            conn.execute(text("SET TRANSACTION READ ONLY"))
        if write_lock:
            conn.execute(text(
                "SELECT pg_advisory_xact_lock(240727)"
            ))
        yield conn

history_routes.register_github_history_routes(
    app, csrf_required
)

users = []
headers = {"X-CSRF-Token": "test-token"}
base = "/api/github/history"

def check(condition, label):
    assert condition, label
    print("PASS:", label)

try:
    with engine.begin() as conn:
        target = tuple(conn.execute(text(
            "SELECT current_database(), current_user"
        )).one())

        assert target == (
            "search_ai_pro_test",
            "search_ai_test_user"
        ), "Incorrect database target"

        for _ in range(2):
            uid = conn.execute(text("""
                INSERT INTO users
                    (email, password_hash, created_at, is_admin)
                VALUES (:email, 'test-only', '2026-12-01', 0)
                RETURNING id
            """), {
                "email": uuid4().hex + "@example.invalid"
            }).scalar_one()

            users.append(uid)

    with patch.object(
        history_routes,
        "database_session",
        test_database_session
    ):
        a = app.test_client()
        b = app.test_client()

        for client, uid in zip((a, b), users):
            with client.session_transaction() as s:
                s["_user_id"] = str(uid)
                s["_fresh"] = True
                s["csrf"] = "test-token"

        check(
            a.post(base, json={
                "name": "test-owner/repo-a"
            }, headers=headers).status_code == 200,
            "User A saves repository"
        )

        check(
            b.post(base, json={
                "name": "test-owner/repo-b"
            }, headers=headers).status_code == 200,
            "User B saves repository"
        )

        check(
            [x["name"] for x in a.get(base).json]
            == ["test-owner/repo-a"],
            "User A cannot see User B history"
        )

        check(
            [x["name"] for x in b.get(base).json]
            == ["test-owner/repo-b"],
            "User B cannot see User A history"
        )

        check(
            a.post(base, json={
                "name": "test-owner/repo-a",
                "analyzed": True
            }, headers=headers).status_code == 200,
            "Repeated repository save"
        )

        check(
            len(a.get(base).json) == 1,
            "Duplicate prevention"
        )

        check(
            a.get(base).json[0]["analyzed"] is True,
            "Analysis status updated"
        )

        check(
            a.delete(base + "/item", json={
                "name": "test-owner/repo-b"
            }, headers=headers).status_code == 200,
            "Cross-account delete request handled"
        )

        check(
            len(b.get(base).json) == 1,
            "User B history protected from deletion"
        )

        check(
            a.delete(base).status_code == 403,
            "Missing CSRF token rejected"
        )

        check(
            a.delete(base, headers=headers).status_code == 200,
            "User A clears own history"
        )

        check(
            len(a.get(base).json) == 0,
            "User A history cleared"
        )

        check(
            len(b.get(base).json) == 1,
            "User B history protected from clear operation"
        )

    print("SUCCESS: All GitHub History tests passed.")

finally:
    if users:
        with engine.begin() as conn:
            for uid in users:
                conn.execute(text(
                    "DELETE FROM users WHERE id=:uid"
                ), {"uid": uid})

        print("Temporary test users removed.")

    engine.dispose()

