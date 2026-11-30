from pathlib import Path
from datetime import datetime
import shutil

p = Path('app.py')
s = p.read_text(encoding='utf-8')
marker = '# MCP_STATISTICS_ENDPOINT_V1'
if marker in s:
    raise SystemExit('Already installed')
anchor = '@app.get(\'/api/admin/stats\')'
if s.count(anchor) != 1:
    raise SystemExit('Expected route anchor not found; no changes made')
block = '''# MCP_STATISTICS_ENDPOINT_V1
@app.get('/api/mcp/statistics')
@login_required
@limiter.limit('10 per minute')
def mcp_statistics():
    import asyncio
    import json as json_module
    from mcp_tools.auth_bridge import call_user_tool

    async def collect():
        output = {}
        for name in ('database_usage_stats', 'database_chat_stats', 'database_agent_stats'):
            result = await call_user_tool(name)
            if result.is_error:
                raise RuntimeError('MCP statistics tool failed')
            parts = [part.text for part in result.content if getattr(part, 'type', None) == 'text']
            if len(parts) != 1:
                raise RuntimeError('Unexpected MCP response')
            output[name] = json_module.loads(parts[0])
        return output

    try:
        response = jsonify(asyncio.run(collect()))
        response.headers['Cache-Control'] = 'no-store'
        return response
    except Exception:
        app.logger.exception('MCP statistics retrieval failed')
        return fail('MCP statistics unavailable', 503)


'''
new = s.replace(anchor, block + anchor, 1)
compile(new, str(p), 'exec')
b = Path('backups') / ('before-mcp-statistics-route-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
b.mkdir(parents=True)
shutil.copy2(p, b / p.name)
p.write_text(new, encoding='utf-8')
print('SUCCESS: authenticated MCP statistics endpoint installed')
print('Backup:', b)
