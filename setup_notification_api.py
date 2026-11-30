from pathlib import Path
from datetime import datetime
import shutil
import ast

ROOT = Path.cwd()
app = ROOT / 'app.py'
route = ROOT / 'notifications' / 'notification_routes.py'
source = app.read_text(encoding='utf-8-sig')
marker = 'if __name__ == "__main__":'
if source.count(marker) != 1 or 'register_notification_routes' in source:
    raise SystemExit('Unexpected startup code or notification API already installed')
if route.read_text(encoding='utf-8-sig').strip():
    raise SystemExit('Notification routes already contain code; refusing overwrite')
code = '''from flask import jsonify
from flask_login import login_required, current_user
from . import notification_storage as storage
from .notification_manager import notify


def register_notification_routes(app, limiter, csrf_required):
    storage.initialize_storage()

    @app.get('/api/notifications')
    @login_required
    @limiter.limit('60 per minute')
    def notifications_list():
        return jsonify(notifications=[dict(row) for row in storage.list_notifications(current_user.id)])

    @app.get('/api/notifications/unread')
    @login_required
    @limiter.limit('60 per minute')
    def notifications_unread():
        return jsonify(count=storage.unread_count(current_user.id))

    @app.patch('/api/notifications/<int:nid>/read')
    @login_required
    @csrf_required
    @limiter.limit('30 per minute')
    def notifications_read(nid):
        storage.mark_read(current_user.id, nid)
        return jsonify(ok=True)

    @app.post('/api/notifications/read-all')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def notifications_read_all():
        storage.mark_all_read(current_user.id)
        return jsonify(ok=True)

    @app.delete('/api/notifications/<int:nid>')
    @login_required
    @csrf_required
    @limiter.limit('30 per minute')
    def notifications_delete(nid):
        storage.delete_notification(current_user.id, nid)
        return jsonify(ok=True)

    @app.post('/api/notifications/test')
    @login_required
    @csrf_required
    @limiter.limit('5 per hour')
    def notifications_test():
        notify(current_user.id, 'Test notification', 'Your in-app notification system is working.', 'info')
        return jsonify(ok=True), 201
'''
updated = source.replace(marker, 'from notifications.notification_routes import register_notification_routes\nregister_notification_routes(app, limiter, csrf_required)\n\n' + marker)
ast.parse(code); ast.parse(updated)
backup = ROOT / 'backups' / ('before-notification-api-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
shutil.copy2(app, backup / 'app.py')
shutil.copy2(route, backup / 'notification_routes.py')
try:
    route.write_text(code, encoding='utf-8')
    app.write_text(updated, encoding='utf-8')
except Exception:
    shutil.copy2(backup / 'app.py', app)
    shutil.copy2(backup / 'notification_routes.py', route)
    raise
print('SUCCESS: Notification API installed')
print('Backup:', backup)
