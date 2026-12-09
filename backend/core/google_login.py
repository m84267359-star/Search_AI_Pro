"""Google OIDC authentication. Independent of Gmail sending authorization."""
import base64
import hashlib
import os
import re
import secrets
import time
from urllib.parse import urlencode, urlsplit

import requests
import click
from flask import (current_app, redirect, render_template, request,
                   session)
from flask_login import current_user, login_user
from werkzeug.security import check_password_hash, generate_password_hash
from google.oauth2 import id_token
from google.auth.transport.requests import Request


SCHEMA = '''CREATE TABLE IF NOT EXISTS google_login_identities (
    google_sub TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE
)'''
# NEXUS_DIRECT_GOOGLE_LOGIN_V2
APPROVAL_SCHEMA = """CREATE TABLE IF NOT EXISTS google_login_approvals (
    user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    approved_at TEXT NOT NULL
)"""
FLOW_TTL = 600


def config():
    client_id = os.environ.get('GOOGLE_LOGIN_CLIENT_ID', '').strip()
    secret = os.environ.get('GOOGLE_LOGIN_CLIENT_SECRET', '').strip()
    uri = os.environ.get('GOOGLE_LOGIN_REDIRECT_URI', '').strip()
    try:
        p = urlsplit(uri)
        allowed = (p.scheme == 'https' or
                   (p.scheme == 'http' and p.hostname in ('localhost', '127.0.0.1')))
        valid = (allowed and p.hostname and not p.username and not p.password
                 and not p.query and not p.fragment and p.path == '/auth/google/callback')
    except ValueError:
        return None
    return (client_id, secret, uri) if client_id and secret and valid else None


def exchange(code, flow, cfg):
    client_id, secret, uri = cfg
    response = requests.post('https://oauth2.googleapis.com/token', data={
        'code': code, 'client_id': client_id, 'client_secret': secret,
        'redirect_uri': uri, 'grant_type': 'authorization_code',
        'code_verifier': flow['verifier'],
    }, timeout=(5, 15), allow_redirects=False)
    response.raise_for_status()
    raw = response.json()['id_token']
    transport = Request()
    def bounded_request(*args, **kwargs):
        kwargs['timeout'] = 10
        return transport(*args, **kwargs)
    claims = id_token.verify_oauth2_token(raw, bounded_request, audience=client_id)
    if (claims.get('iss') not in ('accounts.google.com', 'https://accounts.google.com')
            or claims.get('nonce') != flow['nonce'] or claims.get('email_verified') is not True):
        raise ValueError('Invalid Google identity')
    if claims.get('azp', client_id) != client_id:
        raise ValueError('Invalid authorized party')
    sub = claims.get('sub')
    email = claims.get('email')
    if not isinstance(sub, str) or not 1 <= len(sub) <= 255 or not isinstance(email, str):
        raise ValueError('Invalid Google identity')
    email = email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise ValueError('Invalid Google email')
    # Google is authoritative for Gmail and verified Workspace addresses.
    if not (email.endswith('@gmail.com') or claims.get('hd')):
        raise ValueError('Use a Gmail or Google Workspace account')
    return sub, email


