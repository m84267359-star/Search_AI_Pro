import gzip
from flask import Flask, Response
from backend.core.static_compression import register_static_compression


def test_static_compression(tmp_path):
    body = b'const example = 123;\n' * 300
    (tmp_path / 'test.js').write_bytes(body)
    (tmp_path / 'test.png').write_bytes(body)
    app = Flask(__name__, static_folder=str(tmp_path), static_url_path='/static')
    register_static_compression(app)

    @app.get('/api/private')
    def private():
        return Response(body, mimetype='application/json', headers={'Cache-Control': 'no-store'})

    @app.get('/events')
    def events():
        return Response(iter([b'data: hello\n\n']), mimetype='text/event-stream')

    client = app.test_client()
    headers = {'Accept-Encoding': 'gzip'}
    r = client.get('/static/test.js', headers=headers)
    assert r.status_code == 200
    assert r.headers['Content-Encoding'] == 'gzip'
    assert gzip.decompress(r.data) == body
    assert len(r.data) < len(body)
    assert 'Accept-Encoding' in r.vary
    assert int(r.headers['Content-Length']) == len(r.data)
    etag = r.headers['ETag']
    assert client.get('/static/test.js', headers={**headers, 'If-None-Match': etag}).status_code == 304
    for h in ({}, {'Accept-Encoding': 'gzip;q=0'}, {'Accept-Encoding': 'gzip;q=0.2, identity;q=1'}):
        r = client.get('/static/test.js', headers=h)
        assert 'Content-Encoding' not in r.headers
        assert r.data == body
    r = client.get('/static/test.js', headers={**headers, 'Range': 'bytes=0-9'})
    assert r.status_code == 206 and r.data == body[:10]
    assert 'Content-Encoding' not in r.headers
    for path in ('/static/test.png', '/api/private', '/events'):
        r = client.get(path, headers=headers)
        assert 'Content-Encoding' not in r.headers
