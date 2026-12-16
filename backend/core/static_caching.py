
from pathlib import Path
from flask import request
import re


def register_static_caching(app):

    @app.after_request
    def cache_static_assets(response):

        if request.endpoint != 'static':
            return response

        if request.method not in ('GET', 'HEAD'):
            return response

        if response.status_code not in (200, 304):
            return response

        if response.cache_control.no_store:
            return response

        if response.cache_control.private:
            return response

        if 'Set-Cookie' in response.headers:
            return response

        if 'Range' in request.headers:
            return response

        if response.headers.get(
            'Content-Disposition', ''
        ).lower().startswith('attachment'):
            return response

        filename = request.view_args.get('filename', '')
        suffix = Path(filename).suffix.lower()

        allowed = {
            '.js', '.mjs', '.css', '.svg',
            '.webp', '.png', '.jpg', '.jpeg',
            '.woff', '.woff2', '.ico'
        }

        if suffix not in allowed:
            return response

        version = request.args.get('v', '')

        if re.fullmatch(r'[A-Za-z0-9._-]{1,80}', version):
            response.cache_control.no_cache = None
            response.cache_control.public = None
            response.cache_control.private = True
            response.cache_control.max_age = 3600
            response.cache_control.must_revalidate = True

        return response
