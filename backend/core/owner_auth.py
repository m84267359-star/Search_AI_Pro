"""Owner approval gate. Single deployment with a persistent private SQLite state file.
The main account database is unchanged. All non-public HTTP endpoints are gated.
"""
import base64
import hashlib
import hmac
import io
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

import click
import pyotp
import qrcode
from cryptography.fernet import Fernet
from flask import jsonify, redirect, render_template, request, session
from flask_login import current_user, logout_user, user_logged_in, user_logged_out

# NEXUS_SHARED_TOTP_V5
SESSION_KEY = 'nexus_owner_sid'
# NEXUS_OWNER_ENV_V2
# Defaults preserve compatibility with isolated tests and older installations.
def policy_int(name, default, minimum, maximum):
    raw = os.getenv(name, str(default))
    if not re.fullmatch(r'[0-9]{1,8}', raw):
        raise ValueError(name + ' must be a whole number.')
    value = int(raw)
    if not minimum <= value <= maximum:
        raise ValueError(f'{name} must be between {minimum} and {maximum}.')
    return value


def policy_text(name, default, limit):
    value = os.getenv(name, default).strip()
    if not value or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError('Invalid ' + name)
    return value


def owner_policy():
    p = {
        'name': policy_text('NEXUS_OWNER_NAME', 'Platform owner', 100),
        'phone': policy_text('NEXUS_OWNER_PHONE', 'Not configured', 40),
        'location': policy_text('NEXUS_OWNER_LOCATION', 'Not configured', 150),
        'issuer': policy_text('NEXUS_OWNER_TOTP_ISSUER', 'Agentic Nexus Owner', 100),
        'max_attempts': policy_int('NEXUS_OWNER_MAX_ATTEMPTS', 5, 1, 10),
        'session_hours': policy_int('NEXUS_OWNER_SESSION_HOURS', 12, 1, 24),
        'pending_ttl': policy_int('NEXUS_OWNER_PENDING_SECONDS', 900, 60, 3600),
        'totp_attempts': policy_int('NEXUS_OWNER_TOTP_MAX_ATTEMPTS', 5, 1, 10),
        'totp_lock': policy_int('NEXUS_OWNER_TOTP_LOCK_SECONDS', 300, 60, 3600),
    }
    p['phone_link'] = re.sub(r'[^0-9+]', '', p['phone'])
    return p
PUBLIC = {'home', 'static', 'me', 'login', 'register', 'nexus_google_register',
          'nexus_google_start', 'nexus_google_callback'}
PENDING = {'nexus_owner_gate', 'nexus_owner_cancel', 'logout', 'nexus_new_password'}


def enabled():
    return (os.getenv('NEXUS_OWNER_AUTH', '').lower() == 'true' or
            os.getenv('NEXUS_PRODUCTION', '').lower() == 'true')


