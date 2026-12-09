"""Local-development-only Docker runner. Never execute user code on host."""
import json
import hashlib
import re
import os
import subprocess
import threading
import queue
import time
import uuid

from flask import request
from flask_login import current_user, login_required

IMAGE = 'python:3.12-slim'
TIMEOUT = 30
MANIFEST = 'nexus-dependencies.txt'
ALLOWED = {'flask','requests','pytest','numpy','pandas','fastapi','uvicorn','pydantic','python-dotenv','sqlalchemy','httpx','beautifulsoup4','jinja2','click','rich'}

def parse_dependencies(text):
    if not isinstance(text,str) or len(text)>10000: raise ValueError("Invalid dependency list.")
    result = {}
    for line in text.splitlines():
        line = line.split('#',1)[0].strip()
        if not line: continue
        m = re.fullmatch(r'([a-zA-Z0-9_-]+)(==[0-9][a-zA-Z0-9.]*|)',line)
        if not m: raise ValueError('Only package names and exact == versions are supported: '+line[:100])
        name = m[1].lower().replace('_','-')
        if name not in ALLOWED: raise ValueError('Package not supported: '+name)
        if name in result: raise ValueError('Duplicate dependency: '+name)
        result[name] = name + m[2]
    return sorted(result.values())

def dependency_volume(uid,pid,deps):
    if not re.fullmatch(r'[a-f0-9]{32}',pid): raise ValueError('Invalid project identifier.')
    digest=hashlib.sha256(('python312-v1\n'+'\n'.join(deps)).encode()).hexdigest()[:24]
    return f'nexus-deps-{uid}-{pid}-{digest}'

def deps_enabled():
    return os.getenv('NEXUS_LOCAL_DEPENDENCIES','').lower()=='true'

OUTPUT_LIMIT = 65536
MAX_RUNNING = 2
JOBS = {}
LOCK = threading.Lock()
TERMINAL = {'completed', 'failed', 'stopped', 'timed_out', 'output_limit'}

BOOTSTRAP = r"""
import json
import pathlib
import sys
import os

header = bytearray()

while True:
    chunk = os.read(0, 1)

    if not chunk:
        raise RuntimeError("Missing project payload")

    if chunk == b"\n":
        break

    header.extend(chunk)

    if len(header) > 8000000:
        raise RuntimeError("Project payload too large")

payload = json.loads(header.decode("utf-8"))

root = pathlib.Path("/tmp/nexus-project")
root.mkdir()

for name, content in payload["files"].items():
    target = root.joinpath(*name.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

os.chdir(root)
if payload.get("dependencies"):
    if not pathlib.Path('/deps/ready').is_file():
        raise SystemExit('Dependencies are not installed. Run pip install -r nexus-dependencies.txt first.')
    os.environ['PYTHONPATH']='/deps/site'
# NEXUS_VISUAL_DEBUGGER_V1
if payload.get('kind') == 'debug':
    import pdb, traceback
    entry = str(root / payload['entry'])
    class NexusPdb(pdb.Pdb):
        def interaction(self, frame, tb):
            if frame is not None:
                def location(f):
                    filename=f.f_code.co_filename
                    return {'file':filename[len(str(root))+1:] if filename.startswith(str(root)+'/') else filename[:250], 'line':f.f_lineno,'function':f.f_code.co_name[:100]}
                def show(v):
                    if type(v) is str: return repr(v[:200])
                    if type(v) in (int,float,bool,type(None)):
                        try: return repr(v)[:200]
                        except Exception: return '<value too large>'
                    if type(v) in (list,tuple,dict,set,frozenset): return '<'+type(v).__name__+' length '+str(len(v))+'>'
                    return '<object>'
                values={k[:100]:show(v) for k,v in list(frame.f_locals.items())[:60] if isinstance(k,str) and not k.startswith('__')}
                stack=[]; f=frame
                while f is not None and len(stack)<30:
                    stack.append(location(f)); f=f.f_back
                print('\n@@NEXUS_DEBUG@@'+json.dumps({'location':location(frame),'variables':values,'stack':stack},ensure_ascii=True),flush=True)
            super().interaction(frame,tb)
    debugger=NexusPdb(readrc=False)
    for point in payload.get('breakpoints',[]):
        err=debugger.set_break(str(root/point['file']),point['line'])
        if err: print('Breakpoint: '+str(err),flush=True)
    sys.path.insert(0,str(pathlib.Path(entry).parent))
    if payload.get('dependencies'): sys.path.append('/deps/site')
    sys.argv=[entry]
    scope={'__name__':'__main__','__file__':entry,'__package__':None,'__builtins__':__builtins__}
    try:
        debugger.run(compile(pathlib.Path(entry).read_bytes(),entry,'exec'),scope,scope)
    except Exception:
        traceback.print_exc(); raise SystemExit(1)
    raise SystemExit(0)
if payload.get('kind') == 'version':
    os.execv(sys.executable,[sys.executable,'--version'])
if payload.get('kind') == 'list':
    os.execv(sys.executable,[sys.executable,'-m','pip','--disable-pip-version-check','list','--path','/deps/site'])
if payload.get('kind') == 'test':
    os.execv(sys.executable,[sys.executable,'-B','-u','-m','pytest','-p','no:cacheprovider','-o','python_files=test_*.py *_test.py tests.py'])
if payload.get('kind') in ('flask','fastapi'):
    module=payload['entry'][:-3].replace('/','.')+':app'
    args=([sys.executable,'-B','-u','-m','flask','--app',module,'run','--host','127.0.0.1','--port','8765','--no-reload','--no-debugger'] if payload['kind']=='flask' else [sys.executable,'-B','-u','-m','uvicorn',module,'--host','127.0.0.1','--port','8765'])
    os.execv(sys.executable,args)
os.execv(
    sys.executable,
    [
        sys.executable,
        "-B",
        "-u",
        payload["entry"]
    ]
)
"""

