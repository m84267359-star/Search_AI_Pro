from pathlib import Path
from datetime import datetime
import shutil

p = Path('scheduler/scheduler_engine.py')
q = Path('scheduler/task_executor.py')
s = p.read_text(encoding='utf-8-sig')
t = q.read_text(encoding='utf-8-sig')
marker = '    def stop(self):'
hook = '''        # Notify only after the execution result has been committed.
        try:
            from notifications.notification_manager import notify
            title = 'Scheduled task completed' if status == 'success' else 'Scheduled task failed'
            message = f"Task #{task_id}: {status}. Open Workflow Scheduler history for details."
            notify(int(user_id), title, message, 'success' if status == 'success' else 'error')
        except Exception:
            log.exception('Notification failed for scheduled task %s', task_id)

'''
if 'Notification failed for scheduled task %s' not in s:
    if s.count(marker) != 1 or 'finished_at=? WHERE id=? AND task_id=?' not in s:
        raise SystemExit('Unexpected scheduler structure; no changes made')
    s = s.replace(marker, hook + marker)
compile(s, str(p), 'exec')
backup = Path('backups') / ('before-scheduler-notifications-v2-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
shutil.copy2(p, backup / p.name)
p.write_text(s, encoding='utf-8')
print('SUCCESS: Scheduler notification hook installed')
needle = '        from mcp_tools.client import call_tool\n        if response.is_error:'
if t.count(needle) == 1:
    t = t.replace(needle, '        from mcp_tools.client import call_tool\n        response = asyncio.run(call_tool(target, args, _trusted_user_id=owner))\n        if response.is_error:')
    compile(t, str(q), 'exec')
    shutil.copy2(q, backup / q.name)
    q.write_text(t, encoding='utf-8')
    print('SUCCESS: Missing statistics response fixed')
else:
    print('Statistics executor unchanged: inspect actual response assignment separately')
print('Backup:', backup)
