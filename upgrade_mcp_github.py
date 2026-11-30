from pathlib import Path
from datetime import datetime
import shutil

root = Path.cwd()
server = root/'mcp_tools/server.py'
client = root/'mcp_tools/client.py'
module = root/'mcp_tools/github.py'
source = '''import os
import requests
from github_tools.github_client import parse_repository, get_repository, get_repository_tree, get_languages
from github_tools.repository_search import search_repository, get_file_content
from github_tools.repository_analyzer import analyze_repository

# Verify visibility using an unauthenticated request. Never load .env here.
def public_repo(repository):
    owner, repo = parse_repository(repository)
    response = requests.get(f"https://api.github.com/repos/{owner}/{repo}", headers={"Accept":"application/vnd.github+json", "User-Agent":"Search-AI-Pro-MCP"}, timeout=10, allow_redirects=False)
    if response.status_code != 200 or response.json().get("private") is not False:
        raise ValueError("Public repository verification failed")
    # Existing backend must operate without a shared private-access token.
    if os.getenv("GITHUB_TOKEN"):
        raise ValueError("MCP GitHub tools require an unauthenticated process")
    return f"{owner}/{repo}"

def github_repository_info(repository: str) -> dict:
    """Return metadata for a public GitHub repository."""
    return get_repository(public_repo(repository))

def github_list_files(repository: str) -> dict:
    """List up to 100 files in a public repository."""
    result = get_repository_tree(public_repo(repository))
    return {"files": result["files"][:100], "total_files": result.get("total_files"), "limited": len(result["files"]) > 100 or bool(result.get("truncated"))}

def github_search_code(repository: str, query: str, mode: str = "code") -> dict:
    """Search a public repository by code, filename, function or class."""
    result = search_repository(public_repo(repository), query, mode)
    result["results"] = result["results"][:30]
    return result

def github_read_file(repository: str, path: str) -> dict:
    """Read a bounded excerpt of a public repository text file."""
    result = get_file_content(public_repo(repository), path)
    content = result["content"]
    result["content"] = content[:12000]
    result["excerpt_truncated"] = len(content) > 12000
    return result

def github_analyze_repository(repository: str) -> dict:
    """Return a compact structural analysis of a public repository."""
    result = analyze_repository(public_repo(repository))
    return {k: result[k] for k in ("repository", "total_files", "total_folders", "total_bytes", "truncated", "categories", "duplicate_group_count", "largest_files") if k in result}

def github_languages(repository: str) -> dict:
    """Return programming language statistics for a public repository."""
    return get_languages(public_repo(repository))
'''
names = ['github_repository_info','github_list_files','github_search_code','github_read_file','github_analyze_repository','github_languages']
s = server.read_text(encoding='utf-8-sig'); c = client.read_text(encoding='utf-8-sig')
if module.exists() or 'MCP_GITHUB_V1' in s: raise SystemExit('Already installed or github.py exists; no changes made.')
anchor = 'if __name__ == "__main__":'
if s.count(anchor)!=1 or 'async def call_tool(' not in c: raise SystemExit('Unexpected source layout; no changes made.')
# Server runs as a script, so explicitly expose the project package path.
block = '\n# MCP_GITHUB_V1\nimport sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parent.parent))\nfrom mcp_tools.github import '+', '.join(names)+'\nfor fn in ('+', '.join(names)+'):\n    server.tool()(fn)\n\n'
s = s.replace(anchor,block+anchor)
c = c.replace('async def call_tool(', 'ALLOWED.update('+repr(set(names)) + ')\n\nasync def call_tool(',1)
# Keep call_tool raw results; smoke test should reject errors.
c = c.replace('                if getattr(result, "isError", False):\n                    raise RuntimeError(str(result.content))\n','')
c = c.replace('                    if getattr(result, "isError", False):\n', '                    if result.is_error:\n                        raise RuntimeError("MCP smoke test tool failed")\n')
for path, value in [(server,s),(client,c),(module,source)]: compile(value,str(path),'exec')
backup = root/'backups'/('before-mcp-github-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
for path in (server,client): shutil.copy2(path,backup/path.name)
for path,value in [(module,source),(server,s),(client,c)]: path.write_text(value,encoding='utf-8')
print('SUCCESS: GitHub MCP tools installed. Backup:',backup)
