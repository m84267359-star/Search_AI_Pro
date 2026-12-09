"""Isolated gate regression tests: no real accounts, API keys, or database mutations."""
import base64
import hmac
import re
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

import pyotp
import pytest
from cryptography.fernet import Fernet
from flask import Flask, jsonify, request, session
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from backend.core import owner_auth


@pytest.fixture
def system(tmp_path, monkeypatch):
    key = 'isolated-test-key-' + 'x'*40
    owner_email = 'owner@example.test'
    path = tmp_path/'private.sqlite3'
    for name,value in {'NEXUS_OWNER_AUTH':'true','NEXUS_PRODUCTION':'false',
                       'NEXUS_OWNER_EMAIL':owner_email,'NEXUS_OWNER_STATE_PATH':str(path),
                       'FLASK_SECRET_KEY':key}.items():
        monkeypatch.setenv(name,value)
    # NEXUS_OWNER_ENV_V2
    for name,value in {'NEXUS_OWNER_NAME': 'Manish Kumawat', 'NEXUS_OWNER_PHONE': '+91 9352740324', 'NEXUS_OWNER_LOCATION': 'Udaipur, Rajasthan, India', 'NEXUS_OWNER_CODE_LENGTH': '8', 'NEXUS_OWNER_CODE_EXPIRY': '300', 'NEXUS_OWNER_MAX_ATTEMPTS': '5', 'NEXUS_OWNER_SESSION_HOURS': '12', 'NEXUS_OWNER_TOTP_ISSUER': 'Agentic Nexus Owner', 'NEXUS_OWNER_PENDING_SECONDS': '900', 'NEXUS_OWNER_TOTP_MAX_ATTEMPTS': '5', 'NEXUS_OWNER_TOTP_LOCK_SECONDS': '300'}.items():
        monkeypatch.setenv(name,value)
    clock = [int(time.time())]
    monkeypatch.setattr(owner_auth,'time',SimpleNamespace(time=lambda:clock[0]))
    app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[1]/'frontend'/'templates'))
    app.secret_key=key
    app.config.update(TESTING=True,RATELIMIT_ENABLED=False)
    manager=LoginManager(app)
    limiter=Limiter(get_remote_address,app=app,storage_uri='memory://')
    class User(UserMixin):
        def __init__(self,uid,email):
            self.id=uid;self.email=email
    users={u.id:u for u in [User('1',owner_email),User('2','visitor@example.test'),User('3','other@example.test')]}
    @manager.user_loader
    def load_user(uid):
        return users.get(uid)
    @app.get('/')
    def home():
        session.setdefault('csrf','test-csrf')
        return 'home'
    @app.get('/api/me')
    def me():
        return jsonify(authenticated=current_user.is_authenticated)
    @app.post('/api/login')
    def login():
        login_user(users[request.json['uid']]);return jsonify(ok=True)
    @app.post('/api/logout')
    @login_required
    def logout():
        logout_user();return jsonify(ok=True)
    @app.get('/api/protected')
    @login_required
    def protected():
        return 'protected'
    @app.post('/webhook-example')
    def webhook():
        return 'protected webhook'
    class FakeDB:
        def execute(self,sql,params):
            match=next((u for u in users.values() if u.email==params['p0']),None)
            return SimpleNamespace(fetchone=lambda: {'id':int(match.id),'email':match.email} if match else None)
    owner_auth.register_owner_auth(app,FakeDB,limiter)
    result=app.test_cli_runner().invoke(args=['owner-auth-init'])
    assert result.exit_code==0, result.output
    recovery=re.search(r'Recovery key: (\S+)',result.output)[1]
    def client(uid):
        c=app.test_client();c.get('/');assert c.post('/api/login',json={'uid':uid}).status_code==200;return c
    def post(c,action,code,path='/auth/owner',**extra):
        with c.session_transaction() as s:
            csrf=s['csrf']
        return c.post(path,data={'action':action,'code':code,'csrf':csrf,**extra})
    def enroll(c):
        assert post(c,'setup','',path='/auth/owner/manage').status_code==302
        assert b'data:image/png;base64,' in c.get('/auth/owner/manage').data
        with sqlite3.connect(path) as conn:
            encrypted=conn.execute('SELECT secret FROM owner_state').fetchone()[0]
        derived=hmac.digest(key.encode(),b'nexus-owner-auth-v1','sha256')
        secret=Fernet(base64.urlsafe_b64encode(derived)).decrypt(encrypted.encode()).decode()
        totp=pyotp.TOTP(secret)
        assert post(c,'verify',totp.at(clock[0]),path='/auth/owner/manage').status_code==302
        return totp
    return SimpleNamespace(app=app,path=path,clock=clock,recovery=recovery,client=client,post=post,enroll=enroll)



