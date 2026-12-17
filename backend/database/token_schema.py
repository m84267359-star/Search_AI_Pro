"""Additive token-management foundation; no quota enforcement yet."""
from sqlalchemy import (MetaData, Table, Column, BigInteger, Integer, Text,
                        ForeignKey, CheckConstraint, Index, inspect, text)


def metadata_for(dialect):
    schema = 'public' if dialect == 'postgresql' else None
    m = MetaData(schema=schema)
    Table('users', m, Column('id', BigInteger, primary_key=True))
    def fk(name, target='users.id', nullable=False, primary_key=False):
        return Column(name, BigInteger if target == 'users.id' else Text,
                      ForeignKey((schema+'.' if schema else '')+target),
                      nullable=nullable, primary_key=primary_key)
    def n(name, default=None):
        return Column(name, BigInteger, nullable=False, server_default=None if default is None else text(str(default)))
    def t(name, nullable=False):
        return Column(name, Text, nullable=nullable)
    def ident():
        return Column('id', Text, primary_key=True)
    def table(name,*cols):
        return Table(name,m,*cols)
    a=table('token_accounts',fk('user_id',primary_key=True),n('allocated',0),n('consumed',0),n('reserved',0),n('daily_limit',50000),n('ai_blocked',0),t('created_at'),t('updated_at'),CheckConstraint('allocated >= 0 AND consumed >= 0 AND reserved >= 0 AND daily_limit >= 0'),CheckConstraint('ai_blocked IN (0,1)'))
    r=table('token_reservations',ident(),fk('user_id'),t('feature'),t('model'),n('reserved_tokens'),n('actual_tokens',0),t('status'),t('created_at'),t('settled_at',True),CheckConstraint('reserved_tokens > 0 AND actual_tokens >= 0'),CheckConstraint("status IN ('pending','settled','released','unknown')"))
    tr=table('token_transactions',ident(),fk('user_id'),fk('actor_id',nullable=True),fk('reservation_id','token_reservations.id',nullable=True),t('kind'),n('amount'),t('reason'),t('created_at'),CheckConstraint("kind IN ('grant','revoke','consume','adjustment')"))
    q=table('token_requests',ident(),fk('user_id'),n('requested_tokens'),t('reason'),t('status'),n('approved_tokens',0),fk('reviewed_by',nullable=True),t('created_at'),t('reviewed_at',True),CheckConstraint('requested_tokens > 0 AND approved_tokens >= 0'),CheckConstraint("status IN ('pending','approved','rejected','cancelled')"))
    p=table('token_policy',Column('id',Integer,primary_key=True,autoincrement=False),n('default_allocation',0),n('default_daily_limit',50000),n('max_concurrent',2),n('requests_per_minute',10),n('global_daily_limit',0),n('enforcement_enabled',0),CheckConstraint('id=1'),CheckConstraint('default_allocation >= 0 AND default_daily_limit >= 0 AND max_concurrent > 0 AND requests_per_minute > 0 AND global_daily_limit >= 0'),CheckConstraint('enforcement_enabled IN (0,1)'))
    l=table('admin_audit_logs',ident(),fk('actor_id'),fk('target_user_id',nullable=True),t('action'),t('details'),t('created_at'))
    Index('idx_nx_token_res_owner_status',r.c.user_id,r.c.status)
    Index('idx_nx_token_tx_owner_date',tr.c.user_id,tr.c.created_at)
    Index('idx_nx_token_req_pending',q.c.user_id,unique=True,postgresql_where=q.c.status=='pending',sqlite_where=q.c.status=='pending')
    Index('idx_nx_token_audit_date',l.c.created_at)
    e=table('token_daily_extensions',fk('user_id',primary_key=True),Column('day_ist',Text,primary_key=True),n('extra_tokens',0),CheckConstraint('extra_tokens >= 0 AND extra_tokens <= 1000000000000'))
    dq=table('token_daily_requests',ident(),fk('user_id'),t('day_ist'),n('requested_tokens'),t('reason'),t('status'),n('approved_tokens',0),fk('reviewed_by',nullable=True),t('created_at'),t('reviewed_at',True),CheckConstraint('requested_tokens > 0 AND approved_tokens >= 0 AND approved_tokens <= requested_tokens'),CheckConstraint("status IN ('pending','approved','rejected')"))
    Index('idx_nx_daily_request_pending',dq.c.user_id,dq.c.day_ist,unique=True,postgresql_where=dq.c.status=='pending',sqlite_where=dq.c.status=='pending')
    return m,[a,r,tr,q,p,l,e,dq]


def migrate(conn, apply=False):
    dialect=conn.dialect.name
    if dialect not in ('sqlite','postgresql'): raise RuntimeError('Unsupported database')
    if dialect=='postgresql':
        if tuple(conn.execute(text('SELECT current_database(), current_user')).one()) != ('search_ai_pro','search_ai_user'):
            raise RuntimeError('Unexpected PostgreSQL target')
    m,tables=metadata_for(dialect)
    schema=m.schema
    i=inspect(conn)
    names=set(i.get_table_names(schema=schema))
    if 'users' not in names or not {'id','email','is_admin'}.issubset({c['name'] for c in i.get_columns('users',schema=schema)}):
        raise RuntimeError('Existing users schema missing')
    expected={t.name for t in tables}
    found=names & expected
    base={t.name for t in tables[:6]}
    extra=expected-base
    if found and found not in (base,expected): raise RuntimeError('Partial token schema exists; manual review required')
    if found:
        for t in tables:
            if t.name in found and {c['name'] for c in i.get_columns(t.name,schema=schema)} != set(t.columns.keys()):
                raise RuntimeError('Existing token schema differs: '+t.name)
        if found==expected:
            print('All eight token tables already exist; no changes made.')
            return
        if not apply:
            print('Preflight passed: two additive daily extension tables planned; no writes.')
            return
        m.create_all(conn,tables=[t for t in tables if t.name in extra],checkfirst=False)
        print('Two daily extension tables created; existing records and policy unchanged.')
        return
    print('Existing users:',conn.execute(text('SELECT count(*) FROM users')).scalar_one())
    if not apply:
        print('Preflight passed. Eight new tables planned; no writes.')
        return
    m.create_all(conn,tables=tables,checkfirst=False)
    policy=next(t for t in tables if t.name=='token_policy')
    conn.execute(policy.insert().values(id=1))
    print('Eight token tables created; enforcement disabled. Existing rows unchanged.')
