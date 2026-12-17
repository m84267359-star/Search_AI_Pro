from datetime import datetime, timezone
from flask import jsonify, current_app, request
from flask_login import current_user, login_required
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database.database_backend import database_session
from services.token_quota import TokenService, _day_start, IST, chat_test_enabled


def register_token_routes(app, limiter):

    @app.get('/api/tokens/balance')
    @login_required
    @limiter.limit('30 per minute')
    def token_balance():
        uid = int(current_user.id)

        try:
            with database_session(read_only=True) as conn:
                policy = conn.execute(text(
                    'SELECT * FROM token_policy WHERE id=1'
                )).mappings().one()

                account = conn.execute(text(
                    'SELECT * FROM token_accounts WHERE user_id=:uid'
                ), {'uid': uid}).mappings().first()

                dt = datetime.now(timezone.utc)
                base = account['daily_limit'] if account is not None else policy['default_daily_limit']
                snapshot = TokenService._daily_snapshot(conn,uid,base,dt)
                return jsonify(
                    **snapshot,
                    initialized=account is not None,
                    enforcement_enabled=bool(policy['enforcement_enabled']),
                    chat_test_enabled=chat_test_enabled(uid),
                    ai_blocked=bool(account['ai_blocked']) if account is not None else False,
                    default_allocation=0,
                    default_daily_limit=policy['default_daily_limit']
                )

        except SQLAlchemyError:
            current_app.logger.warning('Token balance unavailable')
            return jsonify(error='Token balance unavailable'), 503


    @app.get('/api/tokens/history')
    @login_required
    @limiter.limit('30 per minute')
    def token_history():
        try:
            with database_session(read_only=True) as conn:
                rows = conn.execute(text(
                    '''
                    SELECT id, kind, amount, reason, created_at
                    FROM token_transactions
                    WHERE user_id=:uid
                    ORDER BY created_at DESC, id DESC
                    LIMIT 100
                    '''
                ), {'uid': int(current_user.id)}).mappings().all()

                return jsonify(history=[dict(row) for row in rows])

        except SQLAlchemyError:
            return jsonify(error='Token history unavailable'), 503


    @app.get('/api/tokens/requests')
    @login_required
    @limiter.limit('30 per minute')
    def token_requests():
        try:
            with database_session(read_only=True) as conn:
                rows = conn.execute(text(
                    '''
                    SELECT id, requested_tokens, reason,
                           status, approved_tokens,
                           created_at, reviewed_at
                    FROM token_requests
                    WHERE user_id=:uid
                    ORDER BY created_at DESC, id DESC
                    LIMIT 100
                    '''
                ), {'uid': int(current_user.id)}).mappings().all()

                return jsonify(requests=[dict(row) for row in rows])

        except SQLAlchemyError:
            return jsonify(error='Token requests unavailable'), 503


    @app.get('/api/admin/tokens/policy')
    @login_required
    @limiter.limit('30 per minute')
    def admin_token_policy():
        if not current_user.is_admin:
            return jsonify(error='Admin only'), 403

        try:
            with database_session(read_only=True) as conn:
                policy = conn.execute(text(
                    'SELECT * FROM token_policy WHERE id=1'
                )).mappings().one()

                return jsonify(policy=dict(dict(policy),default_allocation=0,quota_mode='daily_only'))

        except SQLAlchemyError:
            return jsonify(error='Token policy unavailable'), 503


    @app.get('/api/admin/tokens/users')
    @login_required
    @limiter.limit('20 per minute')
    def admin_token_users():
        if not current_user.is_admin:
            return jsonify(error='Admin only'), 403

        try:
            offset = int(request.args.get('offset', '0'))
            if not 0 <= offset <= 1000000:
                raise ValueError
        except (ValueError, TypeError):
            return jsonify(error='Invalid offset'), 400

        try:
            with database_session(read_only=True) as conn:
                rows = conn.execute(text(
                    '''
                    SELECT u.id AS user_id,
                           u.email,
                           u.is_admin,
                           a.user_id AS account_id,
                           COALESCE(a.allocated, 0) AS allocated,
                           COALESCE(a.consumed, 0) AS consumed,
                           COALESCE(a.reserved, 0) AS reserved,
                           COALESCE(a.daily_limit, 0) AS daily_limit,
                           COALESCE(a.ai_blocked, 0) AS ai_blocked
                    FROM users u
                    LEFT JOIN token_accounts a ON a.user_id=u.id
                    ORDER BY u.id
                    LIMIT 100 OFFSET :offset
                    '''
                ), {'offset': offset}).mappings().all()

                default_daily = conn.execute(text('SELECT default_daily_limit FROM token_policy WHERE id=1')).scalar_one()
                users = []

                dt = datetime.now(timezone.utc)
                for row in rows:
                    item = dict(row)
                    item['initialized'] = item.pop('account_id') is not None
                    base = item['daily_limit'] if item['initialized'] else default_daily
                    item.update(TokenService._daily_snapshot(conn,item['user_id'],base,dt))
                    users.append(item)

                total = conn.execute(text(
                    'SELECT COUNT(*) FROM users'
                )).scalar_one()

                initialized = conn.execute(text(
                    'SELECT COUNT(*) FROM token_accounts'
                )).scalar_one()

                return jsonify(
                    users=users,
                    total_users=total,
                    initialized_accounts=initialized,
                    offset=offset,
                    has_more=offset + len(users) < total
                )

        except SQLAlchemyError:
            return jsonify(error='User token accounts unavailable'), 503
