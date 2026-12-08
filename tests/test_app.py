import os
import sqlite3
import tempfile

import pytest
from werkzeug.security import generate_password_hash

# Skip the import-time SQLite migration and point the app at a disposable path
# while importing, so collection cannot touch a configured database.
_import_test_directory = tempfile.TemporaryDirectory(prefix='search-ai-app-import-')
_import_test_database = os.path.join(_import_test_directory.name, 'bootstrap.db')
_environment = {
    name: os.environ.get(name)
    for name in ('DATABASE_ENGINE', 'DATABASE_PATH', 'FLASK_SECRET_KEY')
}
os.environ.update({
    'DATABASE_ENGINE': 'postgresql',
    'DATABASE_PATH': _import_test_database,
    'FLASK_SECRET_KEY': 'test-only-secret',
})
import app as app_module
for _name, _value in _environment.items():
    if _value is None:
        os.environ.pop(_name, None)
    else:
        os.environ[_name] = _value


@pytest.fixture
def test_users(tmp_path, monkeypatch):
    database_path = tmp_path / 'test.db'
    monkeypatch.setenv('DATABASE_ENGINE', 'sqlite')
    monkeypatch.setenv('DATABASE_PATH', str(database_path))
    monkeypatch.setattr(app_module, 'DB', database_path)
    app_module.init_db()
    with sqlite3.connect(database_path) as connection:
        connection.execute('ALTER TABLE usage ADD COLUMN agent_id TEXT')
        connection.execute('ALTER TABLE usage ADD COLUMN thinking_tokens INTEGER')

    users = {
        'alice': ('alice@example.com', 'alice-test-password'),
        'bob': ('bob@example.com', 'bob-test-password'),
    }
    with sqlite3.connect(database_path) as connection:
        for email, password in users.values():
            cursor = connection.execute(
                'INSERT INTO users(email,password_hash,created_at,is_admin) '
                'VALUES (?, ?, ?, 0)',
                (email, generate_password_hash(password), '2026-01-01T00:00:00+00:00'),
            )
            connection.execute(
                'INSERT INTO settings(user_id,model) VALUES (?, ?)',
                (cursor.lastrowid, 'gemini-3.1-flash-lite'),
            )
    return users


def login_client(email, password):
    client = app_module.app.test_client()
    client.get('/')
    with client.session_transaction() as session:
        csrf_token = session['csrf']
    response = client.post(
        '/api/login',
        json={'email': email, 'password': password},
        headers={'X-CSRF-Token': csrf_token},
    )
    assert response.status_code == 200
    return client, csrf_token


def test_login_required(test_users):
    with app_module.app.test_client() as client:
        assert client.get('/api/chats').status_code == 401


def test_direct_registration_is_forbidden(test_users):
    with app_module.app.test_client() as client:
        client.get('/')
        with client.session_transaction() as session:
            csrf_token = session['csrf']
        response = client.post(
            '/api/register',
            json={'email': 'new-user@example.com', 'password': 'strong-password-123'},
            headers={'X-CSRF-Token': csrf_token},
        )
        assert response.status_code == 403
        assert response.json['error'] == 'Create your account using Google verification first.'


def test_settings_chats_usage_export_and_logout(test_users):
    email, password = test_users['alice']
    client, csrf_token = login_client(email, password)
    assert client.get('/api/me').json['authenticated']

    settings = client.get('/api/settings')
    assert settings.status_code == 200
    assert settings.json['theme'] == 'dark'
    assert client.put(
        '/api/settings',
        json={
            'model': settings.json['model'],
            'theme': 'light',
            'instructions': 'Test-only assistant instructions',
        },
        headers={'X-CSRF-Token': csrf_token},
    ).status_code == 200
    updated_settings = client.get('/api/settings')
    assert updated_settings.json['theme'] == 'light'
    assert updated_settings.json['instructions'] == 'Test-only assistant instructions'

    response = client.post('/api/chats', json={}, headers={'X-CSRF-Token': csrf_token})
    assert response.status_code == 201
    chat_id = response.json['id']
    assert client.get('/api/chats/' + str(chat_id)).status_code == 200
    assert client.patch(
        '/api/chats/' + str(chat_id),
        json={'title': 'Renamed test chat'},
        headers={'X-CSRF-Token': csrf_token},
    ).status_code == 200

    # Chat history requires a message; matching a renamed but empty chat is insufficient.
    history = client.get('/api/chats?q=Renamed%20test%20chat')
    assert history.status_code == 200
    assert history.json == []

    assert client.get('/api/usage').status_code == 200
    assert client.get('/api/admin/stats').status_code == 403
    assert client.get('/api/chats/' + str(chat_id) + '/export.pdf').status_code == 200
    assert client.post('/api/logout', headers={'X-CSRF-Token': csrf_token}).status_code == 200
    assert client.get('/api/chats/' + str(chat_id)).status_code == 401


def test_users_cannot_access_each_others_private_chats(test_users):
    alice, alice_csrf = login_client(*test_users['alice'])
    response = alice.post('/api/chats', json={}, headers={'X-CSRF-Token': alice_csrf})
    assert response.status_code == 201
    chat_id = response.json['id']

    # Give the chat content so it would otherwise appear in Alice's searchable history.
    with sqlite3.connect(app_module.DB) as connection:
        connection.execute(
            'INSERT INTO messages(chat_id,role,content,created_at) VALUES (?, ?, ?, ?)',
            (chat_id, 'user', 'private marker', '2026-01-01T00:00:00+00:00'),
        )
    alice_history = alice.get('/api/chats?q=private%20marker')
    assert alice_history.status_code == 200
    assert [chat['id'] for chat in alice_history.json] == [chat_id]

    bob, _ = login_client(*test_users['bob'])
    assert bob.get('/api/chats/' + str(chat_id)).status_code == 404
    bob_history = bob.get('/api/chats?q=private%20marker')
    assert bob_history.status_code == 200
    assert bob_history.json == []