SERVER_FETCH = "import http.client, json, sys\npath, method, body = sys.argv[1:4]\nc=http.client.HTTPConnection('127.0.0.1',8765,timeout=3)\ntry:\n    headers={'Accept-Encoding':'identity'}\n    if method=='POST': headers['Content-Type']='application/x-www-form-urlencoded'\n    c.request(method,path,body=body.encode('utf-8') if method=='POST' else None,headers=headers)\n    r=c.getresponse()\n    data=r.read(262145)\n    if len(data)>262144: raise ValueError('Response exceeds 256 KB.')\n    print(json.dumps({'status':r.status,'type':r.getheader('Content-Type','text/plain')[:200],'body':data.decode('utf-8','replace'),'location':r.getheader('Location','')[:1000]}))\nfinally:\n    c.close()\n"

# NEXUS_DOCKER_SECURITY_V1
def enabled():
    return (os.getenv('NEXUS_PRODUCTION', '').lower() != 'true'
            and os.getenv('NEXUS_LOCAL_CODE_RUNNER', '').lower() == 'true')


def docker_args(name):
    return [
        'docker', 'create', '--name', name,
        '--label', 'com.agentic-nexus.code-runner=true',
        '--pull=never', '--network=none', '--read-only',
        '--cap-drop=ALL',
        '--security-opt=no-new-privileges:true',
        '--user=65534:65534',
        '--memory=128m', '--memory-swap=128m',
        '--cpus=0.5', '--pids-limit=32',
        '--ulimit=nofile=64:64',
        '--ulimit=fsize=8388608:8388608',
        '--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777',
        '--log-driver=none', '--init',
        '-i', IMAGE,
        'timeout', '--signal=KILL', '25s',
        'python', '-I', '-B', '-u', '-c', BOOTSTRAP
    ]


INSTALL_BOOTSTRAP = r"""
import pathlib, subprocess, sys, shutil
root=pathlib.Path('/deps')
ready=root/'ready'
if ready.exists():
    print('Dependency environment already installed.',flush=True)
    raise SystemExit(0)
site=root/'site'
if site.exists(): shutil.rmtree(site)
site.mkdir()
subprocess.run([sys.executable,'-I','-m','pip','--isolated','--disable-pip-version-check','--no-cache-dir','install','--only-binary=:all:','--index-url','https://pypi.org/simple','--target',str(site),*sys.argv[1:]],check=True)
ready.write_text('ok')
"""


