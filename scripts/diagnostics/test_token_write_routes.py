import sys
import sqlite3
import tempfile
import unittest
import secrets

from pathlib import Path
from contextlib import closing
from functools import wraps
from unittest.mock import patch

from flask import Flask, jsonify, request, session
from flask_login import LoginManager, UserMixin
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import text

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / 'backend')
)

from database.database_backend import database_session
from database.token_schema import migrate
from services.token_admin import TokenAdminService
from services.token_routes import register_token_routes
from services.token_write_routes import register_token_write_routes


class TestUser(UserMixin):
    def __init__(self, uid):
        self.id = str(uid)
        self.is_admin = uid == 3


class TokenWriteRouteTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.path = Path(self.tmp.name) / 'token_write.db'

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

        self.app = Flask(__name__)

        self.app.config.update(
            TESTING=True,
            SECRET_KEY='isolated-test-key',
            RATELIMIT_ENABLED=False
        )

        self.manager = LoginManager(self.app)
        self.manager.session_protection = None

        @self.manager.user_loader
        def load_user(uid):
            return TestUser(int(uid)) if uid in ('1','2','3') else None

        @self.manager.unauthorized_handler
        def unauthorized():
            return jsonify(error='Please log in'), 401

        def csrf_required(fn):
            @wraps(fn)
            def wrapped(*args, **kwargs):
                expected = session.get('csrf')
                supplied = request.headers.get(
                    'X-CSRF-Token', ''
                )

                if (
                    not expected
                    or not secrets.compare_digest(
                        supplied.encode('utf-8'),
                        expected.encode('utf-8')
                    )
                ):
                    return jsonify(error='Invalid CSRF'), 403

                return fn(*args, **kwargs)

            return wrapped

        self.limiter = Limiter(
            get_remote_address,
            app=self.app,
            storage_uri='memory://'
        )

        register_token_routes(self.app, self.limiter)

        register_token_write_routes(
            self.app, self.limiter, csrf_required
        )

        def isolated_session(**kwargs):
            return database_session(
                **self.options, **kwargs
            )

        mocks = [
            patch(
                'services.token_routes.database_session',
                side_effect=isolated_session
            ),
            patch(
                'services.token_write_routes.database_session',
                side_effect=isolated_session
            ),
            patch(
                'services.token_write_routes.TokenAdminService',
                return_value=self.service
            )
        ]

        for mock in mocks:
            mock.start()
            self.addCleanup(mock.stop)

        self.client = self.app.test_client()

        self.headers = {
            'X-CSRF-Token': 'test-csrf-token'
        }

    def login(self, uid):
        with self.client.session_transaction() as s:
            s.clear()
            s['_user_id'] = str(uid)
            s['_fresh'] = True
            s['csrf'] = 'test-csrf-token'

    def post(self, endpoint, data=None):
        return self.client.post(
            endpoint,
            json=data if data is not None else {},
            headers=self.headers
        )

    def account(self, uid):
        with database_session(
            read_only=True, **self.options
        ) as conn:
            row = conn.execute(text(
                'SELECT * FROM token_accounts WHERE user_id=:uid'
            ), {'uid': uid}).mappings().first()

            return dict(row) if row else None

    def test_daily_request_approval_and_balance(self):
        self.service.initialize_account(3,1)
        self.login(1)
        r=self.post('/api/tokens/daily-requests',{'amount':10000,'reason':'test'})
        self.assertEqual(r.status_code,201)
        rid=r.get_json()['id']
        self.login(2)
        self.assertEqual(self.client.get('/api/tokens/daily-requests').get_json()['requests'],[])
        self.assertEqual(self.post('/api/admin/tokens/daily-requests/'+rid+'/decision',{'approved':True}).status_code,403)
        self.login(3)
        self.assertEqual(self.post('/api/admin/tokens/daily-requests/'+rid+'/decision',{'approved':True,'amount':6000}).status_code,200)
        self.login(1)
        b=self.client.get('/api/tokens/balance').get_json()
        self.assertEqual(b['allocated'],56000)
        self.assertEqual(b['base_daily_limit'],50000)
        self.assertEqual(b['temporary_daily_tokens'],6000)
        self.assertEqual(b['effective_daily_limit'],56000)

    def test_daily_grant_and_revoke_csrf(self):
        self.service.initialize_account(3,1)
        self.login(3)
        body={'user_id':1,'amount':10000,'reason':'test'}
        self.assertEqual(self.client.post('/api/admin/tokens/daily-grant',json=body).status_code,403)
        self.assertEqual(self.post('/api/admin/tokens/daily-grant',body).status_code,200)
        body['amount']=3000
        r=self.post('/api/admin/tokens/daily-revoke',body)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.get_json()['temporary_daily_tokens'],7000)
        self.assertEqual(self.account(1)['daily_limit'],50000)
        self.assertEqual(self.account(1)['allocated'],0)

    def test_unauthenticated_write_denied(self):
        response = self.post(
            '/api/tokens/daily-requests',
            {'amount': 10000, 'reason': 'Test'}
        )

        self.assertEqual(response.status_code, 401)

    def test_missing_csrf_denied(self):
        self.login(1)

        response = self.client.post(
            '/api/tokens/daily-requests',
            json={'amount': 10000, 'reason': 'Test'}
        )

        self.assertEqual(response.status_code, 403)

    def test_invalid_csrf_denied(self):
        self.login(3)

        response = self.client.post(
            '/api/admin/tokens/daily-grant',
            json={
                'user_id': 1,
                'amount': 10000,
                'reason': 'Test'
            },
            headers={'X-CSRF-Token': 'invalid'}
        )

        self.assertEqual(response.status_code, 403)
        self.assertIsNone(self.account(1))

    def test_normal_user_admin_denial(self):
        self.login(1)

        endpoints = [
            '/api/admin/tokens/daily-grant',
            '/api/admin/tokens/daily-revoke',
            '/api/admin/tokens/users/2/initialize',
            '/api/admin/tokens/daily-requests/test/decision'
        ]

        for endpoint in endpoints:
            self.assertEqual(
                self.post(endpoint).status_code, 403
            )

        for endpoint in [
            '/api/admin/tokens/daily-requests',
            '/api/admin/tokens/audit'
        ]:
            self.assertEqual(
                self.client.get(endpoint).status_code, 403
            )

        response = self.client.patch(
            '/api/admin/tokens/users/2',
            json={'daily_limit': 100000},
            headers=self.headers
        )

        self.assertEqual(response.status_code, 403)
        self.assertIsNone(self.account(2))

    def test_initialize_account(self):
        self.login(3)

        response = self.post(
            '/api/admin/tokens/users/1/initialize'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()['account']['allocated'],
            0
        )

    def test_grant_tokens(self):
        self.login(3)

        response = self.post(
            '/api/admin/tokens/daily-grant',
            {
                'user_id': 1,
                'amount': 25000,
                'reason': 'Additional tokens'
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['temporary_daily_tokens'],25000)
        self.assertEqual(self.account(1)['allocated'], 0)

    def test_revoke_tokens(self):
        self.login(3)
        self.service.adjust_daily_tokens(3,1,20000,'extra today')

        response = self.post(
            '/api/admin/tokens/daily-revoke',
            {
                'user_id': 1,
                'amount': 10000,
                'reason': 'Unused tokens'
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['temporary_daily_tokens'],10000)
        self.assertEqual(self.account(1)['allocated'], 0)

    def test_excessive_revocation_denied(self):
        self.login(3)
        self.service.initialize_account(3, 1)

        response = self.post(
            '/api/admin/tokens/daily-revoke',
            {
                'user_id': 1,
                'amount': 300000,
                'reason': 'Invalid revoke'
            }
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.account(1)['allocated'], 0)

    def test_update_account(self):
        self.login(3)

        response = self.client.patch(
            '/api/admin/tokens/users/1',
            json={
                'daily_limit': 75000,
                'ai_blocked': True
            },
            headers=self.headers
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.account(1)['daily_limit'], 75000)
        self.assertEqual(self.account(1)['ai_blocked'], 1)

    def test_user_token_request(self):
        self.login(1)

        response = self.post(
            '/api/tokens/daily-requests',
            {'amount': 25000, 'reason': 'Need more tokens'}
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()['status'], 'pending')
        self.assertIsNone(self.account(1))

    def test_duplicate_request_denied(self):
        self.login(1)

        data = {'amount': 25000, 'reason': 'Test'}

        self.assertEqual(
            self.post('/api/tokens/daily-requests', data).status_code,
            201
        )

        self.assertEqual(
            self.post('/api/tokens/daily-requests', data).status_code,
            409
        )

    def test_request_identity_protection(self):
        self.login(1)

        response = self.post(
            '/api/tokens/daily-requests',
            {
                'user_id': 2,
                'amount': 10000,
                'reason': 'Invalid user override'
            }
        )

        self.assertEqual(response.status_code, 400)

    def test_approve_request(self):
        self.login(1)

        result = self.post(
            '/api/tokens/daily-requests',
            {'amount': 25000, 'reason': 'Need more tokens'}
        )

        self.assertEqual(result.status_code, 201)
        rid = result.get_json()['id']

        self.login(3)

        endpoint = (
            '/api/admin/tokens/daily-requests/' + rid + '/decision'
        )

        response = self.post(
            endpoint, {'approved': True, 'amount': 15000}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.account(1)['allocated'], 0)

        response = self.post(endpoint, {'approved': True})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.account(1)['allocated'], 0)

    def test_reject_request(self):
        result = self.service.request_daily_tokens(
            1, 25000, 'Need more tokens'
        )

        self.login(3)

        response = self.post(
            '/api/admin/tokens/daily-requests/'
            + result['id'] + '/decision',
            {'approved': False}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['status'], 'rejected')
        self.assertIsNone(self.account(1))

    def test_admin_request_list(self):
        self.service.request_daily_tokens(1, 10000, 'Test request')
        self.login(3)

        response = self.client.get(
            '/api/admin/tokens/daily-requests'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            len(response.get_json()['requests']), 1
        )

    def test_audit_logs(self):
        self.service.initialize_account(3, 1)
        self.login(3)

        response = self.client.get(
            '/api/admin/tokens/audit'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            len(response.get_json()['logs']), 1
        )

    def test_invalid_payload(self):
        self.login(3)

        response = self.post(
            '/api/admin/tokens/daily-grant',
            {'user_id': 1}
        )

        self.assertEqual(response.status_code, 400)
        self.assertIsNone(self.account(1))

    def test_enforcement_unchanged(self):
        self.login(3)

        response = self.post(
            '/api/admin/tokens/users/1/initialize'
        )

        self.assertEqual(response.status_code, 200)

        with database_session(
            read_only=True, **self.options
        ) as conn:
            value = conn.execute(text(
                'SELECT enforcement_enabled '
                'FROM token_policy WHERE id=1'
            )).scalar_one()

            self.assertEqual(value, 0)


    def test_legacy_write_endpoints_retired(self):
        self.login(1)
        self.assertEqual(self.post('/api/tokens/requests',{'amount':1000,'reason':'old'}).status_code,410)
        self.login(3)
        for endpoint in ('grant','revoke'):
            self.assertEqual(self.post('/api/admin/tokens/'+endpoint,{'user_id':1,'amount':1000,'reason':'old'}).status_code,410)
        self.assertEqual(self.post('/api/admin/tokens/requests/old/decision',{'approved':True}).status_code,410)
        self.assertIsNone(self.account(1))

if __name__ == '__main__':
    unittest.main(verbosity=2)
