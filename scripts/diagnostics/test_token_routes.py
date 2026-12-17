import sys
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, jsonify
from flask_login import LoginManager, UserMixin
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import text

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / 'backend')
)

from database.database_backend import database_session
from database.token_schema import migrate
from services.token_routes import register_token_routes
from services.token_quota import TokenService


class TestUser(UserMixin):
    def __init__(self, uid):
        self.id = str(uid)
        self.is_admin = uid == 3


class TokenRouteTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.path = Path(self.tmp.name) / 'token_routes.db'

        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(
                'CREATE TABLE users(id INTEGER PRIMARY KEY, '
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

            policy = TokenService._policy(conn)

            from services.token_quota import _stamp
            from datetime import datetime, timezone

            TokenService._account(conn,1,policy,_stamp(datetime.now(timezone.utc)))
            conn.execute(text("""INSERT INTO token_transactions(id,user_id,kind,amount,reason,created_at)
                VALUES ('historic',1,'grant',200000,'historical welcome',:t)"""),dict(t=_stamp(datetime.now(timezone.utc))))

        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True,
            SECRET_KEY='isolated-test-key',
            RATELIMIT_ENABLED=False
        )

        manager = LoginManager(self.app)
        manager.session_protection = None

        @manager.user_loader
        def load_user(uid):
            return TestUser(int(uid)) if uid in ('1','2','3') else None

        @manager.unauthorized_handler
        def unauthorized():
            return jsonify(error='Please log in'), 401

        self.limiter = Limiter(
            get_remote_address,
            app=self.app,
            storage_uri='memory://'
        )

        register_token_routes(self.app, self.limiter)

        def isolated_session(**kwargs):
            return database_session(
                **self.options, **kwargs
            )

        mock = patch(
            'services.token_routes.database_session',
            side_effect=isolated_session
        )

        mock.start()
        self.addCleanup(mock.stop)

        self.client = self.app.test_client()

    def login(self, uid):
        with self.client.session_transaction() as session:
            session.clear()
            session['_user_id'] = str(uid)
            session['_fresh'] = True

    def test_unauthenticated_access(self):
        for endpoint in [
            '/api/tokens/balance',
            '/api/tokens/history',
            '/api/tokens/requests',
            '/api/admin/tokens/users',
            '/api/admin/tokens/policy'
        ]:
            response = self.client.get(endpoint)
            self.assertEqual(response.status_code, 401)

    def test_normal_user_admin_denial(self):
        self.login(1)

        for endpoint in [
            '/api/admin/tokens/users',
            '/api/admin/tokens/policy'
        ]:
            self.assertEqual(
                self.client.get(endpoint).status_code,
                403
            )

    def test_initialized_balance(self):
        self.login(1)
        response = self.client.get('/api/tokens/balance')

        self.assertEqual(response.status_code, 200)

        data = response.get_json()

        self.assertTrue(data['initialized'])
        self.assertEqual(data['allocated'], 50000)
        self.assertEqual(data['available'], 50000)
        self.assertEqual(data['daily_limit'], 50000)
        self.assertFalse(data['enforcement_enabled'])

    def test_uninitialized_balance(self):
        self.login(2)
        response = self.client.get('/api/tokens/balance')

        self.assertEqual(response.status_code, 200)

        data = response.get_json()

        self.assertFalse(data['initialized'])
        self.assertEqual(data['allocated'], 50000)
        self.assertEqual(data['default_allocation'], 0)

    def test_user_history_isolation(self):
        self.login(1)

        response = self.client.get('/api/tokens/history')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()['history']), 1)

        self.login(2)

        response = self.client.get(
            '/api/tokens/history?user_id=1'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['history'], [])

    def test_user_requests(self):
        self.login(1)

        response = self.client.get('/api/tokens/requests')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['requests'], [])

    def test_admin_access(self):
        self.login(3)

        response = self.client.get('/api/admin/tokens/users')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['total_users'], 3)
        self.assertEqual(
            response.get_json()['initialized_accounts'], 1
        )

        response = self.client.get('/api/admin/tokens/policy')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()['policy']['enforcement_enabled'],
            0
        )

    def test_invalid_pagination(self):
        self.login(3)

        for value in ['-1', 'abc', '1000001']:
            response = self.client.get(
                '/api/admin/tokens/users?offset=' + value
            )
            self.assertEqual(response.status_code, 400)

    def test_read_only_no_account_creation(self):
        self.login(2)

        self.client.get('/api/tokens/balance')
        self.client.get('/api/tokens/history')
        self.client.get('/api/tokens/requests')

        with database_session(
            read_only=True, **self.options
        ) as conn:
            count = conn.execute(text(
                'SELECT COUNT(*) FROM token_accounts'
            )).scalar_one()

            self.assertEqual(count, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
