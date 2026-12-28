# <img src="https://raw.githubusercontent.com/RichardOyelowo/gatevault/main/images/brown_logo.svg">

<p align="center">
  <a href="https://pypi.org/project/richard-gatevault/"><img src="https://img.shields.io/pypi/v/richard-gatevault?color=8B4513&label=pypi&style=flat-square"></a>
  <a href="https://pypi.org/project/richard-gatevault/"><img src="https://img.shields.io/pypi/pyversions/richard-gatevault?color=3776AB&style=flat-square"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-orange?style=flat-square"></a>
  <a href="https://github.com/RichardOyelowo/gatevault/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/RichardOyelowo/gatevault/ci.yml?label=CI&style=flat-square"></a>
  <a href="https://linkedin.com/in/richard-oyelowo"><img src="https://img.shields.io/badge/LinkedIn-Richard%20Oyelowo-0077B5?logo=linkedin&style=flat-square"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img src="https://img.shields.io/badge/Flask-000000?style=flat-square&logo=flask&logoColor=white">
  <img src="https://img.shields.io/badge/Django-092E20?style=flat-square&logo=django&logoColor=white">
  <img src="https://img.shields.io/badge/async%2Fawait-supported-4B8BBE?style=flat-square&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/SQLAlchemy-async-red?style=flat-square">
</p>

---

JWT tokens, bcrypt password hashing, an OAuth2 password login flow, and a decorator that protects sync and async functions. One small package, no framework dependency.

PyJWT signs tokens. bcrypt hashes passwords. Every project still has to write the login flow, the guards, and the exception mapping around them, and that wiring is where auth bugs live. gatevault is that wiring, written once and tested, with the same API whether the database layer is sync or async.

```bash
pip install richard-gatevault
```

---

## Installation

Requires Python 3.9 or newer. The only runtime dependencies are `PyJWT` and `bcrypt`.

Everything is importable from the top level:

```python
from gatevault import (
    TokenManager,
    OAuthHandler,
    GateVault,
    hash_password,
    verify_password,
)
```

---

## Quick Start

This assumes a sync database. For an async ORM, swap `login` for `async_login` and make the protected functions `async def`.

```python
import os
from gatevault import TokenManager, OAuthHandler, GateVault, hash_password
from gatevault import InvalidCredentialsError, UnauthorizedError, GuardError

# 1. Initialize once at startup
tm = TokenManager(
    secret_key=os.environ["AUTH_SECRET_KEY"],
    access_expiry_minutes=15,
    refresh_expiry_days=7
)
gate = GateVault(token_manager=tm)
oauth = OAuthHandler(token_manager=tm, get_user=lambda u: db.get_user(u))

# 2. Hash passwords at registration
hashed = hash_password(plain_password)
db.save_user(email=email, hashed_password=hashed)

# 3. Login returns tokens
tokens = oauth.login(email, password)
# {"access_token": "eyJ...", "refresh_token": "eyJ...", "token_type": "bearer"}

# 4. Protect any function with a decorator
@gate.protected
def get_profile(payload=None):
    return db.get_user(payload["user_id"])

# Works on async functions too
@gate.protected
async def get_profile_async(payload=None):
    return await db.get_user(payload["user_id"])

# 5. Call the protected function with the token
result = get_profile(token=access_token)
result = await get_profile_async(token=access_token)
```

### Choosing the right method

| Situation | Use |
|---|---|
| Sync database (Django ORM, SQLAlchemy sync) | `oauth.login(...)` |
| Async database (async SQLAlchemy, asyncpg) | `await oauth.async_login(...)` |
| Protecting a regular function | `@gate.protected` + `def` |
| Protecting an async route or function | `@gate.protected` + `async def` |

---

## Documentation

- [Guide](docs/guide.md): hashing, token management, the login flow, route protection, exception handling, and warnings, one feature at a time.
- [Framework integration](docs/integrations.md): FastAPI (sync and async), Flask, and Django wiring, plus using single pieces of the library on their own.
- [Changelog](CHANGELOG.md): what changed in each release.

---

## The Full Picture

