# gatevault guide

Feature-by-feature walkthrough of the library. The [README](../README.md) has the quick start, the security guide, and the API reference.

## Password Hashing

gatevault uses bcrypt for password hashing. Passwords are one-way hashed there is no way to reverse a hash back to the original password. If your database is ever compromised, attackers get hashes, not passwords.

### Hashing a password

```python
from gatevault import hash_password

hashed = hash_password("user_plain_password")
print(hashed)
# $2b$12$Kq8J3mNrandom...
```

Always hash at the point of registration and store the result. Never store or log the plain password.

```python
def register(username: str, plain_password: str):
    hashed = hash_password(plain_password)
    db.insert(username=username, hashed_password=hashed)
    return {"message": "account created"}
```

### Verifying a password

```python
from gatevault import verify_password

is_match = verify_password("user_plain_password", stored_hash)
# True or False
```

`verify_password` returns a boolean. It never raises on a wrong password it just returns `False`. What you do with that result is your decision.

```python
from gatevault import verify_password, InvalidCredentialsError, UnauthorizedError

def authenticate(username: str, plain_password: str):
    user = db.get_user(username)
    if not user:
        raise InvalidCredentialsError("user not found")
    if not verify_password(plain_password, user.hashed_password):
        raise UnauthorizedError("wrong password")
    return user
```

### About bcrypt salting

You do not need to manage salts yourself. bcrypt generates a unique random salt for every hash and embeds it in the output string. Two calls to `hash_password` with the same password produce different hashes both are valid.

```python
h1 = hash_password("same_password")
h2 = hash_password("same_password")

print(h1 == h2)                             # False different salts
print(verify_password("same_password", h1)) # True
print(verify_password("same_password", h2)) # True
print(verify_password("wrong", h1))         # False
```

### Standalone usage

`hash_password` and `verify_password` have no dependency on the rest of gatevault. You can use them without setting up `TokenManager` or anything else:

```python
from gatevault import hash_password, verify_password

stored = hash_password("mypassword")

if verify_password("mypassword", stored):
    print("access granted")
else:
    print("access denied")
```

---

## Token Management

`TokenManager` handles all JWT creation and verification. It is the core of gatevault `OAuthHandler` uses it to create tokens and `GateVault` uses it to verify them. Create one instance at startup and share it across your app.

### Setup

```python
import os
from gatevault import TokenManager

tm = TokenManager(
    secret_key=os.environ["AUTH_SECRET_KEY"],
    access_expiry_minutes=15,
    refresh_expiry_days=7
)
```

The `secret_key` is what signs your tokens. Anyone with this key can forge valid tokens keep it in an environment variable, never in source code.

To generate a secure key:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### Creating tokens

```python
access_token = tm.create_access_token(user_id=42)
refresh_token = tm.create_refresh_token(user_id=42)
```

`user_id` can be an `int`, `str`, or `UUID`. UUID values are stored in the token as strings because JWT claims are JSON.

For custom ID objects, pass `user_id_encoder` when creating the manager:

```python
tm = TokenManager(
    secret_key=os.environ["AUTH_SECRET_KEY"],
    access_expiry_minutes=15,
    refresh_expiry_days=7,
    user_id_encoder=lambda user_id: str(user_id),
)
```

The encoder must return an `int` or `str`. GateVault raises `TypeError` before token creation if the ID cannot be encoded safely.

Access tokens are short-lived (minutes) sent with every authenticated request. Refresh tokens are long-lived (days) used only to obtain a new access token when the current one expires.

### Extra claims

You can embed additional data in the token payload using keyword arguments. This is useful for role-based access control you can check the role from the token itself without a database lookup on every request:

```python
access_token = tm.create_access_token(user_id=42, role="admin", org_id=7)

payload = tm.decode_token(access_token)
print(payload)
# {
#   "user_id": 42,
#   "exp": 1234567890,
#   "type": "access",
#   "jti": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
#   "role": "admin",
#   "org_id": 7
# }
```

Every token also carries a `jti` claim, a random UUID generated at signing time. It's what keeps two tokens issued in the same second from being byte-identical, which matters most when you're rotating refresh tokens back to back. You don't need to do anything to get it, it's there on every token gatevault creates.

```python
@gate.protected
def admin_dashboard(payload=None):
    if payload.get("role") != "admin":
        raise UnauthorizedError("admin access required")
    return get_admin_data()
```

### Decoding tokens

```python
payload = tm.decode_token(token)

user_id = payload["user_id"]
token_type = payload["type"]   # "access" or "refresh"
expiry = payload["exp"]        # unix timestamp
```

`decode_token` verifies the signature and checks expiry in one call. It raises specific exceptions on failure:

