from pathlib import Path
import shutil, datetime, sys
root=Path.cwd()
server=root/'mcp_tools/server.py'; client=root/'mcp_tools/client.py'; fs=root/'mcp_tools/filesystem.py'
if not (root/'app.py').is_file() or not server.is_file() or not client.is_file(): sys.exit('Run from project root with MCP installed')
source='''from pathlib import Path
from datetime import datetime
import os, stat
ROOT = Path(__file__).resolve().parent.parent / "mcp_workspace"
EXT = {".txt", ".md", ".csv"}

def safe_file(name):
    if not isinstance(name,str) or not name or len(name)>120 or any(c in name for c in "/\\\\:") or name.startswith("."):
        raise ValueError("Only simple workspace filenames are allowed")
    if ROOT.is_symlink() or getattr(ROOT, "is_junction", lambda: False)():
        raise ValueError("Invalid workspace")
    p=ROOT/name
    if p.suffix.lower() not in EXT or any(s in name.lower() for s in ("secret","credential","password","token",".env","private","config")):
        raise ValueError("File type or name not allowed")
    if p.is_symlink() or p.resolve().parent != ROOT.resolve():
        raise ValueError("Linked files not allowed")
    st=p.stat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or getattr(st,"st_file_attributes",0) & 1024:
        raise ValueError("Only regular unlinked files allowed")
    return p

def list_files() -> list[str]:
    """List up to 100 supported files in the dedicated workspace."""
    if ROOT.is_symlink() or getattr(ROOT,"is_junction",lambda:False)(): raise ValueError("Invalid workspace")
    names=[]
    for i,p in enumerate(ROOT.iterdir()):
        if i>=1000 or len(names)>=100: break
        try: names.append(safe_file(p.name).name)
        except (ValueError,OSError): continue
    return sorted(names)

def search_files(query: str) -> list[str]:
    """Search supported workspace filenames, case insensitive."""
    if not 1<=len(query)<=120: raise ValueError("Invalid query")
    return [n for n in list_files() if query.casefold() in n.casefold()]

def read_file(name: str) -> str:
    """Read a UTF-8 workspace text file up to 64 KiB."""
    p=safe_file(name)
    with p.open("rb") as f: data=f.read(65537)
    if len(data)>65536: raise ValueError("File exceeds 64 KiB")
    return data.decode("utf-8")

def get_file_info(name: str) -> dict:
    """Return workspace file metadata."""
    p=safe_file(name); s=p.stat()
    return {"name":p.name,"size_bytes":s.st_size,"type":p.suffix,"modified":datetime.fromtimestamp(s.st_mtime).astimezone().isoformat()}
'''
s=server.read_text(encoding='utf-8'); c=client.read_text(encoding='utf-8')
marker='# MCP_FILESYSTEM_V1'
if marker in s: sys.exit('Already installed; no changes')
anchor='if __name__ == "__main__":'
old='ALLOWED = {"get_project_info", "get_current_datetime", "calculate"}'
if s.count(anchor)!=1 or c.count(old)!=1 or fs.exists(): sys.exit('Unexpected existing files; no changes')
s=s.replace(anchor, marker+'\nfrom filesystem import list_files, search_files, read_file, get_file_info\nfor fn in (list_files, search_files, read_file, get_file_info):\n    server.tool()(fn)\n\n'+anchor)
c=c.replace(old,old+'\nALLOWED.update({"list_files", "search_files", "read_file", "get_file_info"})')
for p,t in [(server,s),(client,c),(fs,source)]: compile(t,str(p),'exec')
backup=root/'backups'/('before-mcp-filesystem-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')); backup.mkdir(parents=True)
for p in (server,client): shutil.copy2(p,backup/p.name)
workspace=root/'mcp_workspace'
if workspace.is_symlink() or getattr(workspace,'is_junction',lambda:False)(): sys.exit('Invalid workspace')
workspace.mkdir(exist_ok=True)
for p,t in [(fs,source),(server,s),(client,c)]: p.write_text(t,encoding='utf-8')
print('SUCCESS: Filesystem tools installed. Backup:',backup)
