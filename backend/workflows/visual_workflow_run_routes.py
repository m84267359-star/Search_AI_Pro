import json
import logging

from uuid import uuid4

from flask import jsonify, request, send_file
from io import BytesIO
import re
from flask_login import login_required, current_user

from database.database_backend import (
    database_session, execute, fetch_one, fetch_all
)

from workflows.visual_workflow_routes import (
    details, now
)

from workflows.visual_workflow_engine import (
    validate_execution, execute_node
)

from workflows.workflow_documents import (
    FORMATS, generate_document, store_document
)

from workflows.workflow_approvals import KINDS, prepare, create_approval, deliver, automatic_delivery_allowed

from workflows.workflow_control import (
    STOP_REQUESTED, stop_requested, cancel_run, request_stop, retry_snapshot,
    deactivate_triggers
)

logger = logging.getLogger(__name__)


def safe_node_error(exc, kind):
    # Do not expose raw exception text, request URLs, or credentials.
    if kind == 'email':
        from workflows.workflow_approvals import DeliveryInputError
        if isinstance(exc, DeliveryInputError):
            return str(exc)
        return 'Email preparation failed. Check the connected Gmail account and node configuration.'
    if kind not in ('agent', 'search'):
        return 'Node execution failed.'
    provider = 'Gemini' if kind == 'agent' else 'Tavily'
    messages = {400:'Invalid request or model configuration',401:'Authentication failed',403:'Access denied',404:'Model or resource unavailable',429:'API quota or rate limit exceeded',500:'Provider server error',502:'Provider gateway error',503:'Provider temporarily unavailable',504:'Provider timed out'}
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        for attr in ('code','status_code'):
            try:
                code = int(getattr(exc, attr, None))
            except (ValueError, TypeError):
                continue
            if code in messages:
                return f'{provider}: {messages[code]} (HTTP {code}).'
        if isinstance(exc, TimeoutError):
            return f'{provider}: Request timed out.'
        if str(exc) in ('Gemini API key is not configured','No AI model currently available','No AI model completed the request','AI returned an empty response','Credential could not be decrypted.','Credential unavailable for this user and provider.','Invalid credential reference.'):
            return str(exc)
        exc = exc.__cause__ or exc.__context__
    return f'{provider} execution failed. Check provider configuration, model and API availability.'



from workflows.workflow_credentials import execute_with_credentials

