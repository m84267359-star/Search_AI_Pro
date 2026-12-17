import sys
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from sqlalchemy import text

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / 'backend')
)

from database.database_backend import database_session
from database.token_schema import migrate
from services.token_admin import TokenAdminService, TokenAdminError


class TokenAdminTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.path = Path(self.tmp.name) / 'token_admin.db'

        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(
                'CREATE TABLE users('
                'id INTEGER PRIMARY KEY, '
                'email TEXT, is_admin INTEGER)'
            )

            conn.executemany(
                'INSERT INTO users VALUES (?, ?, ?)',
                [
                    (1, 'user1@example.invalid', 0),
                    (2, 'user2@example.invalid', 0),
                    (3, 'admin@example.invalid', 1)
                ]
            )

        self.options = {
            'engine': 'sqlite',
            'sqlite_path': self.path
        }

        with database_session(
            write_lock=True, **self.options
        ) as conn:
            migrate(conn, True)

        self.service = TokenAdminService(**self.options)

    def query(self, sql, params=None):
        with database_session(
            read_only=True, **self.options
        ) as conn:
            return [
                dict(row) for row in
                conn.execute(text(sql), params or {}).mappings()
            ]

    def account(self, uid):
        rows = self.query(
            'SELECT * FROM token_accounts WHERE user_id=:uid',
            {'uid': uid}
        )
        return rows[0] if rows else None

    def test_account_initialization(self):
        account = self.service.initialize_account(3, 1)

        self.assertEqual(account['allocated'], 0)
        self.assertEqual(account['daily_limit'], 50000)
        self.assertEqual(account['consumed'], 0)

    def test_duplicate_initialization(self):
        self.service.initialize_account(3, 1)
        self.service.initialize_account(3, 1)

        self.assertEqual(self.account(1)['allocated'], 0)

        rows = self.query(
            "SELECT * FROM token_transactions "
            "WHERE user_id=1 AND kind='grant'"
        )

        self.assertEqual(len(rows), 0)

    def test_grant_tokens(self):
        self.service.initialize_account(3, 1)

        result = self.service.adjust_daily_tokens(
            3, 1, 25000, 'Additional allocation'
        )

        self.assertEqual(result['effective_daily_limit'], 75000)
        self.assertEqual(result['temporary_daily_tokens'], 25000)

    def test_revoke_tokens(self):
        self.service.initialize_account(3, 1)

        self.service.adjust_daily_tokens(3, 1, 20000, 'Extra today')
        result = self.service.adjust_daily_tokens(3, 1, 10000, 'Unused extra', revoke=True)
        self.assertEqual(result['temporary_daily_tokens'], 10000)

    def test_excessive_revocation_denied(self):
        self.service.initialize_account(3, 1)

        with self.assertRaises(TokenAdminError):
            self.service.adjust_daily_tokens(
                3, 1, 250000, 'Invalid revoke', revoke=True
            )

        self.assertEqual(self.account(1)['allocated'], 0)

    def test_reserved_consumed_protection(self):
        from services.token_quota import TokenService
        self.service.initialize_account(3, 1)
        self.service.adjust_daily_tokens(3,1,20000,'extra')
        with database_session(write_lock=True, **self.options) as conn:
            conn.execute(text('UPDATE token_policy SET enforcement_enabled=1 WHERE id=1'))
        quota=TokenService(**self.options)
        rid=quota.reserve(1,'chat','test',60000)
        with self.assertRaises(TokenAdminError):
            self.service.adjust_daily_tokens(3,1,11000,'Invalid revoke',revoke=True)
        quota.settle(rid,60000)
        with self.assertRaises(TokenAdminError):
            self.service.adjust_daily_tokens(3,1,11000,'Invalid revoke',revoke=True)
        self.assertEqual(self.account(1)['allocated'],0)

    def test_normal_user_admin_denial(self):
        with self.assertRaises(TokenAdminError) as result:
            self.service.adjust_daily_tokens(
                1, 2, 50000, 'Unauthorized grant'
            )

        self.assertEqual(result.exception.status, 403)
        self.assertIsNone(self.account(2))

    def test_request_tokens(self):
        result = self.service.request_daily_tokens(
            1, 25000, 'Need more tokens'
        )

        self.assertEqual(result['status'], 'pending')
        self.assertEqual(result['requested_tokens'], 25000)

    def test_duplicate_request_denied(self):
        self.service.request_daily_tokens(1, 25000, 'First request')

        with self.assertRaises(TokenAdminError) as result:
            self.service.request_daily_tokens(
                1, 10000, 'Second request'
            )

        self.assertEqual(result.exception.status, 409)

    def test_approve_request(self):
        request = self.service.request_daily_tokens(
            1, 25000, 'Need more tokens'
        )

        result = self.service.decide_daily_request(
            3, request['id'], True
        )

        self.assertEqual(result['status'], 'approved')
        self.assertEqual(result['approved_tokens'], 25000)
        self.assertEqual(self.query('SELECT extra_tokens FROM token_daily_extensions WHERE user_id=1')[0]['extra_tokens'],25000)
        self.assertEqual(self.account(1)['allocated'], 0)

    def test_partial_approval(self):
        request = self.service.request_daily_tokens(
            1, 25000, 'Need more tokens'
        )

        result = self.service.decide_daily_request(
            3, request['id'], True, 10000
        )

        self.assertEqual(result['approved_tokens'], 10000)
        self.assertEqual(self.query('SELECT extra_tokens FROM token_daily_extensions WHERE user_id=1')[0]['extra_tokens'],10000)
        self.assertEqual(self.account(1)['allocated'], 0)

    def test_duplicate_approval_denied(self):
        request = self.service.request_daily_tokens(
            1, 25000, 'Need more tokens'
        )

        self.service.decide_daily_request(
            3, request['id'], True
        )

        with self.assertRaises(TokenAdminError) as result:
            self.service.decide_daily_request(
                3, request['id'], True
            )

        self.assertEqual(result.exception.status, 409)
        self.assertEqual(self.account(1)['allocated'], 0)

    def test_reject_request(self):
        request = self.service.request_daily_tokens(
            1, 25000, 'Need more tokens'
        )

        result = self.service.decide_daily_request(
            3, request['id'], False
        )

        self.assertEqual(result['status'], 'rejected')
        self.assertEqual(result['approved_tokens'], 0)
        self.assertIsNone(self.account(1))

    def test_self_approval_denied(self):
        request = self.service.request_daily_tokens(
            3, 25000, 'Admin request'
        )

        with self.assertRaises(TokenAdminError) as result:
            self.service.decide_daily_request(
                3, request['id'], True
            )

        self.assertEqual(result.exception.status, 403)

    def test_update_daily_limit(self):
        result = self.service.update_account(
            3, 1, {'daily_limit': 75000}
        )

        self.assertEqual(result['daily_limit'], 75000)

    def test_block_unblock_ai(self):
        self.service.update_account(
            3, 1, {'ai_blocked': True}
        )

        self.assertEqual(self.account(1)['ai_blocked'], 1)

        self.service.update_account(
            3, 1, {'ai_blocked': False}
        )

        self.assertEqual(self.account(1)['ai_blocked'], 0)

    def test_separate_user_accounts(self):
        self.service.initialize_account(3, 1)
        self.service.initialize_account(3, 2)

        self.service.adjust_daily_tokens(
            3, 1, 25000, 'Additional allocation'
        )

        self.assertEqual(self.account(1)['allocated'], 0)
        self.assertEqual(self.account(2)['allocated'], 0)
        self.assertEqual(self.query('SELECT user_id,extra_tokens FROM token_daily_extensions'),[{'user_id':1,'extra_tokens':25000}])

    def test_audit_logging(self):
        self.service.initialize_account(3, 1)

        self.service.adjust_daily_tokens(
            3, 1, 25000, 'Additional allocation'
        )

        rows = self.query(
            'SELECT * FROM admin_audit_logs'
        )

        self.assertEqual(len(rows), 2)
        self.assertTrue(
            all(row['actor_id'] == 3 for row in rows)
        )

        self.assertEqual(
            {row['action'] for row in rows},
            {'initialize_account', 'daily_extension_grant'}
        )

    def test_enforcement_unchanged(self):
        self.service.initialize_account(3, 1)

        self.service.adjust_daily_tokens(
            3, 1, 25000, 'Additional allocation'
        )

        policy = self.query(
            'SELECT * FROM token_policy WHERE id=1'
        )[0]

        self.assertEqual(policy['enforcement_enabled'], 0)


    def test_legacy_permanent_writes_retired(self):
        for call in (lambda: self.service.adjust_tokens(3,1,1000,'old'),
                     lambda: self.service.request_tokens(1,1000,'old'),
                     lambda: self.service.decide_request(3,'old',True)):
            with self.assertRaises(TokenAdminError) as err: call()
            self.assertEqual(err.exception.status,410)
        self.assertIsNone(self.account(1))

if __name__ == '__main__':
    unittest.main(verbosity=2)
