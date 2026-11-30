"""Local diagnostic: log scheduler delivery outcomes, without sending any messages."""
from pathlib import Path
from datetime import datetime
import shutil
import sqlite3

ROOT = Path.cwd()
ENGINE = ROOT / 'scheduler' / 'scheduler_engine.py'
OLD = "            deliver_scheduled(int(user_id), notification_id, row['name'], status, result)"
NEW = "            delivery_status = deliver_scheduled(int(user_id), notification_id, row['name'], status, result)\n            log.warning('Telegram delivery | task=%s | run=%s | status=%s', task_id, run_id, delivery_status)"


def install(root=ROOT):
    path = root / 'scheduler' / 'scheduler_engine.py'
    source = path.read_text(encoding='utf-8-sig')
    if NEW in source:
        print('OK: Delivery logging already installed.')
        return
    if source.count(OLD) != 1:
        raise SystemExit('Unexpected scheduler structure. No files changed.')
    updated = source.replace(OLD, NEW, 1)
    compile(updated, str(path), 'exec')
    backup = root / 'backups' / ('before-telegram-debug-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f')) / 'scheduler'
    backup.mkdir(parents=True)
    shutil.copy2(path, backup / path.name)
    path.write_text(updated, encoding='utf-8')
    print('SUCCESS: Telegram delivery status logging installed.')
    print('Backup:', backup.relative_to(root))


def inspect_database(root=ROOT):
    path = root / 'search_ai_pro.db'
    if not path.is_file():
        print('Database not found in project folder.')
        return
    try:
        with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5) as c:
            print('\n--- Task owner / Telegram permission ---')
            rows = c.execute('''SELECT t.id, t.enabled,
                EXISTS(SELECT 1 FROM telegram_links l WHERE l.user_id=t.user_id),
                EXISTS(SELECT 1 FROM telegram_delivery_preferences p WHERE p.user_id=t.user_id AND p.enabled=1)
                FROM scheduled_tasks t ORDER BY t.id DESC LIMIT 20''').fetchall()
            for tid, enabled, linked, opted in rows:
                print(f'Task #{tid}: active={bool(enabled)}, owner_linked={bool(linked)}, owner_opted_in={bool(opted)}')
            print('\n--- Recent task executions (UTC) ---')
            for rid, tid, status, finished in c.execute('SELECT id,task_id,status,finished_at FROM scheduled_task_runs ORDER BY id DESC LIMIT 5'):
                print(f'Run #{rid} | Task #{tid} | {status} | finished={finished}')
            print('\n--- Telegram delivery records ---')
            rows = c.execute("SELECT status,count(*) FROM notification_deliveries WHERE channel='telegram' GROUP BY status").fetchall()
            if not rows:
                print('No delivery records.')
            for status, count in rows:
                print(f'{status}: {count}')
    except sqlite3.Error:
        print('Database diagnostic unavailable. Check database schema or lock.')
    print('\nNo messages sent. No database or consent settings changed.')


if __name__ == '__main__':
    install()
    inspect_database()