def register_owner_auth(app, db, limiter):
    policy = owner_policy()
    # Keep the rate limiter alive for the application lifetime.
    app.extensions['nexus_owner_limiter'] = limiter

    def configuration():
        email = os.getenv('NEXUS_OWNER_EMAIL', '').strip().lower()
        raw_path = os.getenv('NEXUS_OWNER_STATE_PATH', '').strip()
        key = os.getenv('FLASK_SECRET_KEY', '')
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or email == 'admin@example.com':
            raise ValueError('Configure NEXUS_OWNER_EMAIL with the existing owner account.')
        if len(key) < 32 or key.lower() in {'replace_me', 'change_me', 'your_secret_key'} or app.secret_key != key:
            raise ValueError('Configure a stable private FLASK_SECRET_KEY of at least 32 characters.')
        if not raw_path or not Path(raw_path).is_absolute():
            raise ValueError('Configure NEXUS_OWNER_STATE_PATH as a private absolute path outside the project.')
        path = Path(raw_path).resolve()
        project = Path(app.root_path).resolve().parent
        if path.is_relative_to(project) or path.suffix.lower() not in {'.sqlite3', '.db'}:
            raise ValueError('Owner state must be a .sqlite3 or .db file outside the project.')
        secret = hmac.digest(key.encode(), b'nexus-owner-auth-v1', 'sha256')
        return email, path, secret, Fernet(base64.urlsafe_b64encode(secret))

    def digest(key, purpose, value):
        return hmac.new(key, (purpose + ':' + value).encode(), hashlib.sha256).hexdigest()

    # NEXUS_OWNER_ENV_IDENTITY_V3
    def identity_tag(key, email, uid):
        # Runtime enrollment binding, not a stored configuration value.
        return digest(key, 'identity', email + '\n' + str(uid))

    @contextmanager
    def transaction():
        email, path, key, cipher = configuration()
        if not path.is_file():
            raise RuntimeError('Owner access is not initialized.')
        # Resolve the owner from .env and the actual accounts database.
        # Unknown accounts fail closed without modifying existing state.
        try:
            uid = get_owner_row(email)
        except click.ClickException as exc:
            raise RuntimeError('Configured owner account not found.') from exc
        tag = identity_tag(key, email, uid)
        conn = sqlite3.connect(path, timeout=5, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('BEGIN IMMEDIATE')
            state = conn.execute('SELECT * FROM owner_state WHERE id=1').fetchone()
            if state is None:
                raise RuntimeError('Owner state not initialized.')
            # Validate key continuity BEFORE migrating or revoking anything.
            if not hmac.compare_digest(state['key_check'], digest(key, 'check', 'v1')):
                raise RuntimeError('Owner state key mismatch.')
            columns = set(state.keys())
            if 'identity_tag' not in columns:
                if not {'email', 'uid'} <= columns:
                    raise RuntimeError('Unknown owner state schema.')
                # SQLite DDL and all changes below are in the same transaction.
                old_tag = identity_tag(key, state['email'], state['uid'])
                conn.execute("ALTER TABLE owner_state ADD COLUMN identity_tag TEXT NOT NULL DEFAULT ''")
                conn.execute('UPDATE owner_state SET identity_tag=? WHERE id=1', (old_tag,))
                conn.execute('ALTER TABLE owner_state DROP COLUMN email')
                conn.execute('ALTER TABLE owner_state DROP COLUMN uid')
                state = conn.execute('SELECT * FROM owner_state WHERE id=1').fetchone()
            if not hmac.compare_digest(state['identity_tag'], tag):
                # A trusted server configuration change revokes all prior access.
                # Recovery stays offline; never silently authorize the new owner.
                conn.execute("UPDATE owner_state SET identity_tag=?,setup_hash='',secret=NULL,activated=0,last_step=-1,fail_count=0,fail_until=0 WHERE id=1", (tag,))
                conn.execute('DELETE FROM owner_logins')
                record(conn, uid, 'owner-identity-changed')
                state = conn.execute('SELECT * FROM owner_state WHERE id=1').fetchone()
            # These values are resolved at runtime, never persisted in owner_state.
            state = dict(state)
            state.update(email=email, uid=uid)
            yield conn, state, key, cipher
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def owner(state):
        return (current_user.is_authenticated and str(current_user.id) == state['uid'] and
                current_user.email.lower() == state['email'])

    def record(conn, uid, action):
        conn.execute('INSERT INTO owner_events(at,uid,action) VALUES(?,?,?)', (int(time.time()), str(uid), action))
        conn.execute('DELETE FROM owner_events WHERE id NOT IN (SELECT id FROM owner_events ORDER BY id DESC LIMIT 1000)')

    def active_login(conn):
        sid = session.get(SESSION_KEY)
        if not isinstance(sid, str) or not current_user.is_authenticated:
            return None
        row = conn.execute('SELECT * FROM owner_logins WHERE sid=? AND uid=?', (sid, str(current_user.id))).fetchone()
        if row is None or row['expires'] <= int(time.time()):
            return None
        return row

    def csrf():
        return session.setdefault('csrf', secrets.token_urlsafe(32))

    def check_csrf():
        token = request.form.get('csrf', '')
        expected = session.get('csrf', '')
        return bool(expected and hmac.compare_digest(expected.encode(), token.encode()))

    def page(kind, **values):
        return render_template('owner_auth.html', kind=kind, csrf=csrf(), policy=policy, **values)

    def unavailable():
        if request.path.startswith('/api/'):
            return jsonify(error='Owner security is unavailable. Contact the owner.'), 503
        return 'Owner security is unavailable. Contact the owner.', 503

    def fresh_totp(conn, state, cipher, value):
        now = int(time.time())
        if not state['secret'] or state['fail_until'] > now and state['fail_count'] >= policy['totp_attempts']:
            return False
        secret = cipher.decrypt(state['secret'].encode()).decode()
        totp = pyotp.TOTP(secret)
        step = now // 30
        matched = None
        if re.fullmatch(r'[0-9]{6}', value):
            for counter in (step,):
                if hmac.compare_digest(totp.at(counter * 30), value):
                    matched = counter
                    break
        if matched is None or matched <= state['last_step']:
            count = state['fail_count'] + 1 if state['fail_until'] > now else 1
            until = state['fail_until'] if state['fail_until'] > now else now + policy['totp_lock']
            conn.execute('UPDATE owner_state SET fail_count=?,fail_until=? WHERE id=1', (count, until))
            return False
        conn.execute('UPDATE owner_state SET last_step=?,fail_count=0,fail_until=0 WHERE id=1', (matched,))
        return True

    def grant(conn, row):
        conn.execute('UPDATE owner_logins SET approved=1,expires=?,code_hash=NULL,code_until=0,enroll=0 WHERE sid=?',
                     (int(time.time()) + policy['session_hours'] * 3600, row['sid']))
        record(conn, row['uid'], 'login-approved')

    def purge(conn):
        conn.execute('DELETE FROM owner_logins WHERE expires<=?', (int(time.time()),))

    def get_owner_row(email):
        row = db().execute('SELECT id,email FROM users WHERE email=:p0', {'p0': email}).fetchone()
        if not row or row['email'].lower() != email:
            raise click.ClickException('Owner must already have a verified existing account.')
        return str(row['id'])

    @app.cli.command('owner-auth-init')
    def owner_auth_init():
        """Create private initial state once; never overwrite existing state."""
        email, path, key, cipher = configuration()
        uid = get_owner_row(email)
        if path.exists():
            raise click.ClickException('Owner state already exists. Initialization refused.')
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Exclusive creation prevents a second initialization from overwriting state.
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        setup, recovery = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        conn = sqlite3.connect(path)
        try:
            conn.executescript('''
              CREATE TABLE owner_state(id INTEGER PRIMARY KEY CHECK(id=1),identity_tag TEXT NOT NULL,
                key_check TEXT NOT NULL,setup_hash TEXT NOT NULL,recovery_hash TEXT NOT NULL,secret TEXT,
                activated INTEGER NOT NULL DEFAULT 0,last_step INTEGER NOT NULL DEFAULT -1,
                fail_count INTEGER NOT NULL DEFAULT 0,fail_until INTEGER NOT NULL DEFAULT 0);
              CREATE TABLE owner_logins(sid TEXT PRIMARY KEY,uid TEXT NOT NULL,email TEXT NOT NULL,
                request_id TEXT NOT NULL UNIQUE,expires INTEGER NOT NULL,approved INTEGER NOT NULL DEFAULT 0,
                enroll INTEGER NOT NULL DEFAULT 0,code_hash TEXT,code_until INTEGER NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0);
              CREATE TABLE owner_events(id INTEGER PRIMARY KEY,at INTEGER NOT NULL,uid TEXT NOT NULL,action TEXT NOT NULL);
            ''')
            conn.execute('INSERT INTO owner_state(id,identity_tag,key_check,setup_hash,recovery_hash) VALUES(1,?,?,?,?)',
                         (identity_tag(key,email,uid), digest(key,'check','v1'),digest(key,'setup',setup),digest(key,'recovery',recovery)))
            conn.commit()
        finally:
            conn.close()
        click.echo('Owner state initialized. Keep both keys PRIVATE and OFFLINE.')
        click.echo('Open Settings > Owner Authentication after signing in as the owner.')
        click.echo('Recovery key: ' + recovery)

    @app.cli.command('owner-auth-recover')
    def owner_auth_recover():
        """Offline recovery only; revoke all approvals and rotate secrets."""
        recovery = click.prompt('Offline recovery key', hide_input=True)
        with transaction() as (conn,state,key,cipher):
            if not hmac.compare_digest(state['recovery_hash'],digest(key,'recovery',recovery)):
                raise click.ClickException('Recovery refused.')
            if get_owner_row(state['email']) != state['uid']:
                raise click.ClickException('Owner account mismatch.')
            setup, new_recovery = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
            conn.execute('UPDATE owner_state SET setup_hash=?,recovery_hash=?,secret=NULL,activated=0,last_step=-1,fail_count=0,fail_until=0 WHERE id=1',
                         (digest(key,'setup',setup),digest(key,'recovery',new_recovery)))
            conn.execute('DELETE FROM owner_logins')
            record(conn,state['uid'],'offline-recovery')
        click.echo('Previous approvals revoked. Save these new private keys offline.')
        click.echo('Open Settings > Owner Authentication after signing in as the owner.')
        click.echo('Recovery key: '+new_recovery)

    # NEXUS_OWNER_TERMINAL_RESET_V4
    @app.cli.command('owner-auth-reset')
    @click.confirmation_option(prompt='Reset owner authenticator and revoke ALL login approvals?')
    def owner_auth_reset():
        with transaction() as (conn,state,key,cipher):
            setup=secrets.token_urlsafe(32)
            recovery=secrets.token_urlsafe(48)
            conn.execute('UPDATE owner_state SET setup_hash=?,recovery_hash=?,secret=NULL,activated=0,last_step=-1,fail_count=0,fail_until=0 WHERE id=1',
                         (digest(key,'setup',setup),digest(key,'recovery',recovery)))
            conn.execute('DELETE FROM owner_logins')
            record(conn,state['uid'],'terminal-reset')
        click.echo('Reset complete. Sign in as the configured owner and open Settings > Owner Authentication.')
        click.echo('Optional offline recovery key: '+recovery)

    @user_logged_in.connect_via(app)
    def primary_login(sender, user, **extra):
        if not enabled():
            return
        with transaction() as (conn,state,key,cipher):
            old = session.pop(SESSION_KEY, None)
            if isinstance(old,str):
                conn.execute('DELETE FROM owner_logins WHERE sid=?',(old,))
            purge(conn)
            sid = secrets.token_urlsafe(32)
            conn.execute('INSERT INTO owner_logins(sid,uid,email,request_id,expires) VALUES(?,?,?,?,?)',
                         (sid,str(user.id),user.email.lower(),secrets.token_hex(8),int(time.time())+policy['pending_ttl']))
            record(conn,user.id,'primary-login')
            session[SESSION_KEY] = sid

    @user_logged_out.connect_via(app)
    def primary_logout(sender, user, **extra):
        sid = session.pop(SESSION_KEY,None)
        if enabled() and isinstance(sid,str):
            with transaction() as (conn,state,key,cipher):
                conn.execute('DELETE FROM owner_logins WHERE sid=?',(sid,))
                record(conn,user.id if user else '?','logout')

    # Keep signal receivers alive for the lifetime of the application.
    app.extensions['nexus_owner_receivers'] = (primary_login, primary_logout)

    @app.context_processor
    def owner_settings_link():
        # Visibility is only UI convenience. Routes enforce the real authorization.
        return {'nexus_owner_settings': enabled() and current_user.is_authenticated and
                current_user.email.lower()==os.getenv('NEXUS_OWNER_EMAIL','').strip().lower()}

    @app.before_request
    def owner_gate():
        if not enabled() or request.endpoint == 'static':
            return None
        if request.endpoint is None:
            return None  # Flask 404/405; no application route executed.
        try:
            with transaction() as (conn,state,key,cipher):
                row = active_login(conn)
                activated = bool(state['activated'])
                is_owner = owner(state)
                bootstrap = is_owner and not activated and bool(state['setup_hash'])
            if not current_user.is_authenticated:
                if request.endpoint in PUBLIC:
                    return None
                if request.path.startswith('/api/'):
                    return jsonify(error='Please log in'),401
                return redirect('/')
            if row is None:
                # Pre-installation sessions and expired sessions cannot become approved.
                logout_user()
                session.clear()
                if request.path.startswith('/api/'):
                    return jsonify(error='Session expired. Sign in again.', authenticated=False),401
                return redirect('/')
            if bootstrap or (row['approved'] and activated):
                if request.endpoint == 'me' and is_owner:
                    return jsonify(authenticated=True,email=current_user.email,admin=bool(getattr(current_user,'is_admin',False)),owner_settings=True,owner_setup_required=bootstrap)
                return None
            if request.endpoint == 'me':
                return jsonify(authenticated=False, owner_auth_required=True)
            if request.endpoint in PENDING:
                return None
            if request.path.startswith('/api/'):
                return jsonify(error='Owner authentication required.', owner_auth_required=True),403
            return redirect('/auth/owner')
        except (ValueError, RuntimeError, sqlite3.Error):
            return unavailable()

    @app.route('/auth/owner',methods=['GET','POST'])
    @limiter.limit('20 per minute; 100 per hour')
    def nexus_owner_gate():
        if not enabled() or not current_user.is_authenticated:
            return redirect('/')
        with transaction() as (conn,state,key,cipher):
            row=active_login(conn)
            if row is None:
                return redirect('/')
            is_owner=owner(state)
            if (row['approved'] and state['activated']) or (is_owner and not state['activated'] and state['setup_hash']):
                return redirect('/')
            message=''
            if request.method=='POST':
                if not check_csrf():
                    return 'Invalid security request.',403
                if request.form.get('action')=='verify' and state['activated']:
                    if row['attempts']>=policy['max_attempts']:
                        message='Too many attempts. Sign out and sign in again.'
                    elif fresh_totp(conn,state,cipher,request.form.get('code','').strip()):
                        grant(conn,row)
                        return redirect('/')
                    else:
                        conn.execute('UPDATE owner_logins SET attempts=attempts+1 WHERE sid=?',(row['sid'],))
                        message='Invalid, expired, already used or temporarily locked code. Ask for a fresh code.'
                else:
                    message='Owner setup is not complete.'
            return page('owner' if is_owner and state['activated'] else 'visitor',message=message,
                        available=bool(state['activated']))

    @app.post('/auth/owner/cancel')
    def nexus_owner_cancel():
        if not current_user.is_authenticated or not check_csrf():
            return 'Invalid security request.',403
        logout_user();session.clear()
        return redirect('/')

    @app.route('/auth/owner/manage',methods=['GET','POST'])
    @limiter.limit('20 per minute; 100 per hour')
    def nexus_owner_manage():
        if not enabled() or not current_user.is_authenticated:
            return 'Forbidden',403
        with transaction() as (conn,state,key,cipher):
            row=active_login(conn)
            if not owner(state) or not row:
                return 'Forbidden',403
            if state['activated']:
                if not row['approved']:
                    return 'Forbidden',403
                if request.method=='POST':
                    return 'Authenticator is already active. Reset only from server terminal.',403
                return page('manage',message='')
            # Initial enrollment must have been armed by trusted server init/reset.
            if not state['setup_hash']:
                return 'Owner enrollment must be enabled from the server terminal.',403
            message=''
            if request.method=='POST':
                if not check_csrf():
                    return 'Invalid security request.',403
                action=request.form.get('action','')
                if action=='setup' and not state['secret']:
                    secret=pyotp.random_base32()
                    conn.execute('UPDATE owner_state SET secret=?,last_step=-1 WHERE id=1',(cipher.encrypt(secret.encode()).decode(),))
                    conn.execute('UPDATE owner_logins SET enroll=0 WHERE uid=?',(row['uid'],))
                    conn.execute('UPDATE owner_logins SET enroll=1 WHERE sid=?',(row['sid'],))
                    return redirect('/auth/owner/manage')
                if action=='verify' and row['enroll'] and state['secret']:
                    if fresh_totp(conn,state,cipher,request.form.get('code','').strip()):
                        conn.execute("UPDATE owner_state SET activated=1,setup_hash='' WHERE id=1")
                        # All other primary sessions must start again after enrollment.
                        conn.execute('DELETE FROM owner_logins WHERE sid<>?',(row['sid'],))
                        record(conn,row['uid'],'enrollment-completed')
                        grant(conn,row)
                        return redirect('/?page=settings')
                    message='Invalid or expired Authenticator code. Try a fresh code.'
                else:
                    message='QR setup is not available in this session. Use the original setup session or terminal reset.'
            if row['enroll'] and state['secret']:
                secret=cipher.decrypt(state['secret'].encode()).decode()
                uri=pyotp.TOTP(secret).provisioning_uri(name=state['email'],issuer_name=policy['issuer'])
                buffer=io.BytesIO(); qrcode.make(uri).save(buffer,format='PNG')
                return page('enroll',qr=base64.b64encode(buffer.getvalue()).decode(),message=message)
            if state['secret']:
                return page('setup_locked',message=message)
            return page('setup',message=message)

    @app.after_request
    def private_owner_response(response):
        if request.path.startswith('/auth/owner'):
            response.headers['Cache-Control']='no-store, max-age=0'
            response.headers['Referrer-Policy']='no-referrer'
            response.headers['X-Frame-Options']='DENY'
            response.headers['Content-Security-Policy']="default-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        return response
