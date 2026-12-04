"""Authenticated media delivery; callers must authorize the record first."""
import mimetypes
import os

from flask import abort, send_from_directory


def send_evidence(folder, filename):
    if not filename or filename != os.path.basename(filename) or '\\' in filename:
        abort(404)
    root = os.path.realpath(folder)
    target = os.path.realpath(os.path.join(root, filename))
    try:
        if os.path.commonpath([root, target]) != root or not os.path.isfile(target):
            abort(404)
    except ValueError:
        abort(404)
    mime = mimetypes.guess_type(filename)[0] or 'application/octet-stream'
    inline = mime in {
        'image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/avif', 'image/bmp',
        'video/mp4', 'video/webm', 'video/ogg', 'video/quicktime',
    }
    # Werkzeug streams files and handles HEAD, Range, ETag and Last-Modified.
    response = send_from_directory(root, filename, conditional=True, etag=True,
                                   max_age=0, as_attachment=not inline, mimetype=mime)
    response.headers['Cache-Control'] = 'private, no-cache, max-age=0, must-revalidate'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    if not inline:
        response.headers['Content-Security-Policy'] = "sandbox; default-src 'none'"
    response.vary.add('Cookie')
    return response
