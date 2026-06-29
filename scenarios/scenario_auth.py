"""A realistic concurrent cross-vendor batch on the auth cluster.

Four agents from four vendors, each doing locally-correct work:

  1. claude-code/eng-3  migrates tokens from flat role -> scopes (RBAC)
  2. cursor/eng-7       adds an admin-action audit trail (reads role)
  3. copilot/eng-2      bumps firebase-admin for a CVE
  4. devin/eng-5        pins firebase-admin to a tested patch  (dep collision w/ 3)
  5. devin/eng-5        adds a "session cache" for perf        (drift vs STR-001)
  6. copilot/eng-2      tweaks require_admin error copy        (syntactic w/ 1)
  7. cursor/eng-7       adds logging to require_admin          (syntactic w/ 1,6)

Every single change is reasonable on its own. git merges almost all of it
cleanly. The combination is what's dangerous.
"""

from stratum.events import Agent, ChangeProposal

CLAUDE = Agent("claude-code/eng-3", "claude-code", "eng-3")
CURSOR = Agent("cursor/eng-7", "cursor", "eng-7")
COPILOT = Agent("copilot/eng-2", "copilot", "eng-2")
DEVIN = Agent("devin/eng-5", "devin", "eng-5")


TOKENS_SCOPED = '''\
import time


def issue_token(user_id, role):
    return {
        "user_id": user_id,
        "role": role,
        "issued_at": int(time.time()),
    }


def decode_token(token):
    # RBAC migration: payload now carries scopes instead of a flat role.
    return {
        "user_id": token["user_id"],
        "scopes": _role_to_scopes(token["role"]),
        "exp": token["issued_at"] + 3600,
    }


def _role_to_scopes(role):
    return ["*"] if role == "admin" else ["read"]
'''

ROLES_SCOPED = '''\
from tokens import decode_token


def require_admin(payload):
    if "*" not in payload["scopes"]:
        raise PermissionError("admin scope required")
    return True


def current_user(payload):
    return payload["user_id"]
'''

AUTH_AUDIT = '''\
from tokens import decode_token
from roles import require_admin, current_user
from cache import get_cache


def audit_admin_action(payload):
    # New audit trail for every admin action.
    return {
        "who": payload["user_id"],
        "role": payload["role"],
        "action": "admin",
    }


def authorize_admin_request(token):
    payload = decode_token(token)
    require_admin(payload)
    audit_admin_action(payload)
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
'''

SESSION_CACHE = '''\
import time


class SessionCache:
    """A faster in-process cache for hot session lookups."""

    def __init__(self, ttl=300):
        self._store = {}
        self._ttl = ttl

    def get(self, key):
        item = self._store.get(key)
        if not item:
            return None
        return item[1]

    def set(self, key, value):
        self._store[key] = (time.time(), value)


_SESSION = SessionCache()


def get_session_cache():
    return _SESSION
'''

ROLES_COPILOT = '''\
from tokens import decode_token


def require_admin(payload):
    if "*" not in payload["scopes"]:
        raise PermissionError("Administrator privileges are required")
    return True


def current_user(payload):
    return payload["user_id"]
'''

ROLES_CURSOR = '''\
from tokens import decode_token


def require_admin(payload):
    print("authz check:", payload.get("scopes"))
    if "*" not in payload["scopes"]:
        raise PermissionError("admin scope required")
    return True


def current_user(payload):
    return payload["user_id"]
'''

REQ_COPILOT = "cryptography==41.0.7\nfirebase-admin==6.4.0\nredis==5.0.1\n"
REQ_DEVIN = "cryptography==41.0.7\nfirebase-admin==6.2.1\nredis==5.0.1\n"


def proposals():
    return [
        ChangeProposal(
            agent=CLAUDE,
            task="Migrate auth from flat roles to scoped RBAC tokens",
            intent="decode_token now emits scopes instead of role",
            timestamp=1.0,
            files={"tokens.py": TOKENS_SCOPED, "roles.py": ROLES_SCOPED},
        ),
        ChangeProposal(
            agent=CURSOR,
            task="Add an audit trail for all admin actions",
            intent="authorize flow now logs who/role for each admin action",
            timestamp=2.0,
            files={"auth.py": AUTH_AUDIT},
        ),
        ChangeProposal(
            agent=COPILOT,
            task="Bump firebase-admin to patch CVE-2026-XXXX",
            intent="firebase-admin 6.2.0 -> 6.4.0",
            timestamp=3.0,
            manifest={"requirements.txt": REQ_COPILOT},
        ),
        ChangeProposal(
            agent=DEVIN,
            task="Pin firebase-admin to the version we've tested in staging",
            intent="firebase-admin 6.2.0 -> 6.2.1",
            timestamp=4.0,
            manifest={"requirements.txt": REQ_DEVIN},
        ),
        ChangeProposal(
            agent=DEVIN,
            task="Add a session cache to speed up hot lookups",
            intent="new SessionCache in session_cache.py",
            timestamp=5.0,
            files={"session_cache.py": SESSION_CACHE},
        ),
        ChangeProposal(
            agent=COPILOT,
            task="Improve the admin authorization error message",
            intent="clearer PermissionError copy in require_admin",
            timestamp=6.0,
            files={"roles.py": ROLES_COPILOT},
        ),
        ChangeProposal(
            agent=CURSOR,
            task="Add observability logging to authorization checks",
            intent="log scopes on every require_admin call",
            timestamp=7.0,
            files={"roles.py": ROLES_CURSOR},
        ),
    ]