# NEXUS_NODE_RUNTIME_V1
NODE_IMAGE='node:22-bookworm-slim'
# NEXUS_REACT_VITE_V1
NODE_KINDS={'node','node_version','npm_version','npm_install','npm_list','node_test','vite','vite_build','express'}
NODE_ALLOWED={'express','react','react-dom','vite','@vitejs/plugin-react','axios','typescript','vitest','lodash','zod','dotenv','cors'}

def node_deps(raw):
    if not isinstance(raw,str) or len(raw)>50000: raise ValueError('Invalid package.json.')
    obj=json.loads(raw or '{}')
    if not isinstance(obj,dict): raise ValueError('Invalid package.json.')
    result={}
    for key in ('dependencies','devDependencies'):
        group=obj.get(key,{})
        if not isinstance(group,dict): raise ValueError('Invalid '+key)
        for name,version in group.items():
            if name not in NODE_ALLOWED or not isinstance(version,str) or not re.fullmatch(r'\*|[~^]?[0-9]+(?:\.[0-9]+){0,2}',version):
                raise ValueError('Unsupported npm dependency or version: '+str(name)[:100])
            if name in result and result[name]!=version: raise ValueError('Conflicting npm dependency: '+name)
            result[name]=version
    return [name+'@'+version for name,version in sorted(result.items())]

def node_volume(uid,pid,deps):
    if not re.fullmatch(r'[a-f0-9]{32}',pid): raise ValueError('Invalid project identifier.')
    digest=hashlib.sha256(('node22-v1\n'+'\n'.join(deps)).encode()).hexdigest()[:24]
    return f'nexus-node-{uid}-{pid}-{digest}'

