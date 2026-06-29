"""Token issuing / decoding for the auth subsystem.

This is the *producer* of the session payload object that the rest of the
auth cluster consumes. The shape of the dict returned by ``decode_token``
is, in effect, an undocumented contract that ``roles.py`` and ``auth.py``
depend on.
"""

import time


def issue_token(user_id, role):
    return {
        "user_id": user_id,
        "role": role,
        "issued_at": int(time.time()),
    }


def decode_token(token):
    return {
        "user_id": token["user_id"],
        "role": token["role"],
        "exp": token["issued_at"] + 3600,
    }
