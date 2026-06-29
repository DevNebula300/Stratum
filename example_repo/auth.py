"""Top-level auth entrypoints wiring tokens + roles together."""

from tokens import decode_token
from roles import require_admin, current_user
from cache import get_cache


def authorize_admin_request(token):
    payload = decode_token(token)
    require_admin(payload)
    return current_user(payload)


def cached_authorize(token):
    cache = get_cache()
    key = token["user_id"]
    hit = cache.get(key)
    if hit is not None:
        return hit
    result = authorize_admin_request(token)
    cache.set(key, result)
    return result
