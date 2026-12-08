"""Versioned, owner-scoped workflow template transfer."""
import json
import re
from workflows.visual_workflow_routes import BASE, validate, details, create_workflow
from database.database_backend import database_session

FORMAT='agentic-nexus-workflow'
MAX_BYTES=256*1024
FIELDS={
 'trigger': {'trigger_mode','timezone','minutes'},
 'agent': {'agent','model','prompt','input_source'},
 'search': {'query','limit'},
 'mcp': {'tool','input_source','arguments','mapping'},
 'condition': {'field','operator','value'}, 'filter': {'field','operator','value'},
 'pdf': {'format','title','content_source'},
 'email': {'subject','message','attachment'}, 'telegram': {'message'},
 'end': {'output_source'}, 'merge': set(), 'switch': {'rules'},
 'edit_fields': {'fields','remove_fields'}, 'json_parser': set(),
 'sort': {'field','direction'}, 'human_approval': {'message'},
}

def scrub(value):
    if isinstance(value,dict):
        return {k:scrub(v) for k,v in value.items()
                if not re.search(r'password|secret|token|apikey|credential|authorization|cookie|privatekey|bearer',re.sub(r'[^a-z0-9]','',k.lower()))}
    if isinstance(value,list): return [scrub(v) for v in value]
    return value

def portable(workflow):
    # Validate first; discard all DB metadata, unknown config and credential references.
    clean=validate(workflow)
    nodes=[]
    for node in clean['nodes']:
        config=json.loads(node['config'])
        kind=node['node_type']
        config=scrub({k:v for k,v in config.items() if k in FIELDS[kind]})
        if kind=='trigger': config['trigger_mode']='manual'
        if kind=='email': config['recipient']=''
        nodes.append({**node,'config':config})
    edges=[{k:e[k] for k in ('source_node','target_node','condition_value')} for e in clean['edges']]
    return {'name':clean['name'],'description':clean['description'],'nodes':nodes,'edges':edges}

def export_template(workflow):
    result={'format':FORMAT,'version':1,'workflow':portable(workflow)}
    if len(json.dumps(result,ensure_ascii=True).encode())>MAX_BYTES:
        raise ValueError('Workflow template exceeds 256 KiB.')
    return result

def import_template(body):
    if not isinstance(body,dict) or set(body)!={'format','version','workflow'} or body['format']!=FORMAT or type(body['version']) is not int or body['version']!=1:
        raise ValueError('Unsupported workflow template format or version.')
    return validate(portable(body['workflow']))

def register_transfer_routes(app,limiter,csrf_required):
    from flask import jsonify, request
    from flask_login import current_user, login_required
    @app.get(BASE+'/<wid>/export')
    @login_required
    @limiter.limit('10 per minute')
    def visual_workflow_export(wid):
        with database_session(read_only=True) as conn:
            workflow=details(conn,int(current_user.id),wid)
        if workflow is None: return jsonify(error='Workflow not found.'),404
        try: body=export_template(workflow)
        except (ValueError,TypeError,OverflowError,RecursionError): return jsonify(error='Workflow cannot be exported.'),400
        r=jsonify(body); r.headers['Cache-Control']='no-store'; return r
    @app.post(BASE+'/import')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def visual_workflow_import():
        request.max_content_length=MAX_BYTES
        try:
            raw=request.get_data(cache=True)
            if len(raw)>MAX_BYTES: return jsonify(error='Template exceeds 256 KiB.'),413
            data=import_template(request.get_json(silent=True))
            with database_session(write_lock=True) as conn:
                wid=create_workflow(conn,int(current_user.id),data)
            return jsonify(id=wid,status='draft'),201
        except (ValueError,TypeError,OverflowError,RecursionError):
            return jsonify(error='Invalid workflow template or workflow limit reached.'),400
