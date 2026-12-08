"""Owner-managed, authenticated, idempotent visual workflow webhooks."""
import hashlib
import hmac
import json
import re
import secrets
import logging
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from database.database_backend import database_session, execute, fetch_one

log=logging.getLogger(__name__)

def init_webhook_schema(conn):
    execute(conn,"""CREATE TABLE IF NOT EXISTS visual_workflow_webhooks (
        workflow_id TEXT PRIMARY KEY REFERENCES visual_workflows(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
        last_at TEXT
    )""")
    execute(conn,"""CREATE TABLE IF NOT EXISTS visual_workflow_webhook_requests (
        workflow_id TEXT NOT NULL REFERENCES visual_workflows(id) ON DELETE CASCADE,
        key_hash TEXT NOT NULL, body_hash TEXT NOT NULL,
        run_id TEXT NOT NULL REFERENCES visual_workflow_runs(id) ON DELETE CASCADE,
        PRIMARY KEY(workflow_id,key_hash)
    )""")

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def token_matches(stored, token):
    return isinstance(token,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{43}',token)) and hmac.compare_digest(stored,digest(token))

def validate_request(body,key):
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',key):
        raise ValueError('Provide a valid Idempotency-Key header.')
    if not isinstance(body,dict):
        raise ValueError('Webhook requires a JSON object.')
    try:
        encoded=json.dumps(body,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
    except (ValueError,TypeError,RecursionError,OverflowError):
        raise ValueError('Invalid JSON data.') from None
    if len(encoded.encode('utf-8'))>65536:
        raise ValueError('Webhook JSON exceeds 64 KiB.')
    return digest(key),digest(encoded)

def register_webhook_routes(app,limiter,csrf_required):
    from flask import jsonify,request
    from flask_login import login_required,current_user
    from workflows.visual_workflow_routes import details,now
    from workflows.visual_workflow_engine import validate_execution

    @app.get('/api/visual-workflows/<wid>/webhook')
    @login_required
    @limiter.limit('30 per minute')
    def visual_workflow_webhook_status(wid):
        with database_session(read_only=True) as conn:
            if details(conn,int(current_user.id),wid) is None:
                return jsonify(error='Workflow not found.'),404
            row=fetch_one(conn,'SELECT enabled,last_at FROM visual_workflow_webhooks WHERE workflow_id=:wid',{'wid':wid})
        return jsonify(enabled=bool(row and row['enabled']),last_at=row['last_at'] if row else None,path='/api/workflow-hooks/'+wid)

    @app.post('/api/visual-workflows/<wid>/webhook')
    @login_required
    @csrf_required
    @limiter.limit('5 per minute')
    def visual_workflow_webhook_manage(wid):
        request.max_content_length=4096
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or type(body.get('enabled')) is not bool:
            return jsonify(error='Invalid webhook request.'),400
        with database_session(write_lock=True) as conn:
            workflow=details(conn,int(current_user.id),wid)
            if workflow is None:
                return jsonify(error='Workflow not found.'),404
            if not body['enabled']:
                execute(conn,'UPDATE visual_workflow_webhooks SET enabled=0 WHERE workflow_id=:wid',{'wid':wid})
                # Do not deactivate a separate active schedule.
                execute(conn,"UPDATE visual_workflows SET status='draft' WHERE id=:wid AND NOT EXISTS (SELECT 1 FROM visual_workflow_schedules WHERE workflow_id=:wid AND enabled=1)",{'wid':wid})
                return jsonify(enabled=False)
            try:
                ordered=validate_execution(workflow)
                trigger=next(n for n in ordered if n['node_type']=='trigger')
                if trigger['config'].get('trigger_mode')!='webhook':
                    raise ValueError('Save a Webhook Trigger first.')
            except (ValueError,TypeError,KeyError,OverflowError) as exc:
                return jsonify(error=str(exc)),400
            token=secrets.token_urlsafe(32)
            execute(conn,"""INSERT INTO visual_workflow_webhooks(workflow_id,token_hash,enabled)
                VALUES(:wid,:hash,1) ON CONFLICT(workflow_id) DO UPDATE SET token_hash=excluded.token_hash,enabled=1""",{'wid':wid,'hash':digest(token)})
            execute(conn,'UPDATE visual_workflow_schedules SET enabled=0 WHERE workflow_id=:wid',{'wid':wid})
            execute(conn,"UPDATE visual_workflows SET status='active' WHERE id=:wid",{'wid':wid})
        response=jsonify(enabled=True,token=token,path='/api/workflow-hooks/'+wid)
        response.headers['Cache-Control']='no-store'
        return response

    @app.post('/api/workflow-hooks/<wid>')
    @limiter.limit('10 per minute')
    def visual_workflow_webhook_receive(wid):
        # This endpoint intentionally uses only bearer authentication, not session cookies.
        request.max_content_length=65536
        if not re.fullmatch(r'[a-f0-9]{32}',wid):
            return jsonify(error='Webhook unavailable.'),404
        auth=request.headers.get('Authorization','')
        token=auth[7:] if auth.startswith('Bearer ') else ''
        with database_session(read_only=True) as conn:
            hook=fetch_one(conn,'SELECT token_hash,enabled FROM visual_workflow_webhooks WHERE workflow_id=:wid',{'wid':wid})
        if not hook or not hook['enabled'] or not token_matches(hook['token_hash'],token):
            return jsonify(error='Webhook unavailable.'),404
        body=request.get_json(silent=True)
        try:
            key_hash,body_hash=validate_request(body,request.headers.get('Idempotency-Key',''))
        except ValueError as exc:
            return jsonify(error=str(exc)),400
        with database_session(write_lock=True) as conn:
            hook=fetch_one(conn,"""SELECT h.*,w.user_id FROM visual_workflow_webhooks h
                JOIN visual_workflows w ON w.id=h.workflow_id WHERE h.workflow_id=:wid""",{'wid':wid})
            # Recheck under write lock in case the owner revoked the token.
            if not hook or not hook['enabled'] or not token_matches(hook['token_hash'],token):
                return jsonify(error='Webhook unavailable.'),404
            prior=fetch_one(conn,"""SELECT q.body_hash,q.run_id,r.status FROM visual_workflow_webhook_requests q
                JOIN visual_workflow_runs r ON r.id=q.run_id WHERE q.workflow_id=:wid AND q.key_hash=:key""",{'wid':wid,'key':key_hash})
            if prior:
                if prior['body_hash']!=body_hash:
                    return jsonify(error='Idempotency key already used with different data.'),409
                return jsonify(run_id=prior['run_id'],status=prior['status'],duplicate=True)
            if fetch_one(conn,"SELECT id FROM visual_workflow_runs WHERE workflow_id=:wid AND status IN ('running','waiting_approval','queued')",{'wid':wid}):
                return jsonify(error='Workflow already running or waiting for approval.'),409
            current=datetime.now(timezone.utc)
            if hook['last_at'] and current-datetime.fromisoformat(hook['last_at'])<timedelta(seconds=60):
                return jsonify(error='Webhook cooldown: one new run per minute.'),429
            uid=int(hook['user_id'])
            workflow=details(conn,uid,wid)
            try:
                ordered=validate_execution(workflow)
                trigger=next(n for n in ordered if n['node_type']=='trigger')
                if trigger['config'].get('trigger_mode')!='webhook':
                    raise ValueError('Webhook trigger is not configured.')
                # Only the run snapshot is changed; saved graph stays untouched.
                trigger['config']['input']=body
            except (ValueError,TypeError,KeyError,OverflowError):
                return jsonify(error='Webhook configuration invalid.'),409
            run_id=uuid4().hex
            execute(conn,"""INSERT INTO visual_workflow_runs(id,workflow_id,status,definition_snapshot,started_at)
                VALUES(:id,:wid,'queued',:snapshot,:stamp)""",{'id':run_id,'wid':wid,'snapshot':json.dumps({**workflow,'_run_origin':'webhook'},allow_nan=False),'stamp':now()})
            execute(conn,"""INSERT INTO visual_workflow_webhook_requests(workflow_id,key_hash,body_hash,run_id)
                VALUES(:wid,:key,:body,:run)""",{'wid':wid,'key':key_hash,'body':body_hash,'run':run_id})
            execute(conn,'UPDATE visual_workflow_webhooks SET last_at=:stamp WHERE workflow_id=:wid',{'stamp':current.isoformat(),'wid':wid})
        return jsonify(run_id=run_id,status='queued',duplicate=False),202

if __name__=='__main__':
    from dotenv import load_dotenv
    load_dotenv()
    with database_session(write_lock=True) as conn:
        init_webhook_schema(conn)
    print('SUCCESS: Workflow webhook schema ready.')
