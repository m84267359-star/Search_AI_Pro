from pathlib import Path
from datetime import datetime
import shutil
root = Path.cwd()
p = root / 'mcp_tools' / 'github.py'
s = p.read_text(encoding='utf-8')
anchor = 'from github_tools.repository_analyzer import analyze_repository'
marker = '# MCP_PUBLIC_PROCESS_V2'
if marker in s:
    print('Already patched')
    raise SystemExit(0)
if s.count(anchor) != 1:
    raise SystemExit('Unexpected github.py structure; no changes made')
# Only remove credentials in the dedicated server process, never in Flask.
new = s.replace(anchor, anchor + '\n\n' + marker + '\nimport sys\nfrom pathlib import Path\nif Path(sys.argv[0]).resolve() == Path(__file__).resolve().with_name("server.py"):\n    os.environ.pop("GITHUB_TOKEN", None)\n', 1)
compile(new, str(p), 'exec')
b = root / 'backups' / ('before-mcp-auth-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
b.mkdir(parents=True)
shutil.copy2(p, b / p.name)
p.write_text(new, encoding='utf-8')
print('SUCCESS: GitHub token removed only in dedicated MCP server process')
print('Backup:', b)
