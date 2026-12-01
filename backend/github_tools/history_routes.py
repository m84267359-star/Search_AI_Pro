import re

from flask import request, jsonify
from flask_login import login_required, current_user

from database.database_backend import (
    database_session,
    execute,
    fetch_all
)


def register_github_history_routes(app, csrf_required):

    def user_id():
        return int(current_user.id)

    def valid_name(name):
        return (
            isinstance(name, str)
            and len(name) <= 200
            and re.fullmatch(
                r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+",
                name
            ) is not None
        )

    # View repository history

    @app.get("/api/github/history")
    @login_required
    def github_history_list():

        with database_session(read_only=True) as conn:

            rows = fetch_all(conn, """
                SELECT repository_name AS name,
                       repository_url AS url,
                       analyzed,
                       updated_at AS date
                FROM public.github_repository_history
                WHERE user_id = :uid
                ORDER BY updated_at DESC, id DESC
                LIMIT 50
            """, {"uid": user_id()})

        for row in rows:
            row["date"] = row["date"].isoformat()

        return jsonify(rows)

    # Save repository history

    @app.post("/api/github/history")
    @login_required
    @csrf_required
    def github_history_save():

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify(error="Invalid request"), 400

        name = data.get("name")
        analyzed = data.get("analyzed", False)

        if not valid_name(name):
            return jsonify(error="Invalid repository name"), 400

        if not isinstance(analyzed, bool):
            return jsonify(error="Invalid analysis status"), 400

        uid = user_id()

        params = {
            "uid": uid,
            "key": name.lower(),
            "name": name,
            "url": "https://github.com/" + name,
            "analyzed": analyzed
        }

        with database_session(write_lock=True) as conn:

            execute(conn, """
                INSERT INTO public.github_repository_history AS h
                    (user_id, repository_key, repository_name,
                     repository_url, analyzed)

                VALUES
                    (:uid, :key, :name, :url, :analyzed)

                ON CONFLICT (user_id, repository_key)

                DO UPDATE SET
                    repository_name = EXCLUDED.repository_name,
                    repository_url = EXCLUDED.repository_url,
                    analyzed = h.analyzed OR EXCLUDED.analyzed,
                    updated_at = CURRENT_TIMESTAMP

            """, params)

            # Keep the latest 50 repositories

            execute(conn, """
                DELETE FROM public.github_repository_history
                WHERE user_id = :uid
                AND id IN (
                    SELECT id
                    FROM public.github_repository_history
                    WHERE user_id = :uid
                    ORDER BY updated_at DESC, id DESC
                    OFFSET 50
                )
            """, {"uid": uid})

        return jsonify(ok=True)

    # Delete one repository

    @app.delete("/api/github/history/item")
    @login_required
    @csrf_required
    def github_history_delete():

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify(error="Invalid request"), 400

        name = data.get("name")

        if not valid_name(name):
            return jsonify(error="Invalid repository name"), 400

        with database_session(write_lock=True) as conn:

            execute(conn, """
                DELETE FROM public.github_repository_history
                WHERE user_id = :uid
                AND repository_key = :key
            """, {
                "uid": user_id(),
                "key": name.lower()
            })

        return jsonify(ok=True)

    # Clear all repository history

    @app.delete("/api/github/history")
    @login_required
    @csrf_required
    def github_history_clear():

        with database_session(write_lock=True) as conn:

            execute(conn, """
                DELETE FROM public.github_repository_history
                WHERE user_id = :uid
            """, {"uid": user_id()})

        return jsonify(ok=True)


    # Import existing browser history

    @app.post("/api/github/history/import")
    @login_required
    @csrf_required
    def github_history_import():

        from datetime import datetime, timezone

        data = request.get_json(silent=True)

        if not isinstance(data, list) or len(data) > 50:
            return jsonify(error="Invalid history data"), 400

        uid = user_id()
        records = []

        for item in data:

            if not isinstance(item, dict):
                return jsonify(error="Invalid history item"), 400

            name = item.get("name")
            analyzed = item.get("analyzed", False)

            if not valid_name(name):
                return jsonify(error="Invalid repository name"), 400

            if not isinstance(analyzed, bool):
                return jsonify(error="Invalid analysis status"), 400

            try:
                date = datetime.fromisoformat(
                    item["date"].replace("Z", "+00:00")
                )

                if date.tzinfo is None:
                    raise ValueError("Timezone required")

                date = min(date, datetime.now(timezone.utc))

            except (KeyError, TypeError, ValueError, AttributeError):
                return jsonify(error="Invalid history date"), 400

            records.append({
                "uid": uid,
                "key": name.lower(),
                "name": name,
                "url": "https://github.com/" + name,
                "analyzed": analyzed,
                "date": date
            })

        with database_session(write_lock=True) as conn:

            for params in records:

                execute(conn, """
                    INSERT INTO public.github_repository_history AS h
                        (user_id, repository_key, repository_name,
                         repository_url, analyzed,
                         created_at, updated_at)

                    VALUES
                        (:uid, :key, :name, :url, :analyzed,
                         :date, :date)

                    ON CONFLICT (user_id, repository_key)

                    DO UPDATE SET
                        analyzed = h.analyzed OR EXCLUDED.analyzed,
                        updated_at = GREATEST(
                            h.updated_at,
                            EXCLUDED.updated_at
                        )
                """, params)

            execute(conn, """
                DELETE FROM public.github_repository_history
                WHERE user_id = :uid
                AND id IN (
                    SELECT id
                    FROM public.github_repository_history
                    WHERE user_id = :uid
                    ORDER BY updated_at DESC, id DESC
                    OFFSET 50
                )
            """, {"uid": uid})

        return jsonify(ok=True, processed=len(records))

