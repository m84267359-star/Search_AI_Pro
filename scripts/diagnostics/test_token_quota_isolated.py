"""Standalone isolated test. Never opens the configured application database."""
import sys, tempfile, sqlite3
from contextlib import closing
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import text
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'backend'))
from database.database_backend import database_session
from database.token_schema import migrate
from services.token_quota import TokenService, QuotaDenied

def main():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'quota_test.db'
        with closing(sqlite3.connect(path)) as c,c:
            c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,email TEXT,is_admin INTEGER)')
            c.executemany('INSERT INTO users VALUES (?,?,0)',[(1,'one@example.invalid'),(2,'two@example.invalid')])
        opts=dict(engine='sqlite',sqlite_path=path)
        with database_session(write_lock=True,**opts) as c: migrate(c,True)
        s=TokenService(**opts)
        assert s.reserve(1,'chat','test',1000) is None
        with database_session(write_lock=True,**opts) as c:
            c.execute(text('UPDATE token_policy SET enforcement_enabled=1 WHERE id=1'))
        def attempt(_):
            try: return s.reserve(1,'chat','test',20000)
            except QuotaDenied: return None
        with ThreadPoolExecutor(max_workers=4) as pool: ids=[r for r in pool.map(attempt,range(4)) if r]
        assert len(ids)==2
        assert s.settle(ids[0],1200)['actual_tokens']==1200
        assert s.settle(ids[0],9999)['actual_tokens']==1200
        assert s.settle(ids[1])['status']=='unknown'
        r=s.reserve(1,'chat','test',1000)
        assert s.settle(r,definitely_not_sent=True)['status']=='released'
        try: s.reserve(1,'chat','test',30000)
        except QuotaDenied: pass
        else: raise AssertionError('Daily allowance not enforced')
        r=s.reserve(2,'chat','test',1000)
        s.settle(r,1500)
        with database_session(read_only=True,**opts) as c:
            a=c.execute(text('SELECT allocated,consumed,reserved FROM token_accounts WHERE user_id=1')).one()
            assert tuple(a)==(0,21200,0)
            assert c.execute(text("SELECT COUNT(*) FROM token_transactions WHERE kind='grant' AND user_id=1")).scalar_one()==0
            assert c.execute(text('SELECT consumed FROM token_accounts WHERE user_id=2')).scalar_one()==1500
        print('PASS: disabled policy, concurrent reservations, daily cap, idempotent settlement, unknown charge, release, separate accounts, no welcome grant, over-reservation accounting.')
if __name__=='__main__': main()
