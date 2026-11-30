from pathlib import Path
from datetime import datetime
import shutil

engine = Path('scheduler/scheduler_engine.py')
executor = Path('scheduler/task_executor.py')
s = engine.read_text(encoding='utf-8-sig')
e = executor.read_text(encoding='utf-8-sig')
marker = '    def stop(self):'
patch = '''        # Notify only after the execution result has been committed.
        try:
            from notifications.notification_manager import notify
            name = str(row['name']) if 'name' in row.keys() else f'Task {task_id}'
            title = 'Scheduled task completed' if status == 'success' else 'Scheduled task failed'
            message = f'{name[:100]}: {status}. Open Workflow Scheduler history for details.'
            notify(int(user_id), title, message, 'success' if status == 'success' else 'error')
        except Exception:
            log.exception('Notification failed for scheduled task %s', task_id)

'''
if '# Notify only after the execution result has been committed.' not in s:
    if s.count(marker) != 1 or 'UPDATE scheduled_task_runs SET status=?,result=?,error=?,finished_at=?' not in s:
        raise SystemExit('Unexpected scheduler structure; no changes made')
    s = s.replace(marker, patch + marker, 1)
old = '        from mcp_tools.client import call_tool\n        if response.is_error:'
new = '        from mcp_tools.client import call_tool\n        response = asyncio.run(call_tool(target, args, _trusted_user_id=owner))\n        if response.is_error:'
if old in e:
    e = e.replace(old, new, 1)
elif new not in e:
    raise SystemExit('Unexpected statistics executor structure; no changes made')
compile(s, str(engine), 'exec')
compile(e, str(executor), 'exec')
backup = Path('backups') / ('before-scheduler-notifications-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
for p in (engine, executor):
    shutil.copy2(p, backup / p.name)
engine.write_text(s, encoding='utf-8')
executor.write_text(e, encoding='utf-8')
print('SUCCESS: Scheduler notification integration installed')
print('Backup:', backup)