Here is what a complete auth setup looks like end to end: registration, login, token storage, protected routes, and token refresh.

This example uses `async_login` and `async def` protected routes for an async SQLAlchemy setup. If you are using a synchronous database, replace `async_login` with `login`, `async def` protected functions with regular `def`, and remove the `async`/`await` keywords from the login route.

```python
import os
from gatevault import (
    TokenManager, OAuthHandler, GateVault,
    hash_password,
    InvalidCredentialsError, UnauthorizedError,
    TokenExpiredError, GuardError
)

# ---------------------------------------------------------------------------
# Setup: do this once at app startup
# ---------------------------------------------------------------------------

tm = TokenManager(
    secret_key=os.environ["AUTH_SECRET_KEY"],
    access_expiry_minutes=15,
    refresh_expiry_days=7
)

gate = GateVault(token_manager=tm)


# ---------------------------------------------------------------------------
# get_user: async version for use with async_login
# ---------------------------------------------------------------------------

async def get_user(username: str):
    result = await db.execute(select(User).where(User.email == username))
    return result.scalar_one_or_none()

oauth = OAuthHandler(token_manager=tm, get_user=get_user)


# ---------------------------------------------------------------------------
# Registration: hash and store the password, never store plain text
# ---------------------------------------------------------------------------

async def register(username: str, plain_password: str):
    hashed = hash_password(plain_password)
    await db.create_user(username=username, hashed_password=hashed)
    return {"message": "registered"}


# ---------------------------------------------------------------------------
# Login: uses async_login since get_user is async
# Access token goes in the response body.
# Refresh token goes in an httpOnly cookie never in the body.
# ---------------------------------------------------------------------------

async def login(username: str, password: str, response):
    try:
        tokens = await oauth.async_login(username, password)
    except (InvalidCredentialsError, UnauthorizedError):
        return {"error": "invalid credentials"}, 401

    response.set_cookie(
        key="refresh_token",
        value=tokens["refresh_token"],
        httponly=True,
        secure=True,
        samesite="strict"
    )
    return {"access_token": tokens["access_token"]}


# ---------------------------------------------------------------------------
# Protected functions: gate.protected works on both sync and async
# ---------------------------------------------------------------------------

@gate.protected
async def get_profile(payload=None):
    user_id = payload["user_id"]
    return await db.get_user(user_id)

@gate.protected
def get_orders(payload=None):
    user_id = payload["user_id"]
    return db.get_orders(user_id)


# ---------------------------------------------------------------------------
# Token refresh: client sends the refresh token via httpOnly cookie
# Server issues a new access token
# ---------------------------------------------------------------------------

async def refresh_route(refresh_token: str):
    try:
        payload = tm.decode_token(refresh_token)
    except TokenExpiredError:
        return {"error": "session expired, please log in again"}, 401
    except (GuardError, UnauthorizedError):
        return {"error": "invalid token"}, 401

    if payload["type"] != "refresh":
        return {"error": "wrong token type"}, 400

    await db.revoke_refresh_token(refresh_token)

    new_access = tm.create_access_token(user_id=payload["user_id"])
    new_refresh = tm.create_refresh_token(user_id=payload["user_id"])

    await db.store_refresh_token(new_refresh, user_id=payload["user_id"])

    return {"access_token": new_access}
```

---


## Token Refresh and Rotation

`OAuthHandler.async_refresh` handles the core rotation step: decode, check the `type` claim, issue a new pair. What it does not do is track tokens anywhere. Without a store of your own, a stolen refresh token stays valid until it expires, possibly days later, and a legitimate refresh looks the same as a replayed stolen one.

A store lets you:

- revoke tokens at logout
- detect reuse, which is the signal of theft
- force a new login after a password change

A minimal table for it:

```sql
CREATE TABLE refresh_tokens (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    expires_at TIMESTAMP NOT NULL
);
```

The rotation route works off `TokenManager` directly rather than `async_refresh`, because the reuse check has to run before deciding whether to issue a new pair at all.

