"""Daily-only quota; historical lifetime counters are retained for audit, not enforcement."""
from datetime import datetime, timedelta, timezone
import logging
from uuid import uuid4
from sqlalchemy import text
from database.database_backend import database_session

IST = timezone(timedelta(hours=5, minutes=30))

class QuotaDenied(RuntimeError):
    pass


def _stamp(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec='microseconds')


def _day_start(now):
    return _stamp(now.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0))


def _int(value, minimum=0):
    if type(value) is not int or not minimum <= value <= 10**12:
        raise ValueError('Invalid token value')
    return value


# NEXUS_SCOPED_CHAT_TEST_V1
def chat_test_enabled(user_id):
    """Explicit server-side, single-account chat pilot; never trust request JSON."""
    import os
    value = os.getenv('NEXUS_TOKEN_CHAT_TEST_USER_ID', '').strip()
    if not value:
        return False
    if not value.isascii() or not value.isdecimal() or len(value) > 13:
        raise QuotaDenied('Invalid chat test user configuration')
    target = int(value)
    if not 1 <= target <= 10**12:
        raise QuotaDenied('Invalid chat test user configuration')
    return type(user_id) is int and user_id == target



# NEXUS_SCOPED_WORKFLOW_TEST_V1
def workflow_test_enabled(user_id):
    import os
    value = os.getenv(
        'NEXUS_TOKEN_WORKFLOW_TEST_USER_ID', ''
    ).strip()
    if not value:
        return False
    if not value.isascii() or not value.isdecimal() or len(value) > 13:
        raise QuotaDenied('Invalid workflow test user configuration')
    target = int(value)
    if not 1 <= target <= 10**12:
        raise QuotaDenied('Invalid workflow test user configuration')
    return type(user_id) is int and user_id == target


