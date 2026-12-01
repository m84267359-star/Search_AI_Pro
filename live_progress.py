import json
import time
import re
from threading import Lock

from flask import Response, request, jsonify
from flask_login import login_required, current_user


_events = {}
_lock = Lock()

TTL = 900
MAX_REQUESTS = 500


def valid_id(value):
    return bool(re.fullmatch(
        r"[a-fA-F0-9-]{36}", value or ""
    ))


def publish_progress(message):

    progress_id = request.headers.get("X-Progress-ID", "")

    if not valid_id(progress_id):
        return

    if not current_user.is_authenticated:
        return

    key = (int(current_user.id), progress_id)

    with _lock:

        now = time.monotonic()

        for old_key in list(_events):
            if now - _events[old_key]["updated"] > TTL:
                del _events[old_key]

        if key not in _events:

            if len(_events) >= MAX_REQUESTS:
                return

            _events[key] = {
                "messages": [],
                "updated": now
            }

        entry = _events[key]

        entry["messages"].append({
            "message": str(message)
        })

        entry["updated"] = now


def register_progress_routes(app):

    @app.get("/api/progress/<progress_id>")
    @login_required
    def progress_stream(progress_id):

        if not valid_id(progress_id):
            return jsonify(error="Invalid progress ID"), 400

        key = (int(current_user.id), progress_id)

        def generate():

            position = 0
            started = time.monotonic()

            yield ": connected\n\n"

            while time.monotonic() - started < TTL:

                with _lock:

                    entry = _events.get(key, {})
                    messages = list(
                        entry.get("messages", [])
                    )

                for item in messages[position:]:

                    yield (
                        "event: progress\n"
                        + "data: "
                        + json.dumps(item)
                        + "\n\n"
                    )

                position = len(messages)

                yield ": heartbeat\n\n"

                time.sleep(0.5)

        return Response(
            generate(),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no"
            }
        )