```python
from gatevault import TokenExpiredError, InvalidTokenError, TokenDecodeError

def rotate_tokens(refresh_token: str):
    # 1. Verify the refresh token
    try:
        payload = tm.decode_token(refresh_token)
    except TokenExpiredError:
        return {"error": "session expired, please log in again"}, 401
    except (InvalidTokenError, TokenDecodeError):
        return {"error": "invalid token"}, 401

    # 2. Confirm it is a refresh token
    if payload["type"] != "refresh":
        return {"error": "wrong token type"}, 400

    # 3. Check for reuse. A token that was already rotated may have been stolen
    if not db.is_refresh_token_valid(refresh_token):
        db.revoke_all_tokens_for_user(payload["user_id"])
        return {"error": "token reuse detected, please log in again"}, 401

    # 4. Invalidate the old token
    db.revoke_refresh_token(refresh_token)

    # 5. Issue a new pair
    new_access = tm.create_access_token(user_id=payload["user_id"])
    new_refresh = tm.create_refresh_token(user_id=payload["user_id"])

    # 6. Store the new refresh token
    db.store_refresh_token(new_refresh, user_id=payload["user_id"])

    return {"access_token": new_access, "refresh_token": new_refresh}
```

Every token carries a `jti` claim (a random UUID), so two tokens issued in the same second are distinct and the store can key on `jti` instead of the full token string.

---

## Security Guide

### Secret key

- Use at least 32 bytes. `TokenManager` emits `ShortKeyWarning` for anything shorter.
- Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`.
- Keep it in an environment variable, never in source.
- Rotating the key invalidates every existing token at once. Plan the rollout.

### Token storage on the client

| Token | Where | Why |
|---|---|---|
| Access token | Memory (a JS variable) | Short-lived, gone on tab close, never persisted |
| Refresh token | httpOnly cookie | Invisible to JavaScript, so out of reach of XSS |

Never put tokens in `localStorage`. Any script running on the page, including an injected one, can read it.

### What not to put in the payload

The payload is base64 encoded, not encrypted. Anyone holding the token can read it.

```python
# Fine: identifiers and non-sensitive metadata
tm.create_access_token(user_id=42, role="admin", org_id=7)

# Never: readable by anyone holding the token
tm.create_access_token(user_id=42, email="john@example.com", password_hash="$2b$...")
```

### Login enumeration

Return the same error for "user not found" and "wrong password":

```python
# Good: the attacker learns nothing
except (InvalidCredentialsError, UnauthorizedError):
    return {"error": "invalid credentials"}, 401

# Bad: confirms the username exists
except InvalidCredentialsError:
    return {"error": "user not found"}, 404
