from functools import wraps
from datetime import datetime, timezone
from services.token_quota import IST

from flask import jsonify, request, current_app
from flask_login import current_user, login_required
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database.database_backend import database_session
from services.token_admin import TokenAdminService, TokenAdminError


def register_token_write_routes(app, limiter, csrf_required):

    def admin_required(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not current_user.is_admin:
                return jsonify(error='Admin only'), 403
            return fn(*args, **kwargs)
        return wrapped

    def handle_errors(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            try:
                return fn(*args, **kwargs)

            except TokenAdminError as exc:
                return jsonify(error=str(exc)), exc.status

            except ValueError:
                return jsonify(error='Invalid token value'), 400

            except SQLAlchemyError:
                current_app.logger.warning(
                    'Token management database operation failed'
                )
                return jsonify(
                    error='Token management unavailable'
                ), 503

        return wrapped

    def body(required, optional=()):
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            raise TokenAdminError('Expected a JSON object')

        if not set(required).issubset(data):
            raise TokenAdminError('Missing required fields')

        if set(data) - set(required) - set(optional):
            raise TokenAdminError('Unsupported request fields')

        return data

    def actor():
        return int(current_user.id)

    def service():
        return TokenAdminService()

    def pagination():
        try:
            offset = int(request.args.get('offset', '0'))
        except (ValueError, TypeError):
            raise TokenAdminError('Invalid offset')

        if not 0 <= offset <= 1000000:
            raise TokenAdminError('Invalid offset')

        return offset


    @app.post('/api/tokens/requests')
    @login_required
    @csrf_required
    @limiter.limit('5 per hour')
    @handle_errors
    def create_token_request():
        data = body(('amount', 'reason'))

        result = service().request_tokens(
            actor(),
            data['amount'],
            data['reason']
        )

        return jsonify(result), 201


    @app.post('/api/admin/tokens/users/<int:uid>/initialize')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('30 per minute')
    @handle_errors
    def initialize_token_account(uid):
        return jsonify(
            account=service().initialize_account(actor(), uid)
        )


    @app.post('/api/admin/tokens/grant')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('20 per minute')
    @handle_errors
    def grant_user_tokens():
        data = body(('user_id', 'amount', 'reason'))

        result = service().adjust_tokens(
            actor(),
            data['user_id'],
            data['amount'],
            data['reason']
        )

        return jsonify(result)


    @app.post('/api/admin/tokens/revoke')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('20 per minute')
    @handle_errors
    def revoke_user_tokens():
        data = body(('user_id', 'amount', 'reason'))

        result = service().adjust_tokens(
            actor(),
            data['user_id'],
            data['amount'],
            data['reason'],
            revoke=True
        )

        return jsonify(result)


    @app.patch('/api/admin/tokens/users/<int:uid>')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('20 per minute')
    @handle_errors
    def update_user_token_account(uid):
        data = body((), ('daily_limit', 'ai_blocked'))

        result = service().update_account(
            actor(), uid, data
        )

        return jsonify(account=result)


    @app.get('/api/admin/tokens/requests')
    @login_required
    @admin_required
    @limiter.limit('30 per minute')
    @handle_errors
    def list_admin_token_requests():
        status = request.args.get('status', 'pending')
        offset = pagination()

        if status not in (
            'pending', 'approved', 'rejected',
            'cancelled', 'all'
        ):
            raise TokenAdminError('Invalid request status')

        sql = '''
            SELECT r.id, r.user_id, u.email,
                   r.requested_tokens, r.reason,
                   r.status, r.approved_tokens,
                   r.created_at, r.reviewed_at,
                   r.reviewed_by
            FROM token_requests r
            JOIN users u ON u.id=r.user_id
        '''

        params = {'offset': offset}

        if status != 'all':
            sql += ' WHERE r.status=:status'
            params['status'] = status

        sql += '''
            ORDER BY r.created_at DESC, r.id DESC
            LIMIT 101 OFFSET :offset
        '''

        with database_session(read_only=True) as conn:
            rows = conn.execute(
                text(sql), params
            ).mappings().all()

            return jsonify(
                requests=[dict(row) for row in rows[:100]],
                offset=offset,
                has_more=len(rows) > 100
            )


    @app.post('/api/admin/tokens/requests/<rid>/decision')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('20 per minute')
    @handle_errors
    def decide_user_token_request(rid):
        data = body(('approved',), ('amount',))

        if data['approved'] is False and 'amount' in data:
            raise TokenAdminError(
                'Rejection must not include an amount'
            )

        result = service().decide_request(
            actor(),
            rid,
            data['approved'],
            data.get('amount')
        )

        return jsonify(result)


    @app.post('/api/tokens/daily-requests')
    @login_required
    @csrf_required
    @limiter.limit('5 per hour')
    @handle_errors
    def create_daily_token_request():
        data=body(('amount','reason'))
        return jsonify(service().request_daily_tokens(actor(),data['amount'],data['reason'])),201

    @app.get('/api/tokens/daily-requests')
    @login_required
    @limiter.limit('30 per minute')
    @handle_errors
    def user_daily_token_requests():
        with database_session(read_only=True) as conn:
            rows=conn.execute(text('SELECT * FROM token_daily_requests WHERE user_id=:u ORDER BY created_at DESC,id DESC LIMIT 100'),dict(u=actor())).mappings().all()
            return jsonify(requests=daily_rows(rows))

    def daily_rows(rows):
        day=datetime.now(timezone.utc).astimezone(IST).date().isoformat()
        return [dict(dict(r),status='expired' if r['status']=='pending' and r['day_ist']!=day else r['status']) for r in rows]

    @app.get('/api/admin/tokens/daily-requests')
    @login_required
    @admin_required
    @limiter.limit('30 per minute')
    @handle_errors
    def admin_daily_token_requests():
        offset=pagination()
        with database_session(read_only=True) as conn:
            day=datetime.now(timezone.utc).astimezone(IST).date().isoformat()
            rows=conn.execute(text("SELECT r.*,u.email FROM token_daily_requests r JOIN users u ON u.id=r.user_id ORDER BY CASE WHEN r.status='pending' AND r.day_ist=:d THEN 0 ELSE 1 END,r.created_at DESC,r.id DESC LIMIT 101 OFFSET :o"),dict(o=offset,d=day)).mappings().all()
            return jsonify(requests=daily_rows(rows[:100]),offset=offset,has_more=len(rows)>100)

    @app.post('/api/admin/tokens/daily-requests/<rid>/decision')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('20 per minute')
    @handle_errors
    def decide_daily_token_request(rid):
        data=body(('approved',),('amount',))
        if data['approved'] is False and 'amount' in data:
            raise TokenAdminError('Rejection must not include an amount')
        return jsonify(service().decide_daily_request(actor(),rid,data['approved'],data.get('amount')))

    @app.post('/api/admin/tokens/daily-grant')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('20 per minute')
    @handle_errors
    def grant_daily_tokens():
        data=body(('user_id','amount','reason'))
        return jsonify(service().adjust_daily_tokens(actor(),data['user_id'],data['amount'],data['reason']))

    @app.post('/api/admin/tokens/daily-revoke')
    @login_required
    @admin_required
    @csrf_required
    @limiter.limit('20 per minute')
    @handle_errors
    def revoke_daily_tokens():
        data=body(('user_id','amount','reason'))
        return jsonify(service().adjust_daily_tokens(actor(),data['user_id'],data['amount'],data['reason'],revoke=True))

    @app.get('/api/admin/tokens/audit')
    @login_required
    @admin_required
    @limiter.limit('30 per minute')
    @handle_errors
    def admin_token_audit():
        offset = pagination()

        with database_session(read_only=True) as conn:
            rows = conn.execute(text(
                '''
                SELECT id, actor_id, target_user_id,
                       action, details, created_at
                FROM admin_audit_logs
                ORDER BY created_at DESC, id DESC
                LIMIT 101 OFFSET :offset
                '''
            ), {'offset': offset}).mappings().all()

            return jsonify(
                logs=[dict(row) for row in rows[:100]],
                offset=offset,
                has_more=len(rows) > 100
            )
