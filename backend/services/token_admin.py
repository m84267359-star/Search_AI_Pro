import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text

from database.database_backend import database_session
from services.token_quota import TokenService, _stamp, _int, _day_start, IST


class TokenAdminError(RuntimeError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class TokenAdminService:

    def __init__(self, **db_options):
        self.db_options = db_options

    def _session(self):
        return database_session(
            write_lock=True, **self.db_options
        )

    @staticmethod
    def _now():
        return _stamp(datetime.now(timezone.utc))

    @staticmethod
    def _reason(value):
        if not isinstance(value, str):
            raise TokenAdminError('Invalid reason')

        value = value.strip()

        if not 1 <= len(value) <= 500:
            raise TokenAdminError(
                'Reason must contain 1-500 characters'
            )

        return value

    @staticmethod
    def _user(conn, uid, admin=False):
        row = conn.execute(text(
            'SELECT id,is_admin FROM users WHERE id=:uid'
        ), {'uid': uid}).mappings().first()

        if row is None:
            raise TokenAdminError('User not found', 404)

        if admin and not row['is_admin']:
            raise TokenAdminError('Admin only', 403)

        return row

    @staticmethod
    def _audit(conn, actor, target, action, details, now):
        conn.execute(text(
            '''
            INSERT INTO admin_audit_logs
            (id,actor_id,target_user_id,action,details,created_at)
            VALUES (:id,:actor,:target,:action,:details,:now)
            '''
        ), {
            'id': uuid4().hex,
            'actor': actor,
            'target': target,
            'action': action,
            'details': json.dumps(details, ensure_ascii=False),
            'now': now
        })

    @staticmethod
    def _transaction(conn, uid, actor, kind, amount, reason, now):
        conn.execute(text(
            '''
            INSERT INTO token_transactions
            (id,user_id,actor_id,kind,amount,reason,created_at)
            VALUES (:id,:uid,:actor,:kind,:amount,:reason,:now)
            '''
        ), {
            'id': uuid4().hex,
            'uid': uid,
            'actor': actor,
            'kind': kind,
            'amount': amount,
            'reason': reason,
            'now': now
        })

    def initialize_account(self, actor, uid):
        actor = _int(actor, 1)
        uid = _int(uid, 1)

        with self._session() as conn:
            policy = TokenService._policy(conn)
            self._user(conn, actor, admin=True)
            self._user(conn, uid)

            existing = conn.execute(text(
                'SELECT user_id FROM token_accounts WHERE user_id=:uid'
            ), {'uid': uid}).first()

            now = self._now()

            account = TokenService._account(
                conn, uid, policy, now
            )

            if existing is None:
                self._audit(
                    conn, actor, uid,
                    'initialize_account',
                    {'daily_limit': account['daily_limit'], 'quota_mode': 'daily_only'},
                    now
                )

            return dict(account)

    def adjust_tokens(self, actor, uid, amount, reason, revoke=False):
        # Legacy permanent-wallet writes are intentionally retired. Existing
        # records remain readable; do not reinterpret an old request as daily.
        raise TokenAdminError('Permanent token balance is retired; use daily tokens', 410)

    def request_tokens(self, uid, amount, reason):
        # Legacy permanent-wallet writes are intentionally retired. Existing
        # records remain readable; do not reinterpret an old request as daily.
        raise TokenAdminError('Permanent token balance is retired; use daily tokens', 410)

    def decide_request(self, actor, rid, approved, amount=None):
        # Legacy permanent-wallet writes are intentionally retired. Existing
        # records remain readable; do not reinterpret an old request as daily.
        raise TokenAdminError('Permanent token balance is retired; use daily tokens', 410)

    def _daily_adjust(self, conn, actor, uid, amount, reason, dt, revoke=False):
        day = dt.astimezone(IST).date().isoformat()
        now = _stamp(dt)
        account = conn.execute(text('SELECT * FROM token_accounts WHERE user_id=:u'),dict(u=uid)).mappings().first()
        if account is None:
            if revoke:
                raise TokenAdminError('No additional daily tokens to revoke',409)
            account = TokenService._account(conn, uid, TokenService._policy(conn), now)
        extra = TokenService._daily_extra(conn,uid,dt)
        new = extra - amount if revoke else extra + amount
        if not 0 <= new <= 10**12 or account['daily_limit'] + new > 10**12:
            raise TokenAdminError('Invalid temporary allowance',409)
        if revoke and account['daily_limit'] + new < TokenService._today(conn,_day_start(dt),uid):
            raise TokenAdminError('Cannot revoke used or reserved daily allowance',409)
        conn.execute(text('''INSERT INTO token_daily_extensions(user_id,day_ist,extra_tokens) VALUES (:u,:d,:n)
            ON CONFLICT(user_id,day_ist) DO UPDATE SET extra_tokens=excluded.extra_tokens'''),dict(u=uid,d=day,n=new))
        self._audit(conn,actor,uid,'daily_extension_revoke' if revoke else 'daily_extension_grant',dict(day_ist=day,amount=amount,reason=reason,temporary_daily_tokens=new),now)
        return dict(user_id=uid,day_ist=day,temporary_daily_tokens=new,base_daily_limit=account['daily_limit'],effective_daily_limit=account['daily_limit']+new)

    def adjust_daily_tokens(self, actor, uid, amount, reason, revoke=False):
        actor,uid,amount=_int(actor,1),_int(uid,1),_int(amount,1)
        reason=self._reason(reason)
        if type(revoke) is not bool:
            raise TokenAdminError('Invalid adjustment type')
        with self._session() as conn:
            TokenService._policy(conn)
            self._user(conn,actor,admin=True)
            self._user(conn,uid)
            return self._daily_adjust(conn,actor,uid,amount,reason,datetime.now(timezone.utc),revoke)

    def request_daily_tokens(self, uid, amount, reason):
        uid,amount=_int(uid,1),_int(amount,1)
        reason=self._reason(reason)
        with self._session() as conn:
            TokenService._policy(conn)
            self._user(conn,uid)
            dt=datetime.now(timezone.utc)
            day=dt.astimezone(IST).date().isoformat()
            if conn.execute(text("SELECT id FROM token_daily_requests WHERE user_id=:u AND day_ist=:d AND status='pending'"),dict(u=uid,d=day)).first():
                raise TokenAdminError('You already have a pending daily request today',409)
            rid=uuid4().hex
            conn.execute(text("INSERT INTO token_daily_requests(id,user_id,day_ist,requested_tokens,reason,status,created_at) VALUES (:id,:u,:d,:a,:r,'pending',:t)"),dict(id=rid,u=uid,d=day,a=amount,r=reason,t=_stamp(dt)))
            return dict(id=rid,day_ist=day,status='pending',requested_tokens=amount)

    def decide_daily_request(self, actor, rid, approved, amount=None):
        actor=_int(actor,1)
        if type(approved) is not bool or not isinstance(rid,str) or not 1<=len(rid)<=64 or (not approved and amount is not None):
            raise TokenAdminError('Invalid decision')
        with self._session() as conn:
            TokenService._policy(conn)
            self._user(conn,actor,admin=True)
            row=conn.execute(text('SELECT * FROM token_daily_requests WHERE id=:id'),dict(id=rid)).mappings().first()
            if row is None:
                raise TokenAdminError('Request not found',404)
            if actor==row['user_id']:
                raise TokenAdminError('Cannot review your own request',403)
            dt=datetime.now(timezone.utc)
            if row['status']!='pending' or row['day_ist']!=dt.astimezone(IST).date().isoformat():
                raise TokenAdminError('Request already reviewed or expired',409)
            granted=0
            if approved:
                granted=_int(row['requested_tokens'] if amount is None else amount,1)
                if granted>row['requested_tokens']:
                    raise TokenAdminError('Approval exceeds requested amount')
                self._daily_adjust(conn,actor,row['user_id'],granted,'Approved daily request: '+rid,dt)
            status='approved' if approved else 'rejected'
            result=conn.execute(text("UPDATE token_daily_requests SET status=:s,approved_tokens=:a,reviewed_by=:actor,reviewed_at=:t WHERE id=:id AND status='pending'"),dict(s=status,a=granted,actor=actor,t=_stamp(dt),id=rid))
            if result.rowcount!=1:
                raise TokenAdminError('Request already reviewed',409)
            self._audit(conn,actor,row['user_id'],'daily_request_'+status,dict(request_id=rid,approved_tokens=granted,day_ist=row['day_ist']),_stamp(dt))
            return dict(id=rid,status=status,approved_tokens=granted,day_ist=row['day_ist'])

    def update_account(self, actor, uid, changes):
        actor = _int(actor, 1)
        uid = _int(uid, 1)

        if not isinstance(changes, dict) or not changes:
            raise TokenAdminError('No account changes supplied')

        if set(changes) - {'daily_limit', 'ai_blocked'}:
            raise TokenAdminError('Unsupported account setting')

        values = {}

        if 'daily_limit' in changes:
            values['daily_limit'] = _int(changes['daily_limit'])

        if 'ai_blocked' in changes:
            if type(changes['ai_blocked']) is not bool:
                raise TokenAdminError('Invalid AI access setting')

            values['ai_blocked'] = int(changes['ai_blocked'])

        with self._session() as conn:
            policy = TokenService._policy(conn)
            self._user(conn, actor, admin=True)
            self._user(conn, uid)

            now = self._now()

            TokenService._account(conn, uid, policy, now)
            if 'daily_limit' in values:
                # Existing extensions apply to this date only.
                # Decreasing a base limit can stop new calls but must not erase usage.
                extra = TokenService._daily_extra(conn,uid,datetime.now(timezone.utc))
                if values['daily_limit'] + extra > 10**12:
                    raise TokenAdminError('Daily allocation limit exceeded',409)

            assignments = [
                name + '=:' + name for name in values
            ]

            conn.execute(text(
                'UPDATE token_accounts SET '
                + ','.join(assignments)
                + ',updated_at=:now WHERE user_id=:uid'
            ), dict(values, uid=uid, now=now))

            self._audit(
                conn, actor, uid,
                'update_account', values, now
            )

            return dict(conn.execute(text(
                'SELECT * FROM token_accounts WHERE user_id=:uid'
            ), {'uid': uid}).mappings().one())