NODE_BOOTSTRAP=r"""
const fs=require('node:fs'), path=require('node:path'), cp=require('node:child_process');
const chunks=[]; const b=Buffer.alloc(1);
while(true){if(!fs.readSync(0,b,0,1,null))throw Error('Missing payload');if(b[0]===10)break;chunks.push(b[0]);if(chunks.length>8000000)throw Error('Payload too large');}
const p=JSON.parse(Buffer.from(chunks).toString('utf8'));
const root='/tmp/nexus-project';fs.mkdirSync(root);
for(const [name,body] of Object.entries(p.files)){const target=path.join(root,name);fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,body);}
process.chdir(root);
if(p.dependencies){if(!fs.existsSync('/deps/ready'))throw Error('Dependencies not installed. Run npm install first.');fs.symlinkSync('/deps/node_modules',root+'/node_modules','dir');}
let command='node', args=[];
if(p.kind==='node_version')args=['--version'];
else if(p.kind==='npm_version'){command='npm';args=['--version'];}
else if(p.kind==='npm_list'){if(!p.dependencies){console.log('No managed npm packages.');process.exit(0);}command='npm';args=['--prefix','/deps','ls','--depth=0'];}
else if(p.kind==='node_test')args=['--test'];

else if(p.kind==='vite'||p.kind==='vite_build'){
 (async()=>{
 const {pathToFileURL}=require('node:url');
 const vite=await import(pathToFileURL('/deps/node_modules/vite/dist/node/index.js').href);
 await vite.build({root,configFile:false,base:'./',publicDir:false,esbuild:{jsx:'automatic'},build:{outDir:'dist',emptyOutDir:true,assetsInlineLimit:1000000,cssCodeSplit:false,rollupOptions:{output:{inlineDynamicImports:true}}}});
 const dir=path.join(root,'dist');const html=fs.readFileSync(path.join(dir,'index.html'),'utf8');
 const assets={}; const ad=path.join(dir,'assets');
 if(fs.existsSync(ad))for(const name of fs.readdirSync(ad)){if(!/^[A-Za-z0-9_.-]+\.(js|css)$/.test(name))continue;assets['assets/'+name]=fs.readFileSync(path.join(ad,name),'utf8');}
 const artifact=JSON.stringify({html,assets});if(Buffer.byteLength(artifact)>1500000)throw Error('Compiled preview exceeds 1.5 MB.');
 if(p.kind==='vite_build'){console.log('Build completed. Output is temporary; use Web Server to preview.');return;}
 require('node:http').createServer((req,res)=>{if(req.url!=='/'){res.writeHead(404);return res.end('Use / for React preview.');}res.setHeader('Content-Type','application/vnd.nexus.vite+json');res.end(artifact);}).listen(8765,'127.0.0.1',()=>console.log('React build preview ready.'));
 })().catch(e=>{console.error(e);process.exitCode=1;});
}else if(p.kind==='express'){
 const result=cp.spawnSync('node',[path.join(root,p.entry)],{stdio:'inherit',env:{...process.env,PORT:'8765',HOST:'127.0.0.1',HOME:'/tmp'}});if(result.error)throw result.error;process.exit(result.status===null?1:result.status);
}
else args=[path.join(root,p.entry)];
if(!['vite','vite_build','express'].includes(p.kind)){
const result=cp.spawnSync(command,args,{stdio:'inherit',env:{...process.env,HOME:'/tmp',npm_config_cache:'/tmp/npm-cache'}});
if(result.error)throw result.error;process.exit(result.status===null?1:result.status);
}
"""
NODE_INSTALL=r"""
const fs=require('node:fs'),cp=require('node:child_process');
if(fs.existsSync('/deps/ready')){console.log('Dependency environment already installed.');process.exit(0);}
fs.rmSync('/deps/node_modules',{recursive:true,force:true});fs.rmSync('/deps/package-lock.json',{force:true});
const deps={};for(const spec of process.argv.slice(1)){const i=spec.lastIndexOf('@');deps[spec.slice(0,i)]=spec.slice(i+1);}
fs.writeFileSync('/deps/package.json',JSON.stringify({name:'nexus-managed',version:'1.0.0',private:true,dependencies:deps}));
const r=cp.spawnSync('npm',['--prefix','/deps','install','--ignore-scripts','--no-audit','--no-fund','--registry=https://registry.npmjs.org/','--cache=/tmp/npm-cache'],{stdio:'inherit',env:{...process.env,HOME:'/tmp'}});
if(r.error)throw r.error;if(r.status!==0)process.exit(r.status||1);fs.writeFileSync('/deps/ready','ok');
"""

def node_args(name,job):
    install=job['kind']=='npm_install'
    args=['docker','create','--name',name,'--label','com.agentic-nexus.code-runner=true','--pull=never','--network='+('bridge' if install else 'none'),'--read-only','--cap-drop=ALL','--security-opt=no-new-privileges:true','--user='+('0:0' if install else '65534:65534'),'--memory=512m','--memory-swap=512m','--cpus=1','--pids-limit=64','--ulimit=nofile=128:128','--ulimit=fsize=134217728:134217728','--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777','--log-driver=none','--init']
    if job.get('volume'): args+=['--mount','type=volume,source='+job['volume']+',target=/deps'+('' if install else ',readonly')]
    if not install: args+=['-i']
    return args+[NODE_IMAGE,'timeout','--signal=KILL','110s' if install else '175s' if job['kind'] in ('vite','express') else '55s' if job['kind']=='vite_build' else '25s','node','-e',NODE_INSTALL if install else NODE_BOOTSTRAP]+(job['dependencies'] if install else [])


