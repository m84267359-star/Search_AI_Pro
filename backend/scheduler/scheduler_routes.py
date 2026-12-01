import json
from datetime import datetime, timezone
from contextlib import closing
from flask import request, jsonify
from flask_login import login_required, current_user
from .task_storage import connect, list_tasks, list_runs
from .scheduler_engine import build_trigger, SchedulerEngine
from .task_executor import execute_task, AGENTS, TOOLS, STATS
from workflows.mcp_executor import validate_tool

def now(): return datetime.now(timezone.utc).isoformat()

def validate(d):
    name, prompt = d.get('name'), d.get('prompt','')
    kind, target = d.get('task_kind','agent'), d.get('target','coding')
    schedule, config, zone = d.get('schedule_type'), d.get('schedule_config'), d.get('timezone','Asia/Kolkata')
    args = d.get('arguments',{})
    if not isinstance(name,str) or not 1 <= len(name.strip()) <= 120 or not isinstance(prompt,str) or len(prompt)>8000: raise ValueError()
    if not isinstance(target,str) or not isinstance(args,dict) or len(json.dumps(args))>4000: raise ValueError()
    if kind=='agent':
        if target not in AGENTS or not prompt.strip() or args: raise ValueError()
    elif kind=='mcp':
        if target not in TOOLS: raise ValueError()
        if target in STATS:
            if args: raise ValueError()
        else: validate_tool(target,args)
    else: raise ValueError()
    if not isinstance(zone,str) or len(zone)>80: raise ValueError()
    trigger=build_trigger(schedule,config,zone)
    if schedule=='once' and trigger.run_date <= datetime.now(timezone.utc): raise ValueError()
    return (name.strip(),prompt,schedule,json.dumps(config),zone,kind,target,json.dumps(args))