```python
from gatevault import TokenExpiredError, InvalidTokenError, TokenDecodeError

try:
    payload = tm.decode_token(token)
except TokenExpiredError:
    # token has passed its exp time send client to refresh endpoint
    return {"error": "token expired"}, 401
except InvalidTokenError:
    # signature mismatch token was tampered with
    return {"error": "invalid token"}, 401
except TokenDecodeError:
    # token string is malformed can't be parsed at all
    return {"error": "malformed token"}, 400
```

### Access vs refresh telling them apart

Every token carries a `type` claim. Always check it on your refresh endpoint you only want refresh tokens there:

```python
payload = tm.decode_token(token)

if payload["type"] != "refresh":
    return {"error": "wrong token type"}, 400
```

### TokenManager is shared

`OAuthHandler` creates tokens. `GateVault` verifies them. They don't communicate directly the shared `TokenManager` instance is the trust anchor. Same secret key in, same secret key out.

```python
tm = TokenManager(secret_key=os.environ["AUTH_SECRET_KEY"], access_expiry_minutes=15, refresh_expiry_days=7)

oauth = OAuthHandler(token_manager=tm, get_user=get_user)  # uses tm to create tokens
gate = GateVault(token_manager=tm)                          # uses tm to verify tokens
```

---

## Login Flow

`OAuthHandler` wires together user lookup, password verification, and token creation into one call. It follows the OAuth2 Resource Owner Password Credentials flow.

It supports both **synchronous** and **asynchronous** user lookup use `login` for sync databases (SQLAlchemy sync, Django ORM, raw psycopg2) and `async_login` for async databases (async SQLAlchemy, asyncpg, Tortoise ORM).

### Setup

```python
from gatevault import OAuthHandler

def get_user(username: str):
    # return a user object with `id` and `hashed_password` attributes
    # return None if the user doesn't exist
    return db.query(User).filter(User.email == username).first()

oauth = OAuthHandler(token_manager=tm, get_user=get_user)
```

Your `get_user` function must return an object with two attributes:

- `id` the user's identifier, embedded in the token payload
- `hashed_password` the bcrypt hash stored at registration

If your model uses different field names, add a property:

```python
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String)
    password_hash = Column(String)

    @property
    def hashed_password(self):
        return self.password_hash  # gatevault expects hashed_password
```

---

### Sync Login

Use `login` when your `get_user` function is a regular synchronous function:

```python
tokens = oauth.login("john@example.com", "their_password")

print(tokens)
# {
#     "access_token": "eyJhbGci...",
#     "refresh_token": "eyJhbGci...",
#     "token_type": "bearer"
# }
```

`login` does three things in order:

1. Calls `get_user(username)` raises `InvalidCredentialsError` if `None` is returned
2. Calls `verify_password(password, user.hashed_password)` raises `UnauthorizedError` if it returns `False`
3. Calls `create_access_token` and `create_refresh_token` raises `GuardError` if token creation fails

---

### Async Login

Use `async_login` when your `get_user` function is defined as `async def` typically when using async SQLAlchemy, asyncpg, or any async ORM. It performs the exact same three steps as `login`, but awaits the `get_user` call.

```python
async def get_user(username: str):
    result = await db.execute(select(User).where(User.email == username))
    return result.scalar_one_or_none()

oauth = OAuthHandler(token_manager=tm, get_user=get_user)

# must be awaited inside an async context
tokens = await oauth.async_login("john@example.com", "their_password")

print(tokens)
# {
#     "access_token": "eyJhbGci...",
#     "refresh_token": "eyJhbGci...",
#     "token_type": "bearer"
# }
```

> **Important:** Always match the method to your `get_user` type. Calling `async_login` with a sync `get_user` raises `TypeError` because you cannot `await` a plain value. Calling `login` with an async `get_user` returns a coroutine object instead of a user authentication will silently fail. When in doubt, check whether your `get_user` is `async def`.

---

### Refreshing Tokens

`OAuthHandler` ships with `async_refresh` so you don't have to hand roll the rotation logic yourself. Pass it a refresh token and it gives you back a brand new access and refresh pair.

```python
tokens = await oauth.async_refresh(refresh_token)

print(tokens)
# {
#     "access_token": "eyJhbGci...",
#     "refresh_token": "eyJhbGci...",
#     "token_type": "bearer"
# }
```

`async_refresh` does the following in order:

1. Decodes the token raises `TokenExpiredError`, `TokenDecodeError`, or `InvalidTokenError` on failure
2. Checks the `type` claim raises `InvalidTokenError` if it's not `"refresh"` an access token can never be used here
3. If you passed `get_user_by_id` at setup, looks the user up and raises `InvalidCredentialsError` if they no longer exist
4. Issues a fresh access token and a fresh refresh token every call rotates, the old refresh token is never handed back out again