def register_visual_workflow_run_routes(app, limiter, csrf_required):

    # NEXUS_NODE_TEST_V1
    @app.post("/api/visual-workflows/<wid>/nodes/<nid>/test")
    @login_required
    @csrf_required
    @limiter.limit("10 per minute")
    def visual_workflow_test_node(wid, nid):
        request.max_content_length = 64 * 1024
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="Invalid test input."), 400
        previous = body.get("previous", {})
        config = body.get("config")
        if not isinstance(previous, dict) or not isinstance(config, dict):
            return jsonify(error="Input and configuration must be objects."), 400
        try:
            if len(json.dumps(config, allow_nan=False).encode("utf-8")) > 16000:
                raise ValueError("Configuration too large.")
            json.dumps(previous, allow_nan=False)
        except (ValueError, TypeError, OverflowError):
            return jsonify(error="Invalid test data."), 400
        with database_session(read_only=True) as conn:
            workflow = details(conn, int(current_user.id), wid)
        if workflow is None:
            return jsonify(error="Workflow not found."), 404
        node = next((n for n in workflow["nodes"] if n["id"] == nid), None)
        if node is None:
            return jsonify(error="Save this node before testing."), 404
        if node["node_type"] not in ("trigger", "mcp", "end", "condition", "switch", "filter", "edit_fields", "json_parser", "sort", "agent", "search"):
            return jsonify(error="This node type is not executable yet."), 400
        if node["node_type"] == "end" and config.get("output_source") == "all":
            return jsonify(error="Run the full workflow for all outputs."), 400
        if node["node_type"] == "mcp" and config.get("tool") != "calculate":
            return jsonify(error="Only Calculator is enabled for node testing."), 400
        try:
            trigger = next((n for n in workflow["nodes"] if n["node_type"] == "trigger"), None)
            trigger_input = {"answer": trigger["config"].get("input", "")} if trigger else None
            output = execute_with_credentials({**node, "config": config}, previous, [], uid=int(current_user.id), trigger_input=trigger_input)
            json.dumps(output, allow_nan=False)
        except (ValueError, TypeError, KeyError, OverflowError):
            return jsonify(error="Check input fields and node parameters."), 400
        except Exception as exc:
            error = safe_node_error(exc, node['node_type'])
            logger.warning("Individual node test failed (%s): %s", type(exc).__name__, error)
            return jsonify(error=error), 500
        return jsonify(status="completed", output=output)

    # NEXUS_WORKFLOW_DOCUMENTS_V1
    @app.get("/api/visual-workflows/<wid>/documents/<docid>")
    @login_required
    @limiter.limit("30 per minute")
    def visual_workflow_download_document(wid, docid):
        if not re.fullmatch(r"[a-f0-9]{32}", docid):
            return jsonify(error="Document not found."), 404
        with database_session(read_only=True) as conn:
            row = fetch_one(conn, """
                SELECT d.filename, d.format, d.content
                FROM visual_workflow_documents d
                JOIN visual_workflow_runs r ON r.id=d.run_id
                JOIN visual_workflows w ON w.id=r.workflow_id
                WHERE d.id=:docid AND w.id=:wid AND w.user_id=:uid
            """, {"docid": docid, "wid": wid, "uid": int(current_user.id)})
        if row is None:
            return jsonify(error="Document not found."), 404
        response = send_file(BytesIO(bytes(row["content"])),
            mimetype=FORMATS[row["format"]], as_attachment=True,
            download_name=row["filename"], max_age=0)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.post("/api/visual-workflows/<wid>/run")
    @login_required
    @csrf_required
    @limiter.limit("5 per minute")
    def visual_workflow_run(wid):

        uid = int(current_user.id)
        run_id = uuid4().hex

        with database_session(write_lock=True) as conn:

            workflow = details(conn, uid, wid)

            if workflow is None:
                return jsonify(error="Workflow not found."), 404

            try:
                ordered = validate_execution(workflow)
            except (ValueError, TypeError, OverflowError, KeyError) as exc:
                return jsonify(error=str(exc)), 400

            running = fetch_one(conn, """
                SELECT id FROM visual_workflow_runs
                WHERE workflow_id=:wid AND status IN ('running','waiting_approval','queued')
            """, {"wid": wid})

            if running:
                return jsonify(error="Workflow is already running."), 409

            execute(conn, """
                INSERT INTO visual_workflow_runs (
                    id, workflow_id, status,
                    definition_snapshot, started_at
                )
                VALUES (
                    :id, :wid, 'queued',
                    :snapshot, :started
                )
            """, {
                "id": run_id,
                "wid": wid,
                "snapshot": json.dumps({**workflow,"_run_origin":"manual"}, allow_nan=False),
                "started": now()
            })


        return jsonify(run_id=run_id,status="queued",steps=[],result=None),202

    def continue_run(uid, wid, run_id, workflow, ordered):
        trigger_id = next(n["id"] for n in ordered if n["node_type"] == "trigger")

        # GRAPH_ROUTING_V2

        results = []
        outputs = {}
        active_edges = set()
        final_outputs = {}
        previous = {}
        failed = False

        incoming = {}
        outgoing = {}

        for edge in workflow["edges"]:
            incoming.setdefault(
                edge["target_node"], []
            ).append(edge)

            outgoing.setdefault(
                edge["source_node"], []
            ).append(edge)

        def edge_key(edge):
            return (edge["source_node"], edge["target_node"], edge.get("condition_value", ""))

        with database_session(read_only=True) as conn:
            prior = {r['node_id']:r for r in fetch_all(conn,
                'SELECT * FROM visual_workflow_step_runs WHERE run_id=:run', {'run':run_id})}

        for node in ordered:

            nid = node["id"]
            if nid in prior:
                step = prior[nid]
                status = step['status']
                if status not in ('completed','skipped','failed'):
                    raise RuntimeError('Invalid continuation state.')
                output = json.loads(step['output_data'] or '{}')
                results.append({'node_id':nid,'label':node['label'],'status':status,
                    'input':json.loads(step['input_data'] or '{}'),'output':output,'error':step['error']})
                if status == 'failed':
                    failed = True
                if status == 'completed':
                    outputs[nid]=output
                    if node['node_type']=='end':
                        final_outputs[nid]=output
                    for edge in outgoing.get(nid,[]):
                        if node['node_type'] in ('condition','switch') and edge['condition_value']!=output['branch']:
                            continue
                        active_edges.add(edge_key(edge))
                continue
            step_id = uuid4().hex
            started = now()
            error = None
            output = {}
            node_input = {}

            parents = incoming.get(nid, [])

            active_parents = sorted(
                (edge for edge in parents if edge_key(edge) in active_edges),
                key=lambda edge: edge["source_node"]
            )
            parent_ids = list(dict.fromkeys(e["source_node"] for e in active_parents))
            if node["node_type"] == "merge":
                node_input = [outputs[parent] for parent in parent_ids]
            elif parent_ids:
                node_input = outputs[parent_ids[0]]

            should_run = not failed and (
                node["node_type"] == "trigger" or bool(parent_ids)
            )

            with database_session(write_lock=True) as conn:
                if stop_requested(conn, run_id):
                    cancel_run(conn, run_id)
                    return jsonify(run_id=run_id,status='cancelled',steps=results,result=None)
                execute(conn,"""INSERT INTO visual_workflow_step_runs
                    (id,run_id,node_id,node_type,status,input_data,output_data,started_at)
                    VALUES(:id,:run,:node,:kind,'running',:input,:output,:stamp)""",
                    {'id':step_id,'run':run_id,'node':nid,'kind':node['node_type'],
                     'input':json.dumps(node_input,allow_nan=False),'output':'{}','stamp':started})
            if not should_run:
                status = "skipped"

            else:
                try:
                    if node["node_type"] in KINDS or node["node_type"] == "human_approval":
                        kind = node['node_type']
                        automatic = kind in KINDS and node['config'].get('delivery_mode') == 'automatic'
                        with database_session(write_lock=True) as conn:
                            if stop_requested(conn, run_id):
                                execute(conn,"UPDATE visual_workflow_step_runs SET status='cancelled',finished_at=:stamp WHERE id=:id",{'stamp':now(),'id':step_id})
                                cancel_run(conn, run_id)
                                return jsonify(run_id=run_id,status='cancelled',steps=results,result=None)
                            if kind == 'human_approval':
                                # Review preview is bounded. Full previous output remains in the step record.
                                payload = {'channel':'human_approval', 'message':node['config'].get('message','Review this step before continuing.'),
                                           'input_preview':json.dumps(node_input,ensure_ascii=False,allow_nan=False)[:16000]}
                            else:
                                payload = prepare(conn,uid,run_id,node,node_input)
                                if automatic:
                                    automatic_delivery_allowed(conn,uid,kind)
                                    payload['automatic']=True
                            approval = create_approval(conn,run_id,nid,payload)
                            if automatic:
                                # A durable sending record is committed BEFORE the provider call.
                                execute(conn,"UPDATE visual_workflow_approvals SET status='sending',updated_at=:stamp WHERE id=:id",{'id':approval['id'],'stamp':now()})
                            else:
                                execute(conn,"UPDATE visual_workflow_step_runs SET status='waiting_approval' WHERE id=:id",{'id':step_id})
                                execute(conn,"UPDATE visual_workflow_runs SET status='waiting_approval' WHERE id=:run",{'run':run_id})
                        if not automatic:
                            results.append({'node_id':nid,'label':node['label'],'status':'waiting_approval','input':node_input,'output':{},'error':None})
                            return jsonify(run_id=run_id,status='waiting_approval',steps=results,result=None,approval=approval)
                        try:
                            output = deliver(uid,run_id,payload)
                            encoded = json.dumps(output,allow_nan=False)
                            if len(encoded.encode('utf-8'))>262144:
                                raise RuntimeError('Delivery response too large.')
                            with database_session(write_lock=True) as conn:
                                execute(conn,"UPDATE visual_workflow_approvals SET status='sent',updated_at=:stamp WHERE id=:id AND status='sending'",{'id':approval['id'],'stamp':now()})
                                execute(conn,"UPDATE visual_workflow_step_runs SET status='completed',output_data=:output,finished_at=:stamp WHERE id=:id",{'id':step_id,'output':encoded,'stamp':now()})
                        except Exception:
                            # Never repeat an uncertain external side effect. Stop future automatic runs.
                            with database_session(write_lock=True) as conn:
                                execute(conn,"UPDATE visual_workflow_approvals SET status='unconfirmed',updated_at=:stamp WHERE id=:id AND status='sending'",{'id':approval['id'],'stamp':now()})
                                execute(conn,"UPDATE visual_workflow_step_runs SET status='failed',error='Delivery not confirmed',finished_at=:stamp WHERE id=:id",{'id':step_id,'stamp':now()})
                                execute(conn,"UPDATE visual_workflow_runs SET status='interrupted',error='Delivery not confirmed; verify destination before a new run.',finished_at=:stamp WHERE id=:run",{'run':run_id,'stamp':now()})
                                deactivate_triggers(conn,wid)
                            return jsonify(run_id=run_id,status='interrupted',steps=results,result=None,error='Delivery not confirmed. Check destination before any new run.')
                    elif node["node_type"] == "pdf":
                        document, blob = generate_document(node["config"], node_input, results)
                        with database_session(write_lock=True) as conn:
                            store_document(conn, uid, run_id, document, blob)
                        output = {"answer": document, "document": document}
                    else:
                        output = execute_with_credentials(
                            node, node_input, results, uid=uid, trigger_input=outputs.get(trigger_id)
                        )

                    if len(json.dumps(output, allow_nan=False).encode("utf-8")) > 262144:
                        raise ValueError("Node output exceeds 256 KiB.")

                    outputs[nid] = output
                    status = "completed"

                    if node["node_type"] == "end":
                        final_outputs[nid] = output

                    for edge in outgoing.get(nid, []):

                        if node["node_type"] in ("condition", "switch"):
                            if edge["condition_value"] != output["branch"]:
                                continue

                        active_edges.add(edge_key(edge))

                except Exception as exc:
                    status = "failed"
                    error = safe_node_error(exc, node['node_type'])
                    logger.warning("Workflow node failed (%s): %s", type(exc).__name__, error)
                    output = {}
                    failed = True

            with database_session(write_lock=True) as conn:

                execute(conn,"""UPDATE visual_workflow_step_runs
                    SET status=:status,output_data=:output,error=:error,finished_at=:finished
                    WHERE id=:id""",{'id':step_id,'status':status,
                    'output':json.dumps(output,allow_nan=False),'error':error,'finished':now()})

            results.append({
                "node_id": nid,
                "label": node["label"],
                "status": status,
                "input": node_input,
                "output": output,
                "error": error
            })

        if len(final_outputs) == 1:
            previous = next(iter(final_outputs.values()))
        elif final_outputs:
            previous = {"answer": final_outputs}

        status = "failed" if failed else "completed"

        with database_session(write_lock=True) as conn:
            if stop_requested(conn, run_id):
                cancel_run(conn, run_id)
                return jsonify(run_id=run_id,status='cancelled',steps=results,result=None)

            execute(conn, """
                UPDATE visual_workflow_runs
                SET status=:status,
                    result=:result,
                    error=:error,
                    finished_at=:finished
                WHERE id=:id
            """, {
                "status": status,
                "result": json.dumps(previous, allow_nan=False) if not failed else None,
                "error": "Workflow execution failed." if failed else None,
                "finished": now(),
                "id": run_id
            })

        return jsonify(
            run_id=run_id,
            status=status,
            steps=results,
            result=None if failed else previous
        )


    @app.get("/api/visual-workflows/<wid>/approval")
    @login_required
    @limiter.limit("30 per minute")
    def visual_workflow_pending_approval(wid):
        with database_session(read_only=True) as conn:
            row=fetch_one(conn,"""SELECT a.id,a.payload,a.run_id FROM visual_workflow_approvals a
                JOIN visual_workflow_runs r ON r.id=a.run_id JOIN visual_workflows w ON w.id=r.workflow_id
                WHERE w.id=:wid AND w.user_id=:uid AND a.status='pending' AND r.status='waiting_approval'""",
                {'wid':wid,'uid':int(current_user.id)})
        if not row:
            return jsonify(approval=None)
        return jsonify(run_id=row['run_id'],status='waiting_approval',steps=[],result=None,approval={'id':row['id'],**json.loads(row['payload'])})

    @app.post("/api/visual-workflows/<wid>/approvals/<aid>/decision")
    @login_required
    @csrf_required
    @limiter.limit("5 per minute")
    def visual_workflow_approval_decision(wid,aid):
        request.max_content_length=4096
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or body.get('decision') not in ('approve','reject'):
            return jsonify(error='Invalid approval decision.'),400
        uid=int(current_user.id)
        with database_session(write_lock=True) as conn:
            row=fetch_one(conn,"""SELECT a.*,r.definition_snapshot,r.status AS run_status
                FROM visual_workflow_approvals a JOIN visual_workflow_runs r ON r.id=a.run_id
                JOIN visual_workflows w ON w.id=r.workflow_id WHERE a.id=:aid AND w.id=:wid AND w.user_id=:uid""",
                {'aid':aid,'wid':wid,'uid':uid})
            if not row:
                return jsonify(error='Approval not found.'),404
            if row['status']!='pending' or row['run_status']!='waiting_approval':
                return jsonify(error='Approval already processed or unavailable.'),409
            run_id=row['run_id']; nid=row['node_id']
            workflow=json.loads(row['definition_snapshot'])
            if body['decision']=='reject':
                execute(conn,"UPDATE visual_workflow_approvals SET status='rejected',updated_at=:stamp WHERE id=:id",{'id':aid,'stamp':now()})
                execute(conn,"UPDATE visual_workflow_step_runs SET status='cancelled',finished_at=:stamp WHERE run_id=:run AND node_id=:node",{'run':run_id,'node':nid,'stamp':now()})
                execute(conn,"UPDATE visual_workflow_runs SET status='cancelled',finished_at=:stamp WHERE id=:run",{'run':run_id,'stamp':now()})
                return jsonify(run_id=run_id,status='cancelled',steps=[],result=None)
            ordered=validate_execution(workflow)
            approval_payload=json.loads(row['payload'])
            if approval_payload.get('channel')=='human_approval':
                node=next((n for n in ordered if n['id']==nid),None)
                step=fetch_one(conn,"SELECT input_data FROM visual_workflow_step_runs WHERE run_id=:run AND node_id=:node AND status='waiting_approval'",{'run':run_id,'node':nid})
                if not node or node['node_type']!='human_approval' or not step:
                    return jsonify(error='Approval state is invalid.'),409
                output=json.loads(step['input_data'] or '{}')
                if not isinstance(output,dict) or len(json.dumps(output,allow_nan=False).encode('utf-8'))>262144:
                    return jsonify(error='Approval input exceeds the output limit.'),400
                params={'run':run_id,'node':nid,'id':aid,'stamp':now(),'output':json.dumps(output,allow_nan=False)}
                execute(conn,"UPDATE visual_workflow_approvals SET status='sent',updated_at=:stamp WHERE id=:id AND status='pending'",params)
                execute(conn,"UPDATE visual_workflow_step_runs SET status='completed',output_data=:output,finished_at=:stamp WHERE run_id=:run AND node_id=:node AND status='waiting_approval'",params)
                execute(conn,"UPDATE visual_workflow_runs SET status='queued',error=NULL WHERE id=:run AND status='waiting_approval'",params)
                return jsonify(run_id=run_id,status='queued',steps=[],result=None),202
            execute(conn,"UPDATE visual_workflow_approvals SET status='sending',updated_at=:stamp WHERE id=:id",{'id':aid,'stamp':now()})
            execute(conn,"UPDATE visual_workflow_runs SET status='running' WHERE id=:run",{'run':run_id})
            execute(conn,"UPDATE visual_workflow_step_runs SET status='running' WHERE run_id=:run AND node_id=:node AND status='waiting_approval'",{'run':run_id,'node':nid})
        # Claim is committed before external delivery. Never retry automatically.
        try:
            output=deliver(uid,run_id,json.loads(row['payload']))
        except Exception:
            with database_session(write_lock=True) as conn:
                execute(conn,"UPDATE visual_workflow_approvals SET status='unconfirmed',updated_at=:stamp WHERE id=:id",{'id':aid,'stamp':now()})
                execute(conn,"UPDATE visual_workflow_step_runs SET status='failed',error='Delivery not confirmed',finished_at=:stamp WHERE run_id=:run AND node_id=:node",{'run':run_id,'node':nid,'stamp':now()})
                execute(conn,"UPDATE visual_workflow_runs SET status='interrupted',error='Delivery not confirmed; check destination before any new run.',finished_at=:stamp WHERE id=:run",{'run':run_id,'stamp':now()})
                deactivate_triggers(conn, wid)
            return jsonify(run_id=run_id,status='interrupted',steps=[],result=None,error='Delivery not confirmed. Check destination before any new run.')
        with database_session(write_lock=True) as conn:
            execute(conn,"UPDATE visual_workflow_approvals SET status='sent',updated_at=:stamp WHERE id=:id",{'id':aid,'stamp':now()})
            execute(conn,"UPDATE visual_workflow_step_runs SET status='completed',output_data=:output,finished_at=:stamp WHERE run_id=:run AND node_id=:node AND status='running'",{'run':run_id,'node':nid,'output':json.dumps(output,allow_nan=False),'stamp':now()})
            if stop_requested(conn,run_id):
                cancel_run(conn,run_id)
                return jsonify(run_id=run_id,status='cancelled',steps=[],result=None)
            execute(conn,"UPDATE visual_workflow_runs SET status='queued',error=NULL WHERE id=:run AND status='running'",{'run':run_id})
        return jsonify(run_id=run_id,status='queued',steps=[],result=None),202

    # NEXUS_RUN_CONTROL_V1
    @app.post('/api/visual-workflows/<wid>/runs/<rid>/stop')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def visual_workflow_stop(wid,rid):
        with database_session(write_lock=True) as conn:
            status,code=request_stop(conn,int(current_user.id),wid,rid)
        return jsonify(status=status) if code==200 else (jsonify(error=status),code)

    @app.post('/api/visual-workflows/<wid>/runs/<rid>/retry')
    @login_required
    @csrf_required
    @limiter.limit('5 per minute')
    def visual_workflow_retry(wid,rid):
        uid=int(current_user.id)
        with database_session(write_lock=True) as conn:
            row=fetch_one(conn,"""SELECT r.status,r.definition_snapshot FROM visual_workflow_runs r
                JOIN visual_workflows w ON w.id=r.workflow_id
                WHERE r.id=:rid AND w.id=:wid AND w.user_id=:uid""",{'rid':rid,'wid':wid,'uid':uid})
            if row is None: return jsonify(error='Run not found.'),404
            if fetch_one(conn,"SELECT id FROM visual_workflow_runs WHERE workflow_id=:wid AND status IN ('running','waiting_approval','queued')",{'wid':wid}):
                return jsonify(error='Workflow is already active.'),409
            try:
                workflow=retry_snapshot(row)
                ordered=validate_execution(workflow)
            except (ValueError,TypeError,KeyError,OverflowError) as exc:
                return jsonify(error=str(exc)),400
            run_id=uuid4().hex
            execute(conn,"""INSERT INTO visual_workflow_runs(id,workflow_id,status,definition_snapshot,started_at)
                VALUES(:id,:wid,'queued',:snapshot,:stamp)""",{'id':run_id,'wid':wid,'snapshot':json.dumps({**workflow,'_run_origin':'retry'},allow_nan=False),'stamp':now()})
        return jsonify(run_id=run_id,status='queued',steps=[],result=None),202

    # NEXUS_LIVE_MONITOR_V1
    @app.get('/api/visual-workflows/<wid>/monitor')
    @login_required
    @limiter.limit('30 per minute; 1200 per hour')
    def visual_workflow_monitor(wid):
        from workflows.workflow_monitor import monitor_snapshot
        with database_session(read_only=True) as conn:
            data=monitor_snapshot(conn,int(current_user.id),wid,request.args.get('run_id'))
        response=jsonify(data if data is not None else {'error':'Workflow or run not found.'})
        response.headers['Cache-Control']='private, no-store'
        return response, 200 if data is not None else 404

    # NEXUS_ASYNC_WORKFLOW_RESULT_V1
    @app.get('/api/visual-workflows/<wid>/runs/<rid>/result')
    @login_required
    @limiter.limit('30 per minute')
    def visual_workflow_async_result(wid,rid):
        from workflows.workflow_worker import result_snapshot
        with database_session(read_only=True) as conn:
            data=result_snapshot(conn,int(current_user.id),wid,rid)
        response=jsonify(data if data is not None else {'error':'Workflow or run not found.'})
        response.headers['Cache-Control']='private, no-store'
        return response,200 if data is not None else 404

    # NEXUS_EXECUTION_HISTORY_V1
    from workflows.workflow_history import list_runs, detail_run, step_detail, delete_run

    def history_response(data):
        response=jsonify(data if data is not None else {'error':'Workflow or execution not found.'})
        response.headers['Cache-Control']='private, no-store'
        return response, 200 if data is not None else 404

    @app.get('/api/visual-workflows/<wid>/runs')
    @login_required
    @limiter.limit('30 per minute')
    def visual_workflow_history(wid):
        try:
            with database_session(read_only=True) as conn:
                data=list_runs(conn,int(current_user.id),wid,request.args.get('status',''),int(request.args.get('page','1')))
        except ValueError:
            return jsonify(error='Invalid history filter.'),400
        return history_response(data)

    @app.get('/api/visual-workflows/<wid>/runs/<rid>')
    @login_required
    @limiter.limit('30 per minute')
    def visual_workflow_history_detail(wid,rid):
        with database_session(read_only=True) as conn:
            data=detail_run(conn,int(current_user.id),wid,rid)
        return history_response(data)

    @app.get('/api/visual-workflows/<wid>/runs/<rid>/steps/<sid>')
    @login_required
    @limiter.limit('30 per minute')
    def visual_workflow_history_step(wid,rid,sid):
        with database_session(read_only=True) as conn:
            data=step_detail(conn,int(current_user.id),wid,rid,sid)
        return history_response(data)

    @app.delete('/api/visual-workflows/<wid>/runs/<rid>')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def visual_workflow_history_delete(wid,rid):
        with database_session(write_lock=True) as conn:
            status,code=delete_run(conn,int(current_user.id),wid,rid)
        return jsonify(status=status) if code==200 else (jsonify(error=status),code)

    return continue_run