def register_scheduler_routes(app, limiter, csrf_required):
    engine=SchedulerEngine(execute_task)
    def owner(): return int(current_user.id)
    def error(message,code=400): return jsonify(error=message),code
    def owned(c,uid,tid): return c.execute('SELECT * FROM scheduled_tasks WHERE user_id=:p0 AND id=:p1', dict(zip(('p0', 'p1'), (uid, tid), strict=True))).fetchone()
    def running(c,tid): return c.execute("SELECT 1 FROM scheduled_task_runs WHERE task_id=:p0 AND status='running'", dict(zip(('p0',), (tid,), strict=True))).fetchone()
    def ready(): return engine.scheduler.running
    @app.get('/api/scheduler/tasks')
    @login_required
    def scheduler_tasks():
        tasks=list_tasks(owner())
        with closing(connect()) as c:
            for task in tasks:
                job=engine.scheduler.get_job(str(task['id'])) if ready() else None
                next_run=getattr(job,'next_run_time',None)
                task['next_run']=next_run.isoformat() if next_run else None
                last=c.execute('SELECT status FROM scheduled_task_runs WHERE task_id=:p0 ORDER BY id DESC LIMIT 1', dict(zip(('p0',), (task['id'],), strict=True))).fetchone()
                task['last_status']=last['status'] if last else None
        return jsonify(tasks=tasks,running=ready())
    @app.post('/api/scheduler/tasks')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def scheduler_create():
        d=request.get_json(silent=True)
        try:
            if not isinstance(d,dict): raise ValueError()
            values=validate(d)
        except (ValueError,TypeError,KeyError,OverflowError): return error('Invalid task configuration')
        with closing(connect()) as c,c:
            c.begin_write()
            if c.execute('SELECT count(*) FROM scheduled_tasks WHERE user_id=:p0', dict(zip(('p0',), (owner(),), strict=True))).fetchone()[0]>=10: return error('Maximum 10 tasks',409)
            tid=c.execute('INSERT INTO scheduled_tasks(user_id,name,prompt,schedule_type,schedule_config,timezone,task_kind,target,arguments,created_at,updated_at) VALUES (:p0,:p1,:p2,:p3,:p4,:p5,:p6,:p7,:p8,:p9,:p10) RETURNING id', dict(zip(('p0', 'p1', 'p2', 'p3', 'p4', 'p5', 'p6', 'p7', 'p8', 'p9', 'p10'), (owner(), *values, now(), now()), strict=True))).lastrowid
        return jsonify(id=tid,enabled=False),201
    @app.patch('/api/scheduler/tasks/<int:tid>')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def scheduler_update(tid):
        d=request.get_json(silent=True)
        if not isinstance(d,dict): return error('Invalid request')
        uid=owner()
        with engine.lock, closing(connect()) as c:
            with c:
                c.begin_write(); row=owned(c,uid,tid)
                if row is None: return error('Task not found',404)
                if running(c,tid): return error('Task running',409)
                base=dict(row)
                for key in ('schedule_config','arguments'): base[key]=json.loads(base[key])
                try: values=validate({**base,**d})
                except (ValueError,TypeError,KeyError,OverflowError): return error('Invalid task configuration')
                c.execute('UPDATE scheduled_tasks SET name=:p0,prompt=:p1,schedule_type=:p2,schedule_config=:p3,timezone=:p4,task_kind=:p5,target=:p6,arguments=:p7,updated_at=:p8 WHERE id=:p9 AND user_id=:p10', dict(zip(('p0', 'p1', 'p2', 'p3', 'p4', 'p5', 'p6', 'p7', 'p8', 'p9', 'p10'), (*values, now(), tid, uid), strict=True)))
            if ready(): engine.sync(uid,tid)
        return jsonify(ok=True)
    @app.delete('/api/scheduler/tasks/<int:tid>')
    @login_required
    @csrf_required
    def scheduler_delete(tid):
        uid=owner()
        with engine.lock,closing(connect()) as c:
            with c:
                c.begin_write()
                if not owned(c,uid,tid): return error('Task not found',404)
                if running(c,tid): return error('Task running',409)
                c.execute('DELETE FROM scheduled_tasks WHERE id=:p0 AND user_id=:p1', dict(zip(('p0', 'p1'), (tid, uid), strict=True)))
            if ready(): engine.sync(uid,tid)
        return jsonify(ok=True)
    @app.post('/api/scheduler/tasks/<int:tid>/<action>')
    @login_required
    @csrf_required
    @limiter.limit('5 per minute')
    def scheduler_action(tid,action):
        if action not in ('pause','resume','run'): return error('Unknown action',404)
        if not ready(): return error('Scheduler not running',503)
        uid=owner()
        with engine.lock,closing(connect()) as c:
            with c:
                c.begin_write(); row=owned(c,uid,tid)
                if row is None: return error('Task not found',404)
                if running(c,tid): return error('Task running',409)
                if action=='run':
                    if not row['enabled']: return error('Resume task before running',409)
                    if row['schedule_type']=='once': return error('Run Now is available for recurring tasks only',409)
                else:
                    if action=='resume':
                        try:
                            d=dict(row); d['schedule_config']=json.loads(d['schedule_config']); d['arguments']=json.loads(d['arguments']); validate(d)
                        except (ValueError,TypeError,KeyError,OverflowError): return error('Invalid or expired schedule')
                    c.execute('UPDATE scheduled_tasks SET enabled=:p0,updated_at=:p1 WHERE id=:p2 AND user_id=:p3', dict(zip(('p0', 'p1', 'p2', 'p3'), (int(action == 'resume'), now(), tid, uid), strict=True)))
            if action=='run':
                job_id='manual-'+str(tid)
                if engine.scheduler.get_job(job_id): return error('Run already queued',409)
                engine.scheduler.add_job(engine._run,'date',id=job_id,args=[uid,tid])
            else: engine.sync(uid,tid)
        return jsonify(ok=True),202 if action=='run' else 200
    @app.get('/api/scheduler/tasks/<int:tid>/history')
    @login_required
    def scheduler_history(tid):
        with closing(connect()) as c:
            if not owned(c,owner(),tid): return error('Task not found',404)
        return jsonify(runs=list_runs(owner(),tid))
    return engine
