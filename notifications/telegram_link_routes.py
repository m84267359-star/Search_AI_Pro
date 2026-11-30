from flask import jsonify, request
from flask_login import login_required, current_user
from . import telegram_link as link
from .telegram_service import TelegramError


def register_telegram_link_routes(app,limiter,csrf_required):
    link.initialize()
    from . import telegram_delivery as delivery
    delivery.initialize()

    @app.get('/api/telegram/link')
    @login_required
    @limiter.limit('30 per minute')
    def telegram_link_status():
        return jsonify(link.status(int(current_user.id)))

    @app.post('/api/telegram/link/start')
    @login_required
    @csrf_required
    @limiter.limit('5 per hour')
    def telegram_link_start():
        try: return jsonify(link.begin(int(current_user.id)))
        except ValueError as e: return jsonify(error=str(e)),400
        except TelegramError as e: return jsonify(error=str(e)),503

    @app.post('/api/telegram/link/verify')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def telegram_link_verify():
        try: return jsonify(link.verify(int(current_user.id)))
        except ValueError as e: return jsonify(error=str(e)),400
        except TelegramError as e: return jsonify(error=str(e)),503

    @app.delete('/api/telegram/link')
    @login_required
    @csrf_required
    @limiter.limit('5 per minute')
    def telegram_link_delete():
        link.unlink(int(current_user.id))
        return jsonify(ok=True)

    @app.post('/api/telegram/link/delivery')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def telegram_delivery_setting():
        data = request.get_json(silent=True)
        if not isinstance(data,dict) or set(data) != {'enabled'} or type(data['enabled']) is not bool:
            return jsonify(error='Expected enabled boolean'),400
        try: delivery.set_preference(int(current_user.id),data['enabled'])
        except ValueError as exc: return jsonify(error=str(exc)),400
        return jsonify(link.status(int(current_user.id)))