To enable the user lookup step, pass `get_user_by_id` alongside `get_user` when you build the handler:

```python
async def get_user_by_id(user_id: str):
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()

oauth = OAuthHandler(token_manager=tm, get_user=get_user, get_user_by_id=get_user_by_id)
```

`get_user_by_id` is optional. Leave it out and `async_refresh` trusts the `user_id` already signed into the token, no database round trip. Pass it if you need to catch a deleted or deactivated account before handing out a new token pair.

Wire it up behind a route the same way you do login:

```python
@auth_router.post("/refresh")
async def refresh(data: RefreshRequest, oauth: OAuthHandler = Depends(get_oauth)):
    try:
        tokens = await oauth.async_refresh(data.refresh_token)
    except (TokenExpiredError, TokenDecodeError, InvalidTokenError, InvalidCredentialsError):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    return tokens
```

Same enumeration rule applies here as it does on login. Don't tell the caller whether the token was expired, malformed, or belonged to a deleted user, collapse it to one generic message.

`async_refresh` handles rotation for you but it does not track tokens anywhere. If you want reuse detection (catching a stolen refresh token that gets used twice) you still need a store of your own, see [Token Refresh & Rotation](../README.md#token-refresh-and-rotation) below for that pattern.

---

### What to do with the tokens

The access token goes back to the client in the response body. The refresh token should be set as an httpOnly cookie it is invisible to JavaScript and therefore safe from XSS attacks:

```python
async def login_route(username, password, response):
    try:
        tokens = await oauth.async_login(username, password)
    except (InvalidCredentialsError, UnauthorizedError):
        return {"error": "invalid credentials"}, 401

    response.set_cookie(
        key="refresh_token",
        value=tokens["refresh_token"],
        httponly=True,
        secure=True,      # HTTPS only
        samesite="strict"
    )
    return {"access_token": tokens["access_token"]}
```

The client stores the access token in memory (a JavaScript variable not `localStorage`) and attaches it to every protected request via the `Authorization` header:

```
Authorization: Bearer <access_token>
```

The refresh token lives in the browser's httpOnly cookie store. The browser sends it automatically on requests to the refresh endpoint the client never touches it directly.

Client-side example:

```javascript
// After login store access token in memory only
const { access_token } = await fetch("/login", {
    method: "POST",
    body: JSON.stringify({ username, password })
}).then(r => r.json())

// Every protected request send access token in Authorization header
const profile = await fetch("/profile", {
    headers: { "Authorization": `Bearer ${access_token}` }
}).then(r => r.json())

// When access token expires browser sends refresh cookie automatically
const refreshed = await fetch("/refresh", {
    method: "POST",
    credentials: "include"  // tells browser to send the httpOnly cookie
}).then(r => r.json())

const new_access_token = refreshed.access_token
```

### Handling login errors

```python
from gatevault import InvalidCredentialsError, UnauthorizedError, GuardError

try:
    tokens = await oauth.async_login(username, password)
except InvalidCredentialsError:
    return {"error": "invalid credentials"}, 401
except UnauthorizedError:
    return {"error": "invalid credentials"}, 401
except GuardError:
    return {"error": "authentication failed"}, 500
```

> Return the same error message for both `InvalidCredentialsError` and `UnauthorizedError`. Distinguishing between them tells an attacker which usernames exist in your system.

---

## Protecting Routes

`GateVault` wraps any function sync or async with token verification. The wrapped function never executes if the token is missing, expired, or invalid. On success, the decoded payload is injected as the `payload` keyword argument.

`gate.protected` automatically detects whether the decorated function is a coroutine (`async def`) and applies the appropriate wrapper. You use the same decorator for both.

### Setup

```python
from gatevault import GateVault

gate = GateVault(token_manager=tm)
```

---

### Sync Protection

```python
@gate.protected
def get_profile(payload=None):
    user_id = payload["user_id"]
    return db.get_user(user_id)

# call with token= keyword argument
result = get_profile(token="eyJhbGci...")
```

---

### Async Protection

```python
@gate.protected
async def get_profile(payload=None):
    user_id = payload["user_id"]
    return await db.get_user(user_id)

# await the call gatevault detected async def and returns a coroutine
result = await get_profile(token="eyJhbGci...")
```

The token extraction and verification logic is identical in both cases. The only difference is that the async wrapper awaits the decorated function after injecting the payload.

---

### How the token reaches your function

In a real app, the client sends the token in the `Authorization` header. Your framework gives you access to that header. You extract the token string and pass it to the protected function:

```python
# FastAPI example
@app.get("/profile")
async def profile_route(authorization: str = Header(...)):
    token = authorization.replace("Bearer ", "")
    try:
        return await get_profile(token=token)
    except (GuardError, UnauthorizedError):
        raise HTTPException(status_code=401, detail="unauthorized")
```

### Multiple protected routes

```python
@gate.protected
async def get_profile(payload=None):
    return await db.get_user(payload["user_id"])

@gate.protected
async def get_orders(payload=None):
    return await db.get_orders(payload["user_id"])

@gate.protected
async def update_settings(settings: dict, payload=None):
    return await db.update_settings(payload["user_id"], settings)
```

### Passing arguments alongside the token

Your function can accept any arguments alongside `payload`:

```python
@gate.protected
async def get_post(post_id: int, payload=None):
    user_id = payload["user_id"]
    post = await db.get_post(post_id)
    if post.owner_id != user_id:
        raise UnauthorizedError("not your post")
    return post

result = await get_post(post_id=7, token="eyJhbGci...")
```

### Role-based access using claims

```python
@gate.protected
def admin_only(payload=None):
    if payload.get("role") != "admin":
        raise UnauthorizedError("admin access required")
    return get_admin_data()

@gate.protected
async def moderator_or_above(payload=None):
    if payload.get("role") not in ("admin", "moderator"):
        raise UnauthorizedError("insufficient permissions")
    return await get_mod_tools()
```

### Handling guard errors

```python
from gatevault import GuardError, UnauthorizedError

try:
    result = await get_profile(token=incoming_token)
except GuardError as e:
    # token missing, expired, or malformed
    return {"error": str(e)}, 401
except UnauthorizedError as e:
    # invalid signature or permission check failed inside the function
    return {"error": str(e)}, 403
```

---

## Exception Handling

All gatevault exceptions inherit from `GatevaultError`. Catch broadly or specifically depending on what you need.

```
GatevaultError
├── TokenError
│   ├── TokenExpiredError
│   ├── InvalidTokenError
│   └── TokenDecodeError
├── HashingError
└── GuardError
    ├── UnauthorizedError
    └── InvalidCredentialsError
```

### Importing exceptions

```python
from gatevault import (
    GatevaultError,
    TokenError,
    TokenExpiredError,
    InvalidTokenError,
    TokenDecodeError,
    HashingError,
    GuardError,
    UnauthorizedError,
    InvalidCredentialsError,
)
```

### Catching broadly one handler for everything

```python
try:
    tokens = await oauth.async_login(username, password)
except GatevaultError as e:
    return {"error": str(e)}, 401
```

### Catching specifically different response per failure

```python
try:
    payload = tm.decode_token(token)
except TokenExpiredError:
    # access token expired tell client to use refresh token
    return {"error": "token expired", "action": "refresh"}, 401
except InvalidTokenError:
    # signature mismatch possible tampering, do not trust
    return {"error": "invalid token"}, 401
except TokenDecodeError:
    # token string is completely malformed bad format
    return {"error": "malformed token"}, 400
```

### Catching by category

```python
try:
    payload = tm.decode_token(token)
except TokenError:
    # catches all three: TokenExpiredError, InvalidTokenError, TokenDecodeError
    return {"error": "token error"}, 401
```

```python
try:
    tokens = await oauth.async_login(username, password)
except GuardError:
    # catches InvalidCredentialsError and UnauthorizedError
    return {"error": "authentication failed"}, 401
```

### Real-world error handling pattern

```python
from gatevault import (
    InvalidCredentialsError, UnauthorizedError,
    TokenExpiredError, TokenDecodeError, InvalidTokenError, GuardError
)

async def handle_login(username: str, password: str):
    try:
        tokens = await oauth.async_login(username, password)
        return {"access_token": tokens["access_token"]}, 200
    except (InvalidCredentialsError, UnauthorizedError):
        return {"error": "invalid credentials"}, 401
    except GuardError:
        return {"error": "authentication failed"}, 500

async def handle_protected_request(token: str):
    try:
        return await get_profile(token=token)
    except TokenExpiredError:
        return {"error": "token expired", "action": "refresh"}, 401
    except (InvalidTokenError, TokenDecodeError, GuardError):
        return {"error": "unauthorized"}, 401
    except UnauthorizedError:
        return {"error": "forbidden"}, 403
```

---

## Warnings

### `ShortKeyWarning`

Issued at `TokenManager` creation if the secret key is shorter than 32 bytes. HS256 requires at least 32 bytes per RFC 7518. This is a warning, not an error your app will still run, but your tokens will be less secure.

```python
import warnings
from gatevault import TokenManager, ShortKeyWarning

# Suppress in tests where key length doesn't matter
warnings.filterwarnings("ignore", category=ShortKeyWarning)
tm = TokenManager(secret_key="short", access_expiry_minutes=15, refresh_expiry_days=7)
```

### Treating as an error in CI

```python
# Catch misconfigurations early fail the build if key is too short
warnings.filterwarnings("error", category=ShortKeyWarning)
```

---

