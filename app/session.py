"""Shared browser session and form-token checks."""
import secrets

from fastapi import HTTPException

from app.database import User


def csrf(request):
    if 'csrf' not in request.session:
        request.session['csrf'] = secrets.token_urlsafe(32)
    return request.session['csrf']


def check_csrf(request, token):
    if not token or not token.isascii() or not secrets.compare_digest(request.session.get('csrf', ''), token):
        raise HTTPException(403, 'Invalid form token. Reload the page and try again.')


def current(request, db):
    uid = request.session.get('uid')
    user = db.get(User, uid) if isinstance(uid, int) else None
    if user and user.session_version == request.session.get('version'):
        return user
    return None