# NEXUS_SHARED_TOTP_V5

def test_owner_enrollment_and_login_isolation(system):
    s=system; visitor=s.client('2'); owner=s.client('1')
    assert visitor.get('/api/protected').status_code==403
    assert visitor.get('/api/me').json['owner_auth_required'] is True
    assert visitor.post('/webhook-example').status_code==302
    assert b'data:image/png;base64,' not in s.post(visitor,'setup','',path='/auth/owner/manage').data
    assert owner.get('/api/protected').status_code==200
    assert owner.get('/api/me').json['owner_setup_required'] is True
    assert owner.get('/api/me').json['owner_settings'] is True
    assert owner.post('/auth/owner/manage',data={'action':'setup'}).status_code==403
    assert b'Generate authentication QR' in owner.get('/auth/owner/manage').data
    totp=s.enroll(owner)
    assert owner.get('/api/protected').status_code==200
    assert owner.get('/api/me').json['owner_setup_required'] is False
    assert b'data:image/png;base64,' not in owner.get('/auth/owner/manage').data
    assert s.post(owner,'setup','',path='/auth/owner/manage').status_code==403
    assert visitor.get('/api/protected').status_code==401
    visitor=s.client('2'); other=s.client('3')
    assert visitor.get('/api/protected').status_code==403
    html=visitor.get('/auth/owner').data
    assert b'Authentication code (6 digits)' in html and b'Share this request ID' not in html
    s.clock[0]+=30
    code=totp.at(s.clock[0])
    assert s.post(visitor,'verify',code).status_code==302
    assert visitor.get('/api/protected').status_code==200
    assert visitor.get('/auth/owner/manage').status_code==403
    assert s.post(other,'verify',code).status_code==200
    assert other.get('/api/protected').status_code==403
    cookie=visitor.get_cookie('session').value
    assert visitor.post('/api/logout').status_code==200
    replay=s.app.test_client(); replay.set_cookie('session',cookie)
    assert replay.get('/api/protected').status_code==401
    visitor=s.client('2')
    assert s.post(visitor,'verify',code).status_code==200
    assert visitor.get('/api/protected').status_code==403
    s.clock[0]+=30
    assert s.post(visitor,'verify',totp.at(s.clock[0])).status_code==302


def test_owner_relogin_and_expiration(system):
    s=system; owner=s.client('1'); totp=s.enroll(owner)
    assert owner.post('/api/logout').status_code==200
    owner=s.client('1')
    assert owner.get('/api/protected').status_code==403
    assert owner.get('/api/me').json['owner_auth_required'] is True
    s.clock[0]+=30; code=totp.at(s.clock[0]); s.clock[0]+=30
    assert s.post(owner,'verify',code).status_code==200
    assert owner.get('/api/protected').status_code==403
    assert s.post(owner,'verify',totp.at(s.clock[0])).status_code==302
    s.clock[0]+=12*3600+1
    assert owner.get('/api/protected').status_code==401


def test_terminal_reset_and_offline_recovery(system):
    s=system; owner=s.client('1'); totp=s.enroll(owner); visitor=s.client('2')
    s.clock[0]+=30
    assert s.post(visitor,'verify',totp.at(s.clock[0])).status_code==302
    assert s.app.test_cli_runner().invoke(args=['owner-auth-init']).exit_code!=0
    result=s.app.test_cli_runner().invoke(args=['owner-auth-reset'],input='y\n')
    assert result.exit_code==0,result.output
    assert owner.get('/api/protected').status_code==401
    assert visitor.get('/api/protected').status_code==401
    with sqlite3.connect(s.path) as conn:
        assert conn.execute('SELECT activated,secret FROM owner_state').fetchone()==(0,None)
    owner=s.client('1'); assert owner.get('/api/protected').status_code==200
    s.enroll(owner)
    recovery=re.search(r'Optional offline recovery key: (\S+)',result.output)[1]
    result=s.app.test_cli_runner().invoke(args=['owner-auth-recover'],input=recovery+'\n')
    assert result.exit_code==0,result.output
    assert owner.get('/api/protected').status_code==401


