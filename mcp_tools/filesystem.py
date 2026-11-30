from pathlib import Path
from datetime import datetime
import os, stat
ROOT = Path(__file__).resolve().parent.parent / "mcp_workspace"
EXT = {".txt", ".md", ".csv"}

def safe_file(name):
    if not isinstance(name,str) or not name or len(name)>120 or any(c in name for c in "/\\:") or name.startswith("."):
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