class TokenService:
    def __init__(self, **db_options):
        self.db_options = db_options

    def _session(self):
        return database_session(write_lock=True, **self.db_options)

    @staticmethod
    def _policy(c):
        # Serialize policy and ledger operations across cooperating workers.
        sql = 'SELECT * FROM token_policy WHERE id=1'
        if c.dialect.name == 'postgresql':
            sql += ' FOR UPDATE'
        return c.execute(text(sql)).mappings().one()

    @staticmethod
    def _account(c, uid, policy, now):
        c.execute(text('''INSERT INTO token_accounts
            (user_id,allocated,daily_limit,created_at,updated_at)
            VALUES (:u,:a,:d,:t,:t) ON CONFLICT(user_id) DO NOTHING'''),
            dict(u=uid,a=0,d=policy['default_daily_limit'],t=now))
        return c.execute(text('SELECT * FROM token_accounts WHERE user_id=:u'),dict(u=uid)).mappings().one()

    @staticmethod
    def _daily_extra(c, uid, dt):
        day=dt.astimezone(IST).date().isoformat()
        return int(c.execute(text('SELECT COALESCE(SUM(extra_tokens),0) FROM token_daily_extensions WHERE user_id=:u AND day_ist=:d'),dict(u=uid,d=day)).scalar_one())

    @staticmethod
    def _today(c, start, uid=None):
        # Attribute consumption to reservation start day, not completion day.
        # Pending calls from prior days still reserve capacity conservatively.
        sql = '''SELECT COALESCE(SUM(CASE WHEN status='pending' THEN reserved_tokens
                  WHEN status IN ('settled','unknown') AND created_at>=:start THEN actual_tokens
                  ELSE 0 END),0) FROM token_reservations WHERE 1=1'''
        params = dict(start=start)
        if uid is not None:
            sql += ' AND user_id=:u'
            params['u']=uid
        return int(c.execute(text(sql),params).scalar_one())

    @staticmethod
    def _daily_snapshot(c, uid, base_limit, dt):
        # Settled usage belongs to its start day. Old pending reservations still
        # temporarily hold today's capacity until settled or reconciled.
        row = c.execute(text("""SELECT
            COALESCE(SUM(CASE WHEN status IN ('settled','unknown') AND created_at>=:start
                THEN actual_tokens ELSE 0 END),0) AS used,
            COALESCE(SUM(CASE WHEN status='pending' THEN reserved_tokens ELSE 0 END),0) AS held
            FROM token_reservations WHERE user_id=:uid"""),
            dict(uid=uid,start=_day_start(dt))).mappings().one()
        used, held = int(row['used']), int(row['held'])
        extra = TokenService._daily_extra(c,uid,dt)
        total = int(base_limit) + extra
        remaining = max(0,total-used-held)
        return dict(quota_mode='daily_only',day_ist=dt.astimezone(IST).date().isoformat(),
                    allocated=total,consumed=used,reserved=held,available=remaining,
                    daily_limit=int(base_limit),base_daily_limit=int(base_limit),
                    temporary_daily_tokens=extra,effective_daily_limit=total,
                    daily_used=used+held,daily_remaining=remaining,effective_available=remaining)

    def reserve(self, user_id, feature, model, upper_bound):
        """Return reservation ID when global policy or scoped chat test is active; otherwise None. Bound must include all billable tokens."""
        uid=_int(user_id,1); bound=_int(upper_bound,1)
        if not isinstance(feature,str) or not 1<=len(feature)<=100 or not isinstance(model,str) or not 1<=len(model)<=150:
            raise ValueError('Invalid feature or model')
        with self._session() as c:
            p=self._policy(c)
            if not p['enforcement_enabled'] and not (
                (feature == 'chat' and chat_test_enabled(uid))
                or (feature.startswith('visual_workflow:') and workflow_test_enabled(uid))
            ):
                return None
            dt=datetime.now(timezone.utc); now=_stamp(dt)
            a=self._account(c,uid,p,now)
            if a['ai_blocked']:
                raise QuotaDenied('AI access blocked by administrator')
            if self._today(c,_day_start(dt),uid)+bound>a['daily_limit']+self._daily_extra(c,uid,dt):
                raise QuotaDenied('Insufficient daily token allowance')
            if p['global_daily_limit'] and self._today(c,_day_start(dt))+bound>p['global_daily_limit']:
                raise QuotaDenied('Global daily token allowance exhausted')
            pending=c.execute(text("SELECT COUNT(*) FROM token_reservations WHERE user_id=:u AND status='pending'"),dict(u=uid)).scalar_one()
            if pending>=p['max_concurrent']:
                raise QuotaDenied('Too many concurrent AI calls')
            recent=c.execute(text('SELECT COUNT(*) FROM token_reservations WHERE user_id=:u AND created_at>=:t'),dict(u=uid,t=_stamp(dt-timedelta(minutes=1)))).scalar_one()
            if recent>=p['requests_per_minute']:
                raise QuotaDenied('AI call rate limit reached')
            rid=uuid4().hex
            c.execute(text('''INSERT INTO token_reservations
                (id,user_id,feature,model,reserved_tokens,status,created_at)
                VALUES (:id,:u,:f,:m,:b,'pending',:t)'''),dict(id=rid,u=uid,f=feature,m=model,b=bound,t=now))
            c.execute(text('UPDATE token_accounts SET reserved=reserved+:b,updated_at=:t WHERE user_id=:u'),dict(b=bound,t=now,u=uid))
            return rid

    def settle(self, reservation_id, actual_tokens=None, *, definitely_not_sent=False):
        """Unknown outcomes charge reservation conservatively; release only proven unsent calls."""
        if reservation_id is None:
            return None
        if actual_tokens is not None:
            _int(actual_tokens)
        if definitely_not_sent and actual_tokens is not None:
            raise ValueError('Conflicting settlement information')
        with self._session() as c:
            self._policy(c)
            r=c.execute(text('SELECT * FROM token_reservations WHERE id=:id'),dict(id=reservation_id)).mappings().one()
            if r['status']!='pending':
                return dict(r)
            status='released' if definitely_not_sent else 'unknown' if actual_tokens is None else 'settled'
            used=0 if definitely_not_sent else r['reserved_tokens'] if actual_tokens is None else actual_tokens
            if status == 'settled' and used > r['reserved_tokens']:
                logging.getLogger(__name__).warning('Provider usage exceeded token reservation by %d tokens', used - r['reserved_tokens'])
            now=_stamp(datetime.now(timezone.utc))
            result=c.execute(text('''UPDATE token_accounts SET reserved=reserved-:b,
                consumed=consumed+:a,updated_at=:t WHERE user_id=:u AND reserved>=:b'''),dict(b=r['reserved_tokens'],a=used,t=now,u=r['user_id']))
            if result.rowcount!=1:
                raise RuntimeError('Token reservation accounting mismatch')
            c.execute(text('UPDATE token_reservations SET status=:s,actual_tokens=:a,settled_at=:t WHERE id=:id'),dict(s=status,a=used,t=now,id=reservation_id))
            if status!='released':
                c.execute(text('''INSERT INTO token_transactions (id,user_id,reservation_id,kind,amount,reason,created_at)
                    VALUES (:id,:u,:r,'consume',:a,:s,:t)'''),dict(id=uuid4().hex,u=r['user_id'],r=reservation_id,a=used,s=status,t=now))
            return dict(c.execute(text('SELECT * FROM token_reservations WHERE id=:id'),dict(id=reservation_id)).mappings().one())


def require_unmetered_allowed():
    """Reject legacy dispatch if the central policy is active or unreadable.

    Policy transitions require all workers stopped; this is not a distributed
    activation barrier. Legacy SQLite databases without a token schema remain
    supported. PostgreSQL must have the migrated policy table.
    """
    from sqlalchemy import inspect
    try:
        with database_session(read_only=True) as c:
            if c.dialect.name == 'sqlite' and not inspect(c).has_table('token_policy'):
                return
            value = c.execute(text('SELECT enforcement_enabled FROM token_policy WHERE id=1')).scalar_one()
    except Exception as exc:
        raise QuotaDenied('Token policy unavailable; AI request blocked') from exc
    if value != 0:
        raise QuotaDenied('Token enforcement active; required AI pilot is disabled')