def test_production_fails_closed(system,monkeypatch,tmp_path):
    s=system
    monkeypatch.setenv('NEXUS_OWNER_AUTH','false')
    monkeypatch.setenv('NEXUS_PRODUCTION','true')
    monkeypatch.setenv('NEXUS_OWNER_STATE_PATH',str(tmp_path/'missing.sqlite3'))
    assert s.app.test_client().get('/').status_code==503
    assert s.app.test_client().post('/api/login',json={'uid':'1'}).status_code==503


def test_owner_policy_configuration(monkeypatch):
    monkeypatch.setenv('NEXUS_OWNER_MAX_ATTEMPTS','3')
    monkeypatch.setenv('NEXUS_OWNER_PENDING_SECONDS','600')
    # Old approval-code settings are no longer relevant to shared TOTP.
    monkeypatch.setenv('NEXUS_OWNER_CODE_LENGTH','8')
    monkeypatch.setenv('NEXUS_OWNER_CODE_EXPIRY','300')
    p=owner_auth.owner_policy()
    assert p['max_attempts']==3 and p['pending_ttl']==600
    assert 'code_length' not in p and 'code_ttl' not in p
    monkeypatch.setenv('NEXUS_OWNER_MAX_ATTEMPTS','0')
    with pytest.raises(ValueError): owner_auth.owner_policy()


def test_env_owner_change_revokes_approvals(system,monkeypatch):
    s=system; old=s.client('1'); totp=s.enroll(old); visitor=s.client('2')
    s.clock[0]+=30
    assert s.post(visitor,'verify',totp.at(s.clock[0])).status_code==302
    monkeypatch.setenv('NEXUS_OWNER_EMAIL','missing@example.test')
    assert s.app.test_client().get('/').status_code==503
    with sqlite3.connect(s.path) as conn:
        assert conn.execute('SELECT activated FROM owner_state').fetchone()[0]==1
    monkeypatch.setenv('NEXUS_OWNER_EMAIL','visitor@example.test')
    assert s.app.test_client().get('/').status_code==200
    assert old.get('/api/protected').status_code==401
    assert visitor.get('/api/protected').status_code==401
    new=s.client('2')
    assert new.get('/api/protected').status_code==403
    assert b'data:image/png;base64,' not in s.post(new,'setup','',path='/auth/owner/manage').data
    result=s.app.test_cli_runner().invoke(args=['owner-auth-reset'],input='y\n')
    assert result.exit_code==0,result.output
    new=s.client('2'); old=s.client('1')
    assert new.get('/api/protected').status_code==200
    assert old.get('/api/protected').status_code==403
    s.enroll(new)
    with sqlite3.connect(s.path) as conn:
        cols={r[1] for r in conn.execute('PRAGMA table_info(owner_state)')}
        assert 'email' not in cols and 'uid' not in cols and 'identity_tag' in cols


def test_legacy_owner_state_migration(system):
    s=system; old=s.client('1'); s.enroll(old)
    with sqlite3.connect(s.path) as conn:
        conn.execute("ALTER TABLE owner_state ADD COLUMN email TEXT NOT NULL DEFAULT 'owner@example.test'")
        conn.execute("ALTER TABLE owner_state ADD COLUMN uid TEXT NOT NULL DEFAULT '1'")
        conn.execute('ALTER TABLE owner_state DROP COLUMN identity_tag')
    assert old.get('/api/protected').status_code==200
    with sqlite3.connect(s.path) as conn:
        cols={r[1] for r in conn.execute('PRAGMA table_info(owner_state)')}
        assert 'email' not in cols and 'uid' not in cols
        assert conn.execute('SELECT activated FROM owner_state').fetchone()[0]==1


def test_incorrect_codes_lock_and_expire(system):
    s=system; owner=s.client('1'); totp=s.enroll(owner); visitor=s.client('2')
    s.clock[0]+=30
    for _ in range(5):
        assert s.post(visitor,'verify','not-a-code').status_code==200
    assert s.post(visitor,'verify',totp.at(s.clock[0])).status_code==200
    assert visitor.get('/api/protected').status_code==403
    visitor=s.client('2')
    assert s.post(visitor,'verify',totp.at(s.clock[0])).status_code==200
    s.clock[0]+=301
    assert s.post(visitor,'verify',totp.at(s.clock[0])).status_code==302