def job_args(name,job):
    if job.get("kind") in NODE_KINDS: return node_args(name,job)
    args=docker_args(name)
    deps=job.get('dependencies',[])
    if job.get('kind')=='install':
        return ['docker','create','--name',name,'--label','com.agentic-nexus.code-runner=true',
                '--pull=never','--network=bridge','--read-only','--cap-drop=ALL',
                '--security-opt=no-new-privileges:true','--user=0:0','--memory=512m','--memory-swap=512m','--cpus=1','--pids-limit=64',
                '--ulimit=nofile=128:128','--ulimit=fsize=268435456:268435456',
                '--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777','--log-driver=none','--init',
                '--mount','type=volume,source='+job['volume']+',target=/deps',
                IMAGE,'timeout','--signal=KILL','110s','python','-I','-B','-u','-c',INSTALL_BOOTSTRAP,*deps]
    if deps:
        idx=args.index(IMAGE)
        args[idx:idx]=['--mount','type=volume,source='+job['volume']+',target=/deps,readonly']
        args[args.index('--memory=128m')]='--memory=384m'
        args[args.index('--memory-swap=128m')]='--memory-swap=384m'
    if job.get('kind') in ('flask','fastapi','debug'):
        args[args.index('25s')]='175s'
    return args

def cleanup(name):
    try:
        subprocess.run(
            ['docker', 'rm', '-f', name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def worker(job, payload):
    name = 'nexus-code-' + job['id']
    proc = None
    reader = None
    writer = None
    state = 'failed'
    message = ''
    code = None
    deadline = time.monotonic() + (120 if job.get('kind') in ('install','npm_install') else 180 if job.get('kind') in ('flask','fastapi','vite','express','debug') else 60 if job.get('kind')=='vite_build' else TIMEOUT)

    try:
        if job['stop'].is_set():
            state = 'stopped'
            return

        subprocess.run(
            job_args(name,job),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=True
        )

        if job['stop'].is_set():
            state = 'stopped'
            return

        proc = subprocess.Popen(
            ['docker', 'start', '-a' if job.get('kind') in ('install','npm_install') else '-ai', name],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT
        )

        with LOCK:
            job['proc'] = proc

        overflow = threading.Event()

        def read_output():
            try:
                while True:
                    chunk = proc.stdout.read1(4096)
                    if not chunk:
                        break
                    with LOCK:
                        remaining = OUTPUT_LIMIT - len(job['output'])
                        job['output'].extend(chunk[:remaining])
                    if len(chunk) > remaining:
                        overflow.set()
                        break
            except (OSError, ValueError):
                pass

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()

        def write_input():
            try:
                proc.stdin.write(payload + b'\n')
                proc.stdin.flush()
                with LOCK:
                    job['input_ready'] = True
                while not job['stop'].is_set() and proc.poll() is None:
                    try:
                        raw = job['input_queue'].get(timeout=0.2)
                    except queue.Empty:
                        continue
                    proc.stdin.write(raw)
                    proc.stdin.flush()
            except (OSError, ValueError):
                pass
            finally:
                with LOCK:
                    job['input_ready'] = False
        if job.get('kind') not in ('install','npm_install'):
            writer = threading.Thread(target=write_input, daemon=True)
            writer.start()
        else:
            proc.stdin.close()

        while True:
            if job['stop'].is_set():
                state = 'stopped'
                break
            if overflow.is_set():
                state = 'output_limit'
                break
            if time.monotonic() >= deadline:
                state = 'timed_out'
                break
            if proc.poll() is not None:
                reader.join(timeout=1)
                code = proc.returncode
                state = 'output_limit' if overflow.is_set() else ('completed' if code == 0 else 'failed')
                break
            time.sleep(0.1)

    except (OSError, subprocess.SubprocessError):
        message = 'Docker runner failed. Check Docker Desktop, Linux containers and the local Python image.'
    finally:
        cleanup(name)
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        if writer:
            job['stop'].set()
            writer.join(timeout=1)
        if reader:
            reader.join(timeout=1)
        with LOCK:
            job['proc'] = None
            job.update(status=state, exit_code=code, message=message, finished=time.monotonic())


def register_runner(app, csrf_required, limiter, owned, validate_files, private):
    def error(msg, status):
        return private({'error': msg}, status)

    @app.post('/api/code-studio/projects/<pid>/run')
    @login_required
    @csrf_required
    @limiter.limit('12 per minute')
    def studio_run(pid):
        if not enabled():
            return error('Local code runner is disabled. Enable it explicitly for local development.', 503)
        if not re.fullmatch(r'[a-f0-9]{32}', pid) or not owned(pid):
            return error('Project not found.', 404)

        data = request.get_json(silent=True)
        try:
            if not isinstance(data, dict):
                raise ValueError('Invalid request.')
            files = validate_files(data.get('files'))
            entry = data.get('entry')
            stdin = data.get('stdin', '')
            kind=data.get('kind','run')
            if not isinstance(kind,str): raise ValueError('Invalid command kind.')
            if kind not in ('run','install','list','test','version','flask','fastapi','debug') and kind not in NODE_KINDS: raise ValueError('Unsupported terminal command.')
            if kind in ('run','debug') and (not isinstance(entry,str) or entry not in files or not entry.endswith('.py')):
                raise ValueError('Select a Python (.py) file first.')
            breakpoint_line=None
            breakpoints=[]
            if kind=='debug':
                if os.getenv('NEXUS_LOCAL_DEBUGGER','').lower()!='true': raise ValueError('Local debugger is disabled.')
                breakpoints=data.get('breakpoints',[])
                if not isinstance(breakpoints,list) or len(breakpoints)>50: raise ValueError('Maximum 50 breakpoints.')
                for point in breakpoints:
                    if not isinstance(point,dict): raise ValueError('Invalid breakpoint.')
                    f=point.get('file'); line=point.get('line')
                    if not isinstance(f,str) or f not in files or not f.endswith('.py') or type(line) is not int or not 1<=line<=len(files[f].splitlines()): raise ValueError('Invalid breakpoint location.')
                breakpoint_line=data.get('breakpoint')
                if breakpoint_line is not None and (type(breakpoint_line) is not int or not 1<=breakpoint_line<=len(files[entry].splitlines())): raise ValueError('Invalid breakpoint line.')
            if kind=='debug' and breakpoint_line and not breakpoints: breakpoints=[{'file':entry,'line':breakpoint_line}]
            if kind in NODE_KINDS:
                if os.getenv('NEXUS_LOCAL_NODE_RUNNER','').lower()!='true': raise ValueError('Enable NEXUS_LOCAL_NODE_RUNNER for local use.')
                if kind=='node' and (not isinstance(entry,str) or entry not in files or not entry.endswith(('.js','.mjs','.cjs'))): raise ValueError('Select an existing JavaScript file.')
                deps=node_deps(data.get('dependencies','') if kind=='npm_install' else files.get('package.json','')) if kind not in ('node_version','npm_version') else []
                if kind=='npm_install' and not deps: raise ValueError('No supported npm dependencies in package.json.')
            else:
                deps=parse_dependencies(data.get('dependencies','') if kind=='install' else files.get(MANIFEST,'')) if kind!='version' else []
            if kind in ('vite','vite_build','express'):
                if not os.getenv('NEXUS_LOCAL_WEB_PREVIEW','').lower()=='true': raise ValueError('Enable local web preview first.')
                names={x.rsplit('@',1)[0] for x in deps}
                if kind in ('vite','vite_build') and ('index.html' not in files or not {'vite','react','react-dom'}<=names): raise ValueError('Create index.html and install vite, react and react-dom first.')
                if kind=='express' and ('express' not in names or not isinstance(entry,str) or entry not in files or not entry.endswith(('.js','.mjs','.cjs'))): raise ValueError('Install express and select a JavaScript server file.')
            if kind=='install' and not deps: raise ValueError('No dependencies to install.')
            if (deps or kind in ('install','npm_install')) and not deps_enabled(): raise ValueError('Dependency support is disabled. Enable NEXUS_LOCAL_DEPENDENCIES locally.')
            if kind=='test' and not any(x.split('==')[0]=='pytest' for x in deps): raise ValueError('Install pytest first.')
            if kind in ('flask','fastapi'):
                if os.getenv('NEXUS_LOCAL_WEB_PREVIEW','').lower()!='true': raise ValueError('Enable NEXUS_LOCAL_WEB_PREVIEW for local use.')
                if not isinstance(entry,str) or entry not in files or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:/[A-Za-z_][A-Za-z0-9_]*)*\.py',entry): raise ValueError('Select an importable Python server file (app.py or package/main.py).')
                names={x.split('==')[0] for x in deps}
                needed={'flask'} if kind=='flask' else {'fastapi','uvicorn'}
                if not needed<=names: raise ValueError('Install required libraries first: '+', '.join(sorted(needed-names)))
            volume=(node_volume if kind in NODE_KINDS else dependency_volume)(int(current_user.id),pid,deps) if deps else None
            if not isinstance(stdin, str) or len(stdin.encode('utf-8')) > 8192:
                raise ValueError('Program input is limited to 8 KB.')
            payload = json.dumps(
                {'files': files, 'entry': entry, 'stdin': stdin, 'kind': kind, 'dependencies': bool(deps), 'breakpoint':breakpoint_line,'breakpoints':breakpoints},
                ensure_ascii=False
            ).encode('utf-8')
        except (ValueError, UnicodeError) as exc:
            return error(str(exc), 400)

        uid = int(current_user.id)
        with LOCK:
            for key in list(JOBS):
                if JOBS[key].get('finished', float('inf')) < time.monotonic() - 600:
                    del JOBS[key]
            active = [j for j in JOBS.values() if j['status'] not in TERMINAL]
            if len(active) >= MAX_RUNNING or any(j['uid'] == uid for j in active):
                return error('Runner busy. Stop the existing run or try again.', 429)
            if len(JOBS) >= 100:
                return error('Runner history is full. Try again later.', 429)
            jid = uuid.uuid4().hex
            job = {
                'id': jid,
                'uid': uid,
                'pid': pid,
                'status': 'running',
                'output': bytearray(),
                'stop': threading.Event(),
                'exit_code': None,
                'message': '',
                'proc': None, 'kind':kind, 'dependencies':deps, 'volume':volume,
                'input_queue': queue.Queue(maxsize=8), 'input_ready': False
            }
            JOBS[jid] = job

        try:
            threading.Thread(target=worker, args=(job, payload), daemon=True).start()
        except RuntimeError:
            with LOCK:
                JOBS.pop(jid, None)
            return error('Unable to start runner.', 503)

        return private({'id': jid, 'status': 'running'}, 202)

    @app.get('/api/code-studio/runs/<jid>')
    @login_required
    @limiter.limit('180 per minute')
    def studio_run_status(jid):
        if not enabled(): return error('Local code runner is disabled.',503)
        with LOCK:
            job = JOBS.get(jid)
            if not job or job['uid'] != int(current_user.id):
                return error('Run not found.', 404)
            return private({
                'status': job['status'],
                'output': bytes(job['output']).decode('utf-8', errors='replace'),
                'exit_code': job['exit_code'],
                'message': job['message']
            })

    @app.post('/api/code-studio/runs/<jid>/input')
    @login_required
    @csrf_required
    @limiter.limit('60 per minute')
    def studio_run_input(jid):
        if not enabled(): return error('Local code runner is disabled.',503)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error('Invalid request.', 400)

        text = data.get('text', '')
        if not isinstance(text, str):
            return error('Input must be text.', 400)

        try:
            raw = text.encode('utf-8')
        except UnicodeError:
            return error('Invalid UTF-8 input.',400)
        if len(raw) > 2048:
            return error('Single input chunk is limited to 2 KB.', 400)

        with LOCK:
            job = JOBS.get(jid)
            if not job or job['uid'] != int(current_user.id):
                return error('Run not found.', 404)
            if job['status'] in TERMINAL:
                return error('Run already finished.', 409)
            if job.get('kind','run') not in ('run','test','node','node_test','debug'): return error('This command does not accept input.',409)
            proc = job.get('proc')
            if not job.get('input_ready') or proc is None or proc.poll() is not None or job['stop'].is_set():
                return error('Runner input channel is unavailable. Retry when ready.', 409)
            try:
                job['input_queue'].put_nowait(raw)
            except queue.Full:
                return error('Input queue is full. Retry later.',429)

        return private({'status': 'sent'})

    @app.post('/api/code-studio/runs/<jid>/stop')
    @login_required
    @csrf_required
    @limiter.limit('12 per minute')
    def studio_run_stop(jid):
        with LOCK:
            job = JOBS.get(jid)
            if not job or job['uid'] != int(current_user.id):
                return error('Run not found.', 404)
            if job['status'] not in TERMINAL:
                job['stop'].set()
            return private({'status': job['status']})

    # NEXUS_INTERACTIVE_PREVIEW_V1
    # NEXUS_LIVE_SERVER_V1
    @app.post('/api/code-studio/runs/<jid>/preview')
    @login_required
    @csrf_required
    @limiter.limit('30 per minute')
    def studio_server_preview(jid):
        if not enabled() or not os.getenv('NEXUS_LOCAL_WEB_PREVIEW','').lower()=='true':
            return error('Local web preview is disabled.',503)
        data=request.get_json(silent=True)
        path=data.get('path','/') if isinstance(data,dict) else None
        method=data.get('method','GET') if isinstance(data,dict) else None
        form=data.get('form','') if isinstance(data,dict) else None
        if method not in ('GET','POST') or not isinstance(form,str) or len(form.encode('utf-8'))>16384:
            return error('Invalid preview form request.',400)
        if (not isinstance(path,str) or len(path)>1000 or not path.startswith('/') or path.startswith('//') or not re.fullmatch(r"/[A-Za-z0-9._~/%?&=+,:;@!$()*'-]*",path)):
            return error('Enter a relative URL path, for example / or /api/items.',400)
        with LOCK:
            job=JOBS.get(jid)
            if not job or job['uid']!=int(current_user.id) or job.get('kind') not in ('flask','fastapi','vite','express'):
                return error('Preview run not found.',404)
            if job['status']!='running': return error('Server is no longer running.',409)
            if method=='POST' and job['kind'] not in ('flask','fastapi'): return error('POST preview is supported for Python web servers only.',400)
            if job.get('preview_busy'): return error('A preview request is already running.',429)
            job['preview_busy']=True
        try:
            if not owned(job['pid']): return error('Project not found.',404)
            # No host HTTP proxy, host networking, or exposed ports. Request stays inside the job container.
            fetch = ['node','-e',"const http=require('node:http');const req=http.get({hostname:'127.0.0.1',port:8765,path:process.argv[1],headers:{'Accept-Encoding':'identity'},timeout:3000},res=>{let n=0;const chunks=[];res.on('data',b=>{n+=b.length;if(n>1500000){req.destroy(Error('Response too large'));return;}chunks.push(b);});res.on('end',()=>console.log(JSON.stringify({status:res.statusCode,type:String(res.headers['content-type']||'text/plain').slice(0,200),body:Buffer.concat(chunks).toString('utf8')})));});req.on('timeout',()=>req.destroy(Error('Timeout')));req.on('error',e=>{console.error(e.message);process.exitCode=1;});",path] if job['kind'] in ('vite','express') else ['python','-I','-B','-c',SERVER_FETCH,path,method,form]
            result=subprocess.run(['docker','exec','--user','65534:65534','nexus-code-'+job['id'],'timeout','--signal=KILL','5s',*fetch],capture_output=True,timeout=8)
            if result.returncode: return error('Server is not ready or the request failed. Check terminal logs and retry.',409)
            if len(result.stdout)>4000000: return error('Preview response too large.',413)
            try:
                response=json.loads(result.stdout)
                if not isinstance(response,dict) or type(response.get('status')) is not int or not isinstance(response.get('body'),str) or not isinstance(response.get('type'),str): raise ValueError()
            except (ValueError,UnicodeError): return error('Invalid preview response.',502)
            return private(response)
        except (OSError,subprocess.SubprocessError): return error('Preview request failed. Check Docker and server logs.',502)
        finally:
            with LOCK: job['preview_busy']=False

