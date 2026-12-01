"""Read-only checks for Search AI Pro Telegram scheduler delivery."""
from pathlib import Path
import sqlite3
import ast
from dotenv import dotenv_values

root = Path.cwd()
if not (root/'app.py').is_file():
    raise SystemExit('Run from Search AI Pro project root.')

def check(path, marker=None):
    p = root/path
    if not p.is_file():
        return False
    return marker is None or marker in p.read_text(encoding='utf-8-sig')

print('--- Installation ---')
checks = {
    'Delivery module': check('notifications/telegram_delivery.py'),
    'Scheduler delivery hook': check('scheduler/scheduler_engine.py', 'deliver_scheduled('),
    'Opt-in API': check('notifications/telegram_link_routes.py', '/api/telegram/link/delivery'),
    'Opt-in HTML button': check('templates/index.html', 'id="tg-link-delivery"'),
    'Opt-in JS handler': check('static/app.js', "$('tg-link-delivery').onclick"),
    'Link status delivery flag': check('notifications/telegram_link.py', "'delivery_opt_in'"),
}
for name, ok in checks.items():
    print(f'{name}: {"OK" if ok else "MISSING"}')
print('\n--- Configuration (no credentials shown) ---')
config = dotenv_values(root/'.env')
print('TELEGRAM_ENABLED in .env:', 'true' if str(config.get('TELEGRAM_ENABLED','false')).strip().lower()=='true' else 'false')
print('Token configured:', bool(str(config.get('TELEGRAM_BOT_TOKEN') or '').strip()))
print('\n--- Database ---')
p = root/'search_ai_pro.db'
if not p.is_file():
    raise SystemExit('Database not found.')
with sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=5) as c:
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'telegram_links' in tables:
        print('Linked accounts:',c.execute('SELECT count(*) FROM telegram_links').fetchone()[0])
    else:
        print('Linked accounts: table missing')
    if 'telegram_delivery_preferences' in tables:
        print('Accounts opted in:',c.execute('SELECT count(*) FROM telegram_delivery_preferences p JOIN telegram_links l ON l.user_id=p.user_id WHERE p.enabled=1').fetchone()[0])
    else:
        print('Delivery preferences: table missing')
    if 'notification_deliveries' in tables:
        rows=c.execute("SELECT status,count(*) FROM notification_deliveries WHERE channel='telegram' GROUP BY status").fetchall()
        print('Telegram delivery attempts:',sum(n for _,n in rows))
        for status,n in rows:
            print(f'  {status}: {n}')
    else:
        print('Delivery history: table missing')
print('\nRead-only checks complete. No messages sent or settings changed.')
