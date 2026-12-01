import os
import json
import base64

from email.message import EmailMessage
from cryptography.fernet import Fernet
from google.oauth2.credentials import Credentials
from google.oauth2 import id_token
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from email_validator import validate_email


SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.send"
]


def get_cipher():
    return Fernet(
        os.environ["EMAIL_TOKEN_ENCRYPTION_KEY"].encode()
    )


def encrypt_credentials(credentials):
    return get_cipher().encrypt(
        credentials.to_json().encode()
    ).decode()


def decrypt_credentials(value):
    data = json.loads(
        get_cipher().decrypt(value.encode()).decode()
    )
    return Credentials.from_authorized_user_info(data)


def create_flow(state=None, code_verifier=None):
    config = {
        "web": {
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [
                os.environ["GOOGLE_REDIRECT_URI"]
            ]
        }
    }

    flow = Flow.from_client_config(
        config,
        scopes=SCOPES,
        state=state,
        code_verifier=code_verifier,
        autogenerate_code_verifier=code_verifier is None
    )

    flow.redirect_uri = os.environ["GOOGLE_REDIRECT_URI"]

    return flow


def verify_sender(credentials, login_email):
    identity = id_token.verify_oauth2_token(
        credentials.id_token,
        Request(),
        os.environ["GOOGLE_CLIENT_ID"]
    )

    email = identity.get("email", "").strip().lower()

    if not identity.get("email_verified"):
        raise ValueError("Google email is not verified")

    if email != login_email.strip().lower():
        raise ValueError(
            "Google account must match your login email"
        )

    if not email.endswith("@gmail.com") and not identity.get("hd"):
        raise ValueError("Use a Gmail or Google Workspace account")

    return email


def normalize_recipients(values):
    if not isinstance(values, list):
        raise ValueError("Recipients must be a list")

    if len(values) > 50:
        raise ValueError("Maximum 50 recipients allowed")

    result = []
    seen = set()

    for value in values:
        if not isinstance(value, str):
            raise ValueError("Invalid email address")

        address = validate_email(
            value.strip(),
            check_deliverability=False,
            allow_smtputf8=False
        ).normalized

        if address.lower() not in seen:
            seen.add(address.lower())
            result.append(address)

    return result


def send_gmail(credentials, sender, recipients,
               subject, body, cc=None, bcc=None,
               attachment=None):

    recipients = normalize_recipients(recipients)
    cc = normalize_recipients(cc or [])
    bcc = normalize_recipients(bcc or [])

    if not recipients:
        raise ValueError("At least one recipient is required")

    all_addresses = recipients + cc + bcc

    if len(all_addresses) > 50:
        raise ValueError("Maximum 50 total recipients allowed")

    if len({x.lower() for x in all_addresses}) != len(all_addresses):
        raise ValueError("Duplicate recipients across To, CC or BCC")

    if not subject.strip() or not body.strip():
        raise ValueError("Subject and email body are required")

    if len(subject) > 500 or len(body) > 50000:
        raise ValueError("Email content is too long")

    if "\r" in subject or "\n" in subject:
        raise ValueError("Invalid email subject")

    if not credentials.valid and credentials.refresh_token:
        credentials.refresh(Request())

    if not credentials.valid:
        raise ValueError("Reconnect your Gmail account")

    message = EmailMessage()

    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject

    if cc:
        message["Cc"] = ", ".join(cc)

    if bcc:
        message["Bcc"] = ", ".join(bcc)

    message.set_content(body)

    if attachment is not None:

        filename, pdf_data = attachment

        message.add_attachment(
            pdf_data,
            maintype="application",
            subtype="pdf",
            filename=filename
        )

    raw = base64.urlsafe_b64encode(
        message.as_bytes()
    ).decode()

    service = build(
        "gmail",
        "v1",
        credentials=credentials,
        cache_discovery=False
    )

    try:
        return service.users().messages().send(
            userId="me",
            body={"raw": raw}
        ).execute(num_retries=0)
    finally:
        service.close()
