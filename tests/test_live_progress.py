import threading
import time
from uuid import uuid4

from flask import Flask
from flask_login import LoginManager, UserMixin, login_user
from services import live_progress as progress


class User(UserMixin):
    def __init__(self, user_id):
        self.id = str(user_id)


def make_app():
    app = Flask(__name__)
    app.config.update(TESTING=True, SECRET_KEY="test-only")
    manager = LoginManager(app)
    manager.user_loader(User)
    progress.register_progress_routes(app)
    return app


def client_for(app, user_id):
    client = app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True
    return client


def publish(app, user, pid, message):
    with app.test_request_context(headers={"X-Progress-ID": pid}):
        login_user(User(user))
        progress.publish_progress(message)


def test_reconnect_and_isolation():
    app = make_app()
    pid = str(uuid4())
    publish(app, 1, pid, "first")
    publish(app, 1, pid, "second")
    publish(app, 2, pid, "private")
    with client_for(app, 1).get(f"/api/progress/{pid}", headers={"Last-Event-ID": "1"}, buffered=False) as response:
        it = iter(response.response)
        assert b"connected" in next(it)
        event = next(it)
        assert b"id: 2" in event and b"second" in event and b"private" not in event
    with client_for(app, 2).get(f"/api/progress/{pid}", buffered=False) as response:
        it = iter(response.response)
        next(it)
        assert b"private" in next(it)
    assert app.test_client().get(f"/api/progress/{pid}").status_code == 401


def test_event_wakes_waiting_stream(monkeypatch):
    app = make_app()
    pid = str(uuid4())
    monkeypatch.setattr(progress, "HEARTBEAT", 2)
    with client_for(app, 1).get(f"/api/progress/{pid}", buffered=False) as response:
        it = iter(response.response)
        next(it)
        timer = threading.Timer(0.05, publish, args=(app, 1, pid, "ready"))
        timer.start()
        try:
            start = time.monotonic()
            event = next(it)
            assert b"ready" in event
            assert time.monotonic() - start < 1.5
        finally:
            timer.join()