def register_google_login(app, db, User, stamp, default_model, limiter):
    app.jinja_env.globals['google_login_enabled'] = lambda: config() is not None
    # NEXUS_GOOGLE_LOGIN_UI_V3
    app.jinja_env.globals['google_only_mode'] = lambda: os.getenv('NEXUS_GOOGLE_ONLY', '0').strip() == '1'

    @app.cli.command('init-google-login')
    def init_google_login():
        connection = db()
        connection.execute(SCHEMA)
        connection.execute(APPROVAL_SCHEMA)
        connection.commit()
        print('SUCCESS: Google login identity table ready')

    @app.cli.command('approve-google-login')
    @click.option('--email', required=True, help='Existing account email')
    @click.option('--confirm-owner', is_flag=True, help='Confirm the administrator verified ownership of the existing account')
    def approve_google_login(email, confirm_owner):
        email = email.strip().lower()
        if not confirm_owner:
            raise click.ClickException('Verify ownership of the existing account, then supply --confirm-owner.')
        if not email.endswith('@gmail.com'):
            raise click.ClickException('This legacy migration is limited to Gmail accounts.')
        row = lookup_email(email)
        if not row:
            raise click.ClickException('Existing account not found.')
        uid = int(row['id'])
        if db().execute('SELECT google_sub FROM google_login_identities WHERE user_id=:p0', {'p0': uid}).fetchone():
            click.echo('ALREADY LINKED: Google sign-in is available.')
            return
        db().execute('INSERT INTO google_login_approvals(user_id,email,approved_at) VALUES (:p0,:p1,:p2) ON CONFLICT(user_id) DO UPDATE SET email=excluded.email, approved_at=excluded.approved_at', {'p0': uid, 'p1': email, 'p2': stamp()})
        db().commit()
        click.echo('SUCCESS: Existing account approved for one-time Google linking.')

    def error(message, status=400):
        return render_template('google_login_error.html', message=message), status

    def lookup_email(email):
        return db().execute('SELECT * FROM users WHERE email=:p0', {'p0': email}).fetchone()

    def lookup_sub(sub):
        return db().execute('SELECT users.* FROM users JOIN google_login_identities AS g ON g.user_id=users.id WHERE g.google_sub=:p0', {'p0': sub}).fetchone()

    def bind_identity(sub, uid):
        db().execute('INSERT INTO google_login_identities(google_sub,user_id) VALUES (:p0,:p1)', {'p0': sub, 'p1': int(uid)})

    def sign_in(row):
        user = User(row)
        session.clear()
        session['csrf'] = secrets.token_urlsafe(32)
        if not login_user(user, remember=False):
            return error('Account is unavailable.', 403)
        return redirect('/')

    @app.after_request
    def protect_google_response(response):
        if request.path.startswith('/auth/google/'):
            response.headers['Cache-Control'] = 'no-store'
            response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    # NEXUS_SEPARATE_REGISTRATION_V1
    @app.get('/auth/google/register')
    def nexus_google_register():
        if current_user.is_authenticated:
            return redirect('/')
        if config() is None:
            return error('Google registration is unavailable.', 503)
        return render_template('google_register.html')

    @app.get('/auth/google/start')
    @limiter.limit('12 per hour')
    def nexus_google_start():
        if current_user.is_authenticated:
            return redirect('/')
        cfg = config()
        if cfg is None:
            return error('Google login is not configured.', 503)
        client_id, _, uri = cfg
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).decode('ascii').rstrip('=')
        flow = {'state': secrets.token_urlsafe(32), 'nonce': secrets.token_urlsafe(32),
                'verifier': verifier, 'created': time.time()}
        session.pop('nexus_google_link', None)
        flow['register'] = request.args.get('mode') == 'register'
        session['nexus_google_flow'] = flow
        params = {'client_id': client_id, 'redirect_uri': uri, 'response_type': 'code',
                  'scope': 'openid email', 'state': flow['state'], 'nonce': flow['nonce'],
                  'code_challenge': challenge, 'code_challenge_method': 'S256',
                  'prompt': 'select_account'}
        return redirect('https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(params))

    @app.get('/auth/google/callback')
    @limiter.limit('12 per hour')
    def nexus_google_callback():
        flow = session.pop('nexus_google_flow', None)
        supplied_state = request.args.get('state', '')
        if current_user.is_authenticated or not isinstance(flow, dict):
            return error('Google login session expired. Start again.', 403)
        if not secrets.compare_digest(flow['state'].encode('utf-8'), supplied_state.encode('utf-8')) or not 0 <= time.time()-flow['created'] <= FLOW_TTL:
            return error('Invalid or expired Google login session.', 403)
        cfg = config()
        if cfg is None or request.args.get('error') or not request.args.get('code'):
            return error('Google sign-in was not completed.')
        try:
            sub, email = exchange(request.args['code'], flow, cfg)
            row = lookup_sub(sub)
            if row:
                # Avoid silently changing a local email or merging accounts.
                if row['email'].lower() != email:
                    return error('Google email changed. Contact your administrator.', 409)
                return sign_in(row)
            row = lookup_email(email)
            if row:
                # The verified Google identity is authoritative for Gmail, but
                # old local registrations did not verify account ownership.
                # Require an operator-reviewed, one-time migration approval.
                uid = int(row['id'])
                approved = db().execute(
                    'SELECT email FROM google_login_approvals WHERE user_id=:p0',
                    {'p0': uid}).fetchone()
                if not email.endswith('@gmail.com') or not approved or approved['email'] != email:
                    return error('This existing account needs administrator approval for Google sign-in. Contact your administrator.', 409)
                # The unique user_id and google_sub constraints prevent re-binding.
                bind_identity(sub, uid)
                db().execute('DELETE FROM google_login_approvals WHERE user_id=:p0', {'p0': uid})
                db().commit()
                return sign_in(lookup_sub(sub))
            if not flow.get('register'):
                return error('No Agentic Nexus account found. Return to sign in and choose Create an account.', 403)
            # Never create admin access based on an email string alone.
            if email == os.environ.get('ADMIN_EMAIL', '').strip().lower():
                return error('Reserved account. Contact your administrator.', 403)
            cursor = db().execute('INSERT INTO users(email,password_hash,created_at,is_admin) VALUES (:p0,:p1,:p2,:p3) RETURNING id',
                                  {'p0': email, 'p1': generate_password_hash(secrets.token_urlsafe(48)), 'p2': stamp(), 'p3': 0})
            uid = cursor.lastrowid
            if uid is None:
                returned = cursor.fetchone()
                uid = returned[0] if returned else None
            if uid is None:
                raise ValueError('User creation failed')
            db().execute('INSERT INTO settings(user_id,model) VALUES (:p0,:p1)', {'p0': uid, 'p1': default_model})
            bind_identity(sub, uid)
            db().commit()
            result = sign_in(lookup_sub(sub))
            if flow.get('register') and getattr(result, 'status_code', None) == 302:
                session['nexus_new_password'] = {'uid': int(uid), 'created': time.time(), 'csrf': secrets.token_urlsafe(32)}
                return redirect('/auth/google/new-password')
            return result
        except Exception as exc:
            try: db().rollback()
            except Exception: pass
            current_app.logger.warning('Google login failed: %s', type(exc).__name__)
            return error('Google sign-in failed. Start again or contact your administrator.', 400)

    # NEXUS_MIXED_LOGIN_V4
    @app.route('/auth/google/new-password', methods=['GET','POST'])
    @limiter.limit('12 per hour')
    def nexus_new_password():
        ticket = session.get('nexus_new_password')
        if (not current_user.is_authenticated or not isinstance(ticket, dict)
                or ticket.get('uid') != int(current_user.id)
                or not 0 <= time.time() - ticket['created'] <= FLOW_TTL):
            session.pop('nexus_new_password', None)
            return redirect('/')
        if request.method == 'GET':
            return render_template('google_new_password.html', csrf=ticket['csrf'], message='')
        if not secrets.compare_digest(ticket['csrf'], request.form.get('csrf', '')):
            return error('Invalid password setup request.', 403)
        if request.form.get('skip') == '1':
            session.pop('nexus_new_password', None)
            return redirect('/')
        password = request.form.get('password','')
        if not 12 <= len(password) <= 128 or password != request.form.get('confirm',''):
            return render_template('google_new_password.html', csrf=ticket['csrf'], message='Use 12–128 characters and enter matching passwords.'), 400
        try:
            connection = db()
            connection.execute('UPDATE users SET password_hash=:p0 WHERE id=:p1', {'p0':generate_password_hash(password), 'p1':ticket['uid']})
            connection.commit()
        except Exception:
            db().rollback()
            return error('Password setup failed. Sign in with Google.', 400)
        session.pop('nexus_new_password', None)
        return redirect('/')

    @app.route('/auth/google/link', methods=['GET', 'POST'])
    @limiter.limit('12 per hour')
    def nexus_google_link():
        # Retire the old password prompt and discard stale linking sessions.
        session.pop('nexus_google_link', None)
        return redirect('/')
