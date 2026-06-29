"""Authorization checks for the auth subsystem.

Every function here is a *consumer* of the payload produced by
``tokens.decode_token``. The fields it reads off the payload are the
other half of the implicit contract.
"""

from tokens import decode_token


def require_admin(payload):
    if payload["role"] != "admin":
        raise PermissionError("admin role required")
    return True


def current_user(payload):
    return payload["user_id"]
