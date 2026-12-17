"""Isolated SQLite tests; never connects to the configured application DB."""
import sys, sqlite3, tempfile, unittest
from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from sqlalchemy import text, inspect
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'backend'))
from database.database_backend import database_session
from database.token_schema import migrate, metadata_for
from services.token_quota import TokenService, QuotaDenied
from services.token_admin import TokenAdminService, TokenAdminError

class DailyExtensionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'isolated.db'
        with closing(sqlite3.connect(path)) as c,c:
            c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,email TEXT,is_admin INTEGER)')
            c.executemany('INSERT INTO users VALUES (?,?,?)',[(1,'one@example.invalid',0),(2,'two@example.invalid',0),(3,'admin@example.invalid',1)])
        self.opts=dict(engine='sqlite',sqlite_path=path)
        # Reproduce the existing six-table installation before migration.
        with database_session(write_lock=True,**self.opts) as c:
            m,tables=metadata_for('sqlite'); m.create_all(c,tables=tables[:6]); c.execute(tables[4].insert().values(id=1))
            c.execute(text('UPDATE token_policy SET enforcement_enabled=1 WHERE id=1'))
        self.admin=TokenAdminService(**self.opts); self.quota=TokenService(**self.opts)
        self.admin.initialize_account(3,1); self.admin.initialize_account(3,2)
        with database_session(write_lock=True,**self.opts) as c:
            c.execute(text('UPDATE token_accounts SET allocated=200000,daily_limit=5000'))
            for uid in (1,2):
                self.admin._transaction(c,uid,3,'grant',200000,'historical welcome',self.admin._now())
        with database_session(read_only=True,**self.opts) as c:
            migrate(c,False); self.assertNotIn('token_daily_extensions',inspect(c).get_table_names())
        with database_session(write_lock=True,**self.opts) as c: migrate(c,True); migrate(c,True)
        self.dt=datetime(2026,12,17,18,29,59,tzinfo=timezone.utc)
        self.clock(self.dt)
    def clock(self,dt):
        # Freeze both services to exactly the same UTC instant.
        for mod in ('services.token_quota','services.token_admin'):
            p=patch(mod+'.datetime',wraps=datetime); mock=p.start(); mock.now.return_value=dt; self.addCleanup(p.stop)
    def account(self,uid=1):
        with database_session(read_only=True,**self.opts) as c:
            return dict(c.execute(text('SELECT * FROM token_accounts WHERE user_id=:u'),dict(u=uid)).mappings().one())
    def test_migration_preserves_records(self):
        self.assertEqual(self.account()['allocated'],200000);self.assertEqual(self.account()['daily_limit'],5000)
        with database_session(read_only=True,**self.opts) as c:
            self.assertEqual(c.execute(text('SELECT enforcement_enabled FROM token_policy')).scalar_one(),1)
            self.assertEqual(c.execute(text('SELECT COUNT(*) FROM token_transactions')).scalar_one(),2)
    def test_grant_and_expiry(self):
        with self.assertRaisesRegex(QuotaDenied,'daily'):self.quota.reserve(1,'chat','test',6000)
        self.admin.adjust_daily_tokens(3,1,10000,'test')
        self.assertEqual(self.account()['allocated'],200000);self.assertEqual(self.account()['daily_limit'],5000)
        r=self.quota.reserve(1,'chat','test',6000);self.quota.settle(r,6000)
        self.clock(self.dt+timedelta(seconds=1))
        with self.assertRaisesRegex(QuotaDenied,'daily'):self.quota.reserve(1,'chat','test',6000)
        self.assertEqual(self.account()['consumed'],6000)
        self.assertIsNotNone(self.quota.reserve(1,'chat','test',5000))
    def test_request_approval_and_isolation(self):
        req=self.admin.request_daily_tokens(1,10000,'test')
        with self.assertRaises(TokenAdminError):self.admin.request_daily_tokens(1,1,'duplicate')
        self.admin.decide_daily_request(3,req['id'],True,6000)
        with self.assertRaises(TokenAdminError):self.admin.decide_daily_request(3,req['id'],True)
        with self.assertRaises(QuotaDenied):self.quota.reserve(2,'chat','test',6000)
        self.assertIsNotNone(self.quota.reserve(1,'chat','test',11000));self.assertEqual(self.account()['allocated'],200000)
    def test_expired_request(self):
        req=self.admin.request_daily_tokens(1,10000,'test');self.clock(self.dt+timedelta(seconds=1))
        with self.assertRaisesRegex(TokenAdminError,'expired'):self.admin.decide_daily_request(3,req['id'],True)
        self.admin.request_daily_tokens(1,10000,'new day')
    def test_revoke_protects_pending(self):
        self.admin.adjust_daily_tokens(3,1,10000,'test');r=self.quota.reserve(1,'chat','test',12000)
        with self.assertRaises(TokenAdminError):self.admin.adjust_daily_tokens(3,1,4000,'test',True)
        self.quota.settle(r,6000);self.admin.adjust_daily_tokens(3,1,9000,'test',True)
        with self.assertRaises(TokenAdminError):self.admin.adjust_daily_tokens(3,1,1,'test',True)
    def test_historical_balance_does_not_restrict_daily_tokens(self):
        with database_session(write_lock=True,**self.opts) as c:
            c.execute(text('UPDATE token_accounts SET allocated=0,consumed=999999 WHERE user_id=1'))
        rid=self.quota.reserve(1,'chat','test',5000)
        self.quota.settle(rid,5000)
        with self.assertRaisesRegex(QuotaDenied,'daily'):self.quota.reserve(1,'chat','test',1)
        self.admin.adjust_daily_tokens(3,1,1000,'extra today')
        rid=self.quota.reserve(1,'chat','test',1000);self.quota.settle(rid,1000)
        self.assertEqual(self.account()['allocated'],0)
        self.assertEqual(self.account()['consumed'],1005999)
        self.clock(self.dt+timedelta(seconds=1))
        with database_session(read_only=True,**self.opts) as c:
            snapshot=TokenService._daily_snapshot(c,1,5000,self.dt+timedelta(seconds=1))
            self.assertEqual((snapshot['consumed'],snapshot['reserved'],snapshot['available']),(0,0,5000))
    def test_pending_reservation_across_midnight(self):
        rid=self.quota.reserve(1,'chat','test',4000)
        next_day=self.dt+timedelta(seconds=1)
        self.clock(next_day)
        with database_session(read_only=True,**self.opts) as c:
            snap=TokenService._daily_snapshot(c,1,5000,next_day)
            self.assertEqual((snap['consumed'],snap['reserved'],snap['available']),(0,4000,1000))
        with self.assertRaisesRegex(QuotaDenied,'daily'):self.quota.reserve(1,'chat','test',1001)
        self.quota.settle(rid,2000)
        with database_session(read_only=True,**self.opts) as c:
            snap=TokenService._daily_snapshot(c,1,5000,next_day)
            self.assertEqual((snap['consumed'],snap['reserved'],snap['available']),(0,0,5000))
    def test_first_daily_approval_initializes_without_welcome(self):
        with database_session(write_lock=True,**self.opts) as c:
            c.execute(text("INSERT INTO users VALUES (4,'four@example.invalid',0)"))
        req=self.admin.request_daily_tokens(4,1000,'extra')
        self.admin.decide_daily_request(3,req['id'],True)
        self.assertEqual(self.account(4)['allocated'],0)
        with database_session(read_only=True,**self.opts) as c:
            self.assertEqual(c.execute(text('SELECT COUNT(*) FROM token_transactions WHERE user_id=4')).scalar_one(),0)
            self.assertEqual(TokenService._daily_snapshot(c,4,50000,self.dt)['available'],51000)
    def test_permissions_and_rejection(self):
        with self.assertRaises(TokenAdminError):self.admin.adjust_daily_tokens(1,2,10000,'test')
        req=self.admin.request_daily_tokens(1,10000,'test')
        with self.assertRaises(TokenAdminError):self.admin.decide_daily_request(1,req['id'],True)
        self.admin.decide_daily_request(3,req['id'],False)
        with self.assertRaises(QuotaDenied):self.quota.reserve(1,'chat','test',6000)
        with database_session(read_only=True,**self.opts) as c:
            self.assertEqual(c.execute(text("SELECT COUNT(*) FROM admin_audit_logs WHERE action='daily_request_rejected'")).scalar_one(),1)