```

### Algorithm

Tokens are signed with HS256 and decoded with `algorithms=["HS256"]` pinned, so a token that names a different algorithm in its header is rejected before the signature is checked.

---

## API Reference

### `TokenManager(secret_key, access_expiry_minutes, refresh_expiry_days, user_id_encoder=normalize_user_id)`

| Parameter | Type | Description |
|---|---|---|
| `secret_key` | `str` | Secret for signing tokens. 32 bytes minimum recommended. |
| `access_expiry_minutes` | `int` | Access token lifetime in minutes. |
| `refresh_expiry_days` | `int` | Refresh token lifetime in days. |
| `user_id_encoder` | `callable` | Optional encoder for custom user ID types. Must return `int` or `str`. The default accepts `int`, `str`, and `UUID`. |

| Method | Returns | Description |
|---|---|---|
| `create_access_token(user_id, **kwargs)` | `str` | Signed access token. Extra kwargs become payload claims. |
| `create_refresh_token(user_id, **kwargs)` | `str` | Signed refresh token. Extra kwargs become payload claims. |
| `decode_token(token)` | `dict` | Verifies signature and expiry and returns the payload. Raises `TokenExpiredError`, `TokenDecodeError`, or `InvalidTokenError`. |

### `OAuthHandler(token_manager, get_user, get_user_by_id=None)`

| Parameter | Type | Description |
|---|---|---|
| `token_manager` | `TokenManager` | Shared with `GateVault`. |
| `get_user` | `Callable[[str], Any \| None]` | Lookup by username or email. Sync or async. Returns an object with `id` and `hashed_password`, or `None`. |
| `get_user_by_id` | `Callable[[Any], Awaitable[Any \| None]] \| None` | Optional lookup by ID, used only by `async_refresh`. Leave as `None` to trust the token's `user_id` claim without a database call. |

| Method | Returns | Description |
|---|---|---|
| `login(username, password)` | `dict` | Sync authentication. Returns `{"access_token", "refresh_token", "token_type"}`. |
| `async_login(username, password)` | `Coroutine[dict]` | Async authentication for an `async def` `get_user`. |
| `async_refresh(refresh_token)` | `Coroutine[dict]` | Verifies a refresh token and returns a rotated pair. Raises `TokenExpiredError`, `TokenDecodeError`, or `InvalidTokenError` on a bad or wrong-type token, and `InvalidCredentialsError` when `get_user_by_id` is set and finds nothing. |

Both login methods raise `InvalidCredentialsError` for an unknown user and `UnauthorizedError` for a wrong password. Catch both together in the route handler to avoid confirming which usernames exist.

### `GateVault(token_manager)`

| Method | Returns | Description |
|---|---|---|
| `protected(f)` | `Callable` | Decorator. Verifies the `token` keyword argument before `f` runs and passes the decoded payload as `payload`. Works on sync and async functions. Raises `GuardError` for a missing, malformed, or expired token and `UnauthorizedError` for a bad signature. |

### `hash_password(plain) -> str`

Returns a bcrypt hash string. Raises `HashingError` if bcrypt fails.

### `verify_password(plain, hashed) -> bool`

Returns `True` on a match, `False` otherwise. A wrong password is an expected outcome, so it never raises.

### Exceptions

```
GatevaultError
├── TokenError
│   ├── TokenExpiredError
│   ├── InvalidTokenError
│   └── TokenDecodeError
├── HashingError
└── GuardError
    ├── InvalidCredentialsError
    └── UnauthorizedError
```

PyJWT and bcrypt exceptions never surface through the gatevault API.

---

## Design Decisions

**Framework-agnostic.** Hashing, signing, and verifying have nothing to do with HTTP. Tying the library to FastAPI or Flask would shrink who can use it for no gain.

**Sync and async throughout.** `OAuthHandler` keeps `login` and `async_login` as separate methods on purpose. Calling the wrong one for your `get_user` fails loudly instead of misbehaving quietly. `GateVault.protected` handles both with one decorator by checking the function type at decoration time.

**Configuration lives on an instance.** The secret key and expiry settings are set once on `TokenManager` and shared, instead of being threaded through every call.

**One `TokenManager` is the trust anchor.** `OAuthHandler` creates tokens and `GateVault` verifies them. Sharing one instance means the same key signs and checks.

**Payload is injected as a keyword argument.** `payload=payload` is explicit. Positional injection would break any function whose argument order did not match.

**Third-party exceptions are wrapped.** Consumers see only gatevault exceptions. When PyJWT changes its exception hierarchy, only this library has to react.

**`verify_password` returns a bool.** A wrong password is not exceptional. The caller decides whether to raise, log, or count a failed attempt.

---

## Known Limitations

- `async_refresh` rotates tokens but does not track or revoke them. Reuse detection and server-side logout need a store of your own (see [Token Refresh and Rotation](#token-refresh-and-rotation)).
- HS256 only. RS256 is not supported yet.
- No rate limiting on login attempts. Add it at the application or infrastructure layer.
- No sync counterpart to `async_refresh` yet.

## Roadmap

- Sync `refresh` for apps without an async ORM
- RS256 support
- A token blocklist interface for revocation
- Role helpers on `GateVault`

---

## Development

```bash
git clone https://github.com/RichardOyelowo/gatevault
cd gatevault
pip install -e ".[dev]"
pytest tests/ -v
```

CI runs the suite on Python 3.9 through 3.13 and builds the wheel on every push. Releases are tagged `vX.Y.Z`; the tag triggers the PyPI publish and a GitHub release whose notes come from the matching `CHANGELOG.md` section.

Contributions are welcome. Open an issue first for anything touching the security-sensitive parts.

## License

Apache 2.0. See [LICENSE](LICENSE).
