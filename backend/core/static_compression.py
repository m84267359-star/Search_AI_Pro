"""Compress public static assets only; never buffer dynamic streams."""
import gzip
from pathlib import Path
from flask import request

SUFFIXES = {'.js', '.mjs', '.css', '.svg'}
MIN_BYTES = 1024
MAX_BYTES = 16 * 1024 * 1024


def register_static_compression(app):
    @app.after_request
    def compress_static(response):
        if request.endpoint != 'static' or request.method not in ('GET', 'HEAD'):
            return response
        if Path(request.view_args.get('filename', '')).suffix.lower() not in SUFFIXES:
            return response
        if (response.cache_control.no_store or response.cache_control.private
                or response.cache_control.no_transform
                or response.headers.get('Content-Disposition', '').lower().startswith('attachment')):
            return response
        if response.status_code not in (200, 206, 304):
            return response
        response.vary.add('Accept-Encoding')
        # A weak validator can describe equivalent encoded representations.
        etag, weak = response.get_etag()
        if etag and response.status_code != 206:
            response.set_etag(etag, weak=True)
        if (request.method != 'GET' or response.status_code != 200
                or 'Range' in request.headers or 'Content-Encoding' in response.headers
                or 'Content-Range' in response.headers):
            return response
        accepted = request.accept_encodings
        if accepted['gzip'] <= 0 or accepted['identity'] > accepted['gzip']:
            return response
        size = response.content_length
        if size is None or not MIN_BYTES <= size <= MAX_BYTES:
            return response
        # Flask static files use a file wrapper; close it after reading.
        original = response.response
        response.direct_passthrough = False
        try:
            data = response.get_data()
        finally:
            close = getattr(original, 'close', None)
            if close:
                close()
        encoded = gzip.compress(data, compresslevel=4, mtime=0)
        if len(encoded) < len(data):
            response.set_data(encoded)
            response.headers['Content-Encoding'] = 'gzip'
            response.headers.pop('Accept-Ranges', None)
        return response
