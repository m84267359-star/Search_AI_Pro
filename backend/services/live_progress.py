import json
import re
import time
from threading import Condition

from flask import Response, request, jsonify
from flask_login import login_required, current_user

_events = {}
_changed = Condition()
TTL = 900
MAX_REQUESTS = 500
MAX_EVENTS = 256
HEARTBEAT = 15


def valid_id(value):
    return bool(re.fullmatch(r"[a-fA-F0-9-]{36}", value or ""))


def publish_progress(message):
    progress_id = request.headers.get("X-Progress-ID", "")
    if not valid_id(progress_id) or not current_user.is_authenticated:
        return
    key = (int(current_user.id), progress_id)
    with _changed:
        now = time.monotonic()
        for old_key in list(_events):
            if now - _events[old_key]["updated"] > TTL:
                del _events[old_key]
        entry = _events.get(key)
        if entry is None:
            if len(_events) >= MAX_REQUESTS:
                return
            entry = _events[key] = {"messages": [], "updated": now, "next_id": 1}
        event_id = entry["next_id"]
        entry["next_id"] += 1
        entry["messages"].append((event_id, {"message": str(message)}))
        del entry["messages"][:-MAX_EVENTS]
        entry["updated"] = now
        _changed.notify_all()


def register_progress_routes(app):
    @app.get("/api/progress/<progress_id>")
    @login_required
    def progress_stream(progress_id):
        if not valid_id(progress_id):
            return jsonify(error="Invalid progress ID"), 400
        key = (int(current_user.id), progress_id)
        last = request.headers.get("Last-Event-ID", "0")
        position = int(last) if re.fullmatch(r"[0-9]{1,18}", last) else 0

        def generate():
            nonlocal position
            deadline = time.monotonic() + TTL
            yield ": connected\nretry: 1000\n\n"
            while time.monotonic() < deadline:
                with _changed:
                    def pending():
                        entry = _events.get(key, {})
                        return [(i, data) for i, data in entry.get("messages", []) if i > position]
                    _changed.wait_for(lambda: bool(pending()), timeout=min(HEARTBEAT, max(0, deadline-time.monotonic())))
                    messages = pending()
                if not messages:
                    yield ": heartbeat\n\n"
                    continue
                for event_id, item in messages:
                    position = event_id
                    yield f"id: {event_id}\nevent: progress\ndata: {json.dumps(item)}\n\n"

        return Response(generate(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        })
