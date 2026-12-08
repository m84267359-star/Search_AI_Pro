"""Owner-scoped encrypted workflow credential storage."""
import os
import re
import json
from contextvars import ContextVar
from uuid import uuid4
from cryptography.fernet import Fernet, InvalidToken
from database.database_backend import database_session, execute, fetch_one, fetch_all

PROVIDERS = {'gemini': 'GEMINI_API_KEY', 'tavily': 'TAVILY_API_KEY'}
_context = ContextVar('workflow_credentials', default=None)

def cipher():
    key = os.environ.get('NEXUS_WORKFLOW_CREDENTIAL_KEY', '')
    try:
        return Fernet(key.encode('ascii'))
    except (ValueError, UnicodeError):
        raise RuntimeError('Configure the workflow credential encryption key.') from None

def init_schema(conn):
    execute(conn, """CREATE TABLE IF NOT EXISTS visual_workflow_credentials (
      id TEXT PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      provider TEXT NOT NULL CHECK(provider IN ('gemini','tavily')),
      name TEXT NOT NULL, encrypted_secret TEXT NOT NULL,
      UNIQUE(user_id,provider,name))""")

def seal(uid, provider, cid, secret):
    return cipher().encrypt(json.dumps([str(uid),provider,cid,secret]).encode()).decode('ascii')

def unseal(uid, provider, cid, encrypted):
    try:
        owner, kind, ident, secret = json.loads(cipher().decrypt(encrypted.encode('ascii')))
        if (owner,kind,ident) != (str(uid),provider,cid):
            raise ValueError('Invalid credential binding')
        return secret
    except (InvalidToken, ValueError, TypeError, UnicodeError):
        raise RuntimeError('Credential could not be decrypted.') from None

def resolve(uid, provider, cid):
    if provider not in PROVIDERS or not isinstance(cid,str) or not re.fullmatch('[a-f0-9]{32}',cid):
        raise ValueError('Invalid credential reference.')
    with database_session(read_only=True) as conn:
        row=fetch_one(conn,'SELECT encrypted_secret FROM visual_workflow_credentials WHERE id=:id AND user_id=:uid AND provider=:provider',dict(id=cid,uid=uid,provider=provider))
    if not row:
        raise ValueError('Credential unavailable for this user and provider.')
    return unseal(uid,provider,cid,row['encrypted_secret'])

def provider_key(provider):
    context=_context.get() or {}
    if provider in context:
        return context[provider]
    return os.getenv(PROVIDERS[provider], '').strip()

def execute_with_credentials(node, previous, results, *, uid, **kwargs):
    from workflows.visual_workflow_engine import execute_node
    config=node['config']
    keys={}
    provider={'agent':'gemini','search':'tavily'}.get(node['node_type'])
    if provider:
        cid=config.get('credential_id','')
        if cid != '':
            keys[provider]=resolve(uid,provider,cid)
        # Research agents can also invoke the existing search service.
        if provider=='gemini' and config.get('tavily_credential_id','') != '':
            keys['tavily']=resolve(uid,'tavily',config['tavily_credential_id'])
    token=_context.set(keys)
    try:
        return execute_node(node,previous,results,uid=uid,**kwargs)
    finally:
        _context.reset(token)

def register_credential_routes(app, limiter, csrf_required):
    from flask import jsonify, request
    from flask_login import login_required,current_user
    from sqlalchemy.exc import IntegrityError
    base='/api/workflow-credentials'
    def response(**data):
        r=jsonify(**data); r.headers['Cache-Control']='no-store'; return r
    @app.get(base)
    @login_required
    def workflow_credentials_list():
        with database_session(read_only=True) as conn:
            rows=fetch_all(conn,'SELECT id,provider,name FROM visual_workflow_credentials WHERE user_id=:uid ORDER BY name,id',{'uid':int(current_user.id)})
        return response(credentials=rows)
    @app.post(base)
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def workflow_credentials_create():
        request.max_content_length=8192
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'provider','name','secret'}:
            return response(error='Invalid credential fields.'),400
        provider,name,secret=body['provider'],body['name'],body['secret']
        if not isinstance(provider,str) or provider not in PROVIDERS or not isinstance(name,str) or not 1<=len(name.strip())<=80 or not isinstance(secret,str) or not re.fullmatch(r'[!-~]{8,512}',secret):
            return response(error='Invalid credential configuration.'),400
        uid=int(current_user.id); cid=uuid4().hex
        try:
            encrypted=seal(uid,provider,cid,secret)
            with database_session(write_lock=True) as conn:
                count=fetch_one(conn,'SELECT COUNT(*) AS n FROM visual_workflow_credentials WHERE user_id=:uid',{'uid':uid})['n']
                if count>=30: return response(error='Maximum 30 credentials.'),409
                execute(conn,'INSERT INTO visual_workflow_credentials(id,user_id,provider,name,encrypted_secret) VALUES(:id,:uid,:provider,:name,:secret)',dict(id=cid,uid=uid,provider=provider,name=name.strip(),secret=encrypted))
        except IntegrityError:
            return response(error='Credential name already exists.'),409
        except RuntimeError:
            return response(error='Credential encryption is unavailable.'),503
        return response(id=cid,provider=provider,name=name.strip()),201
    @app.delete(base+'/<cid>')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def workflow_credentials_delete(cid):
        with database_session(write_lock=True) as conn:
            result=execute(conn,'DELETE FROM visual_workflow_credentials WHERE id=:id AND user_id=:uid',dict(id=cid,uid=int(current_user.id)))
            if not result.rowcount: return response(error='Credential not found.'),404
        return response(ok=True)

if __name__=='__main__':
    from dotenv import load_dotenv
    load_dotenv()
    cipher()
    with database_session(write_lock=True) as conn: init_schema(conn)
    print('SUCCESS: Workflow credential schema ready.')
