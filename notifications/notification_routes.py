from flask import jsonify
from flask_login import login_required, current_user
from . import notification_storage as storage
from .notification_manager import notify


def register_notification_routes(app, limiter, csrf_required):
    storage.initialize_storage()
    from .telegram_link_routes import register_telegram_link_routes
    register_telegram_link_routes(app, limiter, csrf_required)

    @app.get('/api/notifications')
    @login_required
    @limiter.limit('60 per minute')
    def notifications_list():
        return jsonify(notifications=[dict(row) for row in storage.list_notifications(int(current_user.id))])

    @app.get('/api/notifications/unread')
    @login_required
    @limiter.limit('60 per minute')
    def notifications_unread():
        return jsonify(count=storage.unread_count(int(current_user.id)))

    @app.patch('/api/notifications/<int:nid>/read')
    @login_required
    @csrf_required
    @limiter.limit('30 per minute')
    def notifications_read(nid):
        storage.mark_read(int(current_user.id), nid)
        return jsonify(ok=True)

    @app.post('/api/notifications/read-all')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def notifications_read_all():
        storage.mark_all_read(int(current_user.id))
        return jsonify(ok=True)

    @app.delete('/api/notifications/<int:nid>')
    @login_required
    @csrf_required
    @limiter.limit('30 per minute')
    def notifications_delete(nid):
        storage.delete_notification(int(current_user.id), nid)
        return jsonify(ok=True)

    @app.post('/api/notifications/test')
    @login_required
    @csrf_required
    @limiter.limit('5 per hour')
    def notifications_test():
        notify(int(current_user.id), 'Test notification', 'Your in-app notification system is working.', 'info')
        return jsonify(ok=True), 201
