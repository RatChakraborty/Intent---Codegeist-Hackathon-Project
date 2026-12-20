"""Per-user API tokens for the endpoints that need a known caller.

TASKBOARD_API_TOKENS holds comma-separated user:token pairs, for example
"ana:<token>,ben:<token>". With no tokens configured, every caller is denied.
"""

import hmac

ENV_VAR = "TASKBOARD_API_TOKENS"
MAX_USER_LENGTH = 100


def parse_tokens(value):
    """Return [(token bytes, user)]. Error messages never include the value."""
    tokens = {}
    for entry in (value or "").split(","):
        if not entry.strip():
            continue
        user, _, token = (part.strip() for part in entry.partition(":"))
        if not user or not token or len(user) > MAX_USER_LENGTH:
            raise ValueError(
                f"{ENV_VAR}: each entry must be user:token, with a user of at most {MAX_USER_LENGTH} characters"
            )
        key = token.encode("utf-8", "surrogateescape")
        if tokens.setdefault(key, user) != user:
            raise ValueError(f"{ENV_VAR}: two users share a token")
    return list(tokens.items())


def authenticate(tokens, authorization):
    """Return the user for an "Authorization: Bearer <token>" value, or None."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    given = token.strip().encode("utf-8", "surrogateescape")
    found = None
    for known, user in tokens:
        if hmac.compare_digest(known, given):
            found = user
    return found
