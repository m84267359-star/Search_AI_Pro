import json
import secrets
import time

from flask import (
    jsonify, request, session, redirect, current_app
)
from flask_login import login_required, current_user
from sqlalchemy import text

from database.postgres_connection import get_postgres_engine

from .gmail_service import (
    create_flow,
    verify_sender,
    encrypt_credentials,
    decrypt_credentials,
    normalize_recipients,
    send_gmail
)


def register_email_routes(app, limiter, csrf_required):

    @app.get("/api/email/status")
    @login_required
    def email_status():

        with get_postgres_engine().connect() as conn:
            row = conn.execute(text("""
                SELECT email
                FROM email_connections
                WHERE user_id = :uid
            """), {
                "uid": int(current_user.id)
            }).mappings().first()

        sender = current_user.email.lower().strip()

        return jsonify(
            connected=bool(row and row["email"] == sender),
            sender=sender
        )


    @app.post("/api/email/connect")
    @login_required
    @csrf_required
    @limiter.limit("10 per hour")
    def email_connect():

        state = secrets.token_urlsafe(32)

        flow = create_flow(state=state)

        url, returned_state = flow.authorization_url(
            access_type="offline",
            prompt="consent",
            login_hint=current_user.email,
            state=state
        )

        session["email_oauth"] = {
            "state": returned_state,
            "verifier": flow.code_verifier,
            "user_id": int(current_user.id),
            "created": time.time()
        }

        return jsonify(url=url)


    # NEXUS_MIXED_LOGIN_V4
    def gmail_connection_error(message, status):
        from flask import render_template, make_response
        response = make_response(render_template('gmail_connection_error.html', message=message), status)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    @app.get("/api/email/oauth/callback")
    @login_required
    def email_oauth_callback():

        saved = session.pop("email_oauth", None)

        if not saved:
            return gmail_connection_error("Authorization session expired.", 400)

        if saved["user_id"] != int(current_user.id):
            return gmail_connection_error("Invalid authorization user.", 403)

        if time.time() - saved["created"] > 600:
            return gmail_connection_error("Authorization expired.", 400)

        received_state = request.args.get("state", "")

        if not secrets.compare_digest(
            saved["state"], received_state
        ):
            return gmail_connection_error("Invalid authorization state.", 403)

        code = request.args.get("code")

        if not code:
            if request.args.get("error") == "access_denied":
                return gmail_connection_error("Google did not grant permission. You can reconnect later. If Google says access is blocked, contact the app administrator.", 403)
            return gmail_connection_error("Google authorization was cancelled. Try Connect Gmail again.", 400)

        try:
            flow = create_flow(
                state=saved["state"],
                code_verifier=saved["verifier"]
            )

            flow.fetch_token(code=code)

            credentials = flow.credentials

            sender = verify_sender(
                credentials,
                current_user.email
            )

            granted = credentials.granted_scopes or []

            if (
                "https://www.googleapis.com/auth/gmail.send"
                not in granted
            ):
                return gmail_connection_error("Gmail sending permission required.", 403)

            if not credentials.refresh_token:
                return gmail_connection_error("Reconnect Gmail to obtain authorization.", 400)

            encrypted = encrypt_credentials(credentials)

            with get_postgres_engine().begin() as conn:

                conn.execute(text("""
                    INSERT INTO email_connections
                    (user_id, email, encrypted_credentials)
                    VALUES (:uid, :email, :credentials)
                    ON CONFLICT (user_id)
                    DO UPDATE SET
                        email = EXCLUDED.email,
                        encrypted_credentials =
                            EXCLUDED.encrypted_credentials,
                        connected_at = NOW()
                """), {
                    "uid": int(current_user.id),
                    "email": sender,
                    "credentials": encrypted
                })

            return redirect("/?email_connected=1")

        except Exception as exc:
            current_app.logger.warning(
                "Gmail authorization failed: %s",
                type(exc).__name__
            )

            return gmail_connection_error("Gmail could not be connected. Select your application email and grant the requested permission. If this continues, contact support.", 400)


    @app.post("/api/email/send")
    @login_required
    @csrf_required
    @limiter.limit("10 per hour")
    # EMAIL_REAL_SSE_V1
    def email_send():

        from services.live_progress import publish_progress

        publish_progress("Validating email request")

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify(error="Invalid request"), 400

        if data.get("confirmed") is not True:
            return jsonify(
                error="Email confirmation required"
            ), 400

        uid = int(current_user.id)
        sender = current_user.email.strip().lower()

        try:
            recipients = normalize_recipients(
                data.get("recipients", [])
            )
            cc = normalize_recipients(
                data.get("cc", [])
            )
            bcc = normalize_recipients(
                data.get("bcc", [])
            )

            subject = data.get("subject")
            body = data.get("body")
            request_id = data.get("request_id")
            delivery_format = data.get("delivery_format", "text")

            # WEBSITE_EMAIL_ATTACHMENT_V1

            website_report = None
            website_report_id = data.get("website_report_id")

            if "website_report_id" in data:

                if delivery_format != "pdf":
                    raise ValueError(
                        "Website report requires PDF delivery."
                    )

                from website_testing.email_delivery import (
                    get_owned_report
                )

                website_report = get_owned_report(
                    uid,
                    website_report_id
                )

            if delivery_format not in ("pdf", "text"):
                raise ValueError("Invalid delivery format")

            if not recipients:
                raise ValueError("Recipient required")

            if not isinstance(subject, str):
                raise ValueError("Subject required")

            if not isinstance(body, str):
                raise ValueError("Email body required")

            if not subject.strip() or not body.strip():
                raise ValueError("Subject and body required")

            if len(subject) > 500 or len(body) > 50000:
                raise ValueError("Email is too long")

            if "\r" in subject or "\n" in subject:
                raise ValueError("Invalid subject")

            import re

            pattern = (
                r"```[\s\S]*?```|`[^`\n]*`|"
                r"\[[^\]\n]+\]\([^)\n]*\)|"
                r"\[([^\[\]\r\n]{1,100})\]"
            )

            field_pattern = (
                r"\b(name|date|year|time|company|manager|recipient|"
                r"sender|reason|designation|department|project|"
                r"address|phone|email|amount|location|duration|"
                r"deadline|number|details|title|position|purpose|subject)\b"
            )

            placeholders = []

            for match in re.finditer(pattern, subject + "\n" + body):

                label = match.group(1)

                if not label:
                    continue

                if (
                    re.match(r"^FIELD\s*:", label, re.I)
                    or re.search(field_pattern, label, re.I)
                ):
                    placeholders.append(match.group(0))

            if placeholders:
                raise ValueError(
                    "Complete missing email details: " +
                    ", ".join(dict.fromkeys(placeholders))
                )

            addresses = recipients + cc + bcc

            if len(addresses) > 50:
                raise ValueError("Maximum 50 recipients")

            if len(set(x.lower() for x in addresses)) != len(addresses):
                raise ValueError("Duplicate recipients")

            if not isinstance(request_id, str):
                raise ValueError("Request ID required")

            if not 16 <= len(request_id) <= 100:
                raise ValueError("Invalid request ID")

        except ValueError as exc:
            return jsonify(error=str(exc)), 400

        engine = get_postgres_engine()

        with engine.begin() as conn:

            account = conn.execute(text("""
                SELECT email, encrypted_credentials
                FROM email_connections
                WHERE user_id = :uid
            """), {
                "uid": uid
            }).mappings().first()

            if not account or account["email"] != sender:
                return jsonify(
                    error="Connect your login Gmail account first"
                ), 403

            record = conn.execute(text("""
                INSERT INTO email_history
                (
                    user_id, sender, recipients,
                    cc, bcc, subject, body,
                    request_id, status, delivery_format
                )
                VALUES (
                    :uid, :sender,
                    CAST(:recipients AS JSONB),
                    CAST(:cc AS JSONB),
                    CAST(:bcc AS JSONB),
                    :subject, :body,
                    :request_id, 'pending', :delivery_format
                )
                ON CONFLICT (user_id, request_id)
                DO NOTHING
                RETURNING id
            """), {
                "uid": uid,
                "sender": sender,
                "recipients": json.dumps(recipients),
                "cc": json.dumps(cc),
                "bcc": json.dumps(bcc),
                "subject": subject,
                "body": body,
                "request_id": request_id,
                "delivery_format": delivery_format
            }).first()

            if not record:
                return jsonify(
                    error="This send request already exists. Check history."
                ), 409

            history_id = record[0]

        try:
            credentials = decrypt_credentials(
                account["encrypted_credentials"]
            )

            publish_progress("Preparing email content")

            attachment = None
            outgoing_body = body

            if delivery_format == "pdf":

                from .delivery_pdf import create_delivery_pdf

                publish_progress("Generating PDF attachment")

                if website_report is not None:

                    from website_testing.email_delivery import (
                        create_website_attachment
                    )

                    attachment = create_website_attachment(
                        website_report
                    )

                else:

                    attachment = create_delivery_pdf(
                        subject,
                        body
                    )

                publish_progress("PDF attachment generated")

                outgoing_body = (
                    "Please find the generated report attached as a PDF."
                )

            publish_progress("Sending email through Gmail")

            result = send_gmail(
                credentials,
                sender,
                recipients,
                subject,
                outgoing_body,
                cc,
                bcc,
                attachment=attachment
            )

            publish_progress("Gmail request returned. Finalizing delivery history")

        except Exception as exc:

            current_app.logger.error(
                "Email sending failed: %s",
                type(exc).__name__
            )

            import traceback

            for frame in traceback.extract_tb(exc.__traceback__):
                current_app.logger.error(
                    "Error location: %s:%s in %s",
                    frame.filename,
                    frame.lineno,
                    frame.name
                )

            if hasattr(exc, "resp"):
                current_app.logger.error(
                    "Gmail HTTP status: %s",
                    getattr(exc.resp, "status", "Unknown")
                )

            if hasattr(exc, "error_details"):
                for detail in exc.error_details or []:
                    if isinstance(detail, dict):
                        current_app.logger.error(
                            "Gmail error reason: %s",
                            detail.get("reason", "Unknown")
                        )

            with engine.begin() as conn:
                conn.execute(text("""
                    UPDATE email_history
                    SET status = 'unconfirmed',
                        error_message = :error
                    WHERE id = :id AND user_id = :uid
                """), {
                    "id": history_id,
                    "uid": uid,
                    "error": type(exc).__name__
                })

            return jsonify(
                error="Email sending could not be confirmed. "
                      "Check Gmail Sent before retrying."
            ), 502

        with engine.begin() as conn:

            conn.execute(text("""
                UPDATE email_history
                SET status = 'sent',
                    sent_at = NOW(),
                    provider_message_id = :message_id
                WHERE id = :id AND user_id = :uid
            """), {
                "id": history_id,
                "uid": uid,
                "message_id": result["id"]
            })

            for address in addresses:

                conn.execute(text("""
                    INSERT INTO email_contacts
                    (user_id, email)
                    VALUES (:uid, :email)
                    ON CONFLICT (user_id, email)
                    DO UPDATE SET
                        use_count = email_contacts.use_count + 1,
                        last_used = NOW()
                """), {
                    "uid": uid,
                    "email": address
                })

        return jsonify(
            success=True,
            sender=sender,
            recipients=recipients,
            message_id=result["id"],
            history_id=history_id
        )


    @app.get("/api/email/contacts")
    @login_required
    def email_contacts():

        query = request.args.get("q", "").strip()[:254]

        with get_postgres_engine().connect() as conn:

            rows = conn.execute(text("""
                SELECT email, name, use_count
                FROM email_contacts
                WHERE user_id = :uid
                AND (
                    email ILIKE :query
                    OR name ILIKE :query
                )
                ORDER BY last_used DESC
                LIMIT 15
            """), {
                "uid": int(current_user.id),
                "query": "%" + query + "%"
            }).mappings().all()

        return jsonify(
            contacts=[dict(row) for row in rows]
        )


    @app.get("/api/email/history")
    @login_required
    def email_history():

        query = request.args.get("q", "").strip()[:254]

        with get_postgres_engine().connect() as conn:
            rows = conn.execute(text("""
                SELECT id, sender, recipients,
                       cc, bcc, subject, body,
                       status, created_at, sent_at, delivery_format
                FROM email_history
                WHERE user_id = :uid
                AND (
                    subject ILIKE :query
                    OR body ILIKE :query
                    OR CAST(recipients AS TEXT) ILIKE :query
                )
                ORDER BY created_at DESC
                LIMIT 100
            """), {
                "uid": int(current_user.id),
                "query": "%" + query + "%"
            }).mappings().all()

        return jsonify(
            history=[dict(row) for row in rows]
        )
