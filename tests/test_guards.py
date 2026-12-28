from gatevault import GateVault, TokenManager, OAuthHandler, hash_password
from gatevault.exceptions import GuardError, UnauthorizedError
import pytest

# Test Configuration requirements
class MockUser:
    def __init__(self, id, hashed_password):
        self.id = id
        self.hashed_password = hashed_password

# users database mock
users_test = {"Richard": MockUser(1, hash_password("richard's-password"))}
  
tm = TokenManager("this-should-be-at-least-32bytes-long-for-security", 15, 7)
gate = GateVault(tm)
other_tm = TokenManager("a-different-key-also-at-least-32-bytes-long", 15, 7)


def forge_signature(token: str) -> str:
    """Swap the signature for one made under a different key, keeping valid base64."""
    header, payload, _ = token.split(".")
    _, _, foreign_sig = other_tm.create_access_token(1).split(".")
    return f"{header}.{payload}.{foreign_sig}"


# ------------- Sync Testing ------------------
# get user function
def get_user(username):
    return users_test.get(username)

handler = OAuthHandler(tm, get_user)

@gate.protected
def get_info(payload=None):
    return payload


# Tests
def test_valid_token():
    # if access tokens works, refresh tokens should
    token = handler.login("Richard", "richard's-password")["access_token"]

    payload = get_info(token=token)
    assert isinstance(payload, dict)
    assert payload.get("user_id") == 1
    assert payload.get("type") == "access"


def test_missing_token():
    with pytest.raises(GuardError):
        payload = get_info()

def test_expired_token():
    tz = TokenManager("this-should-be-at-least-32bytes-long-for-security", 0, 0)
    handler = OAuthHandler(tz, get_user)
    gate = GateVault(tz)

    @gate.protected
    def get_info(payload=None):
        return payload
    
    token = handler.login("Richard", "richard's-password")["access_token"]
    
    with pytest.raises(GuardError):
        payload = get_info(token=token)


def test_tampered_token():
    token = handler.login("Richard", "richard's-password")["access_token"]

    with pytest.raises(UnauthorizedError):
        payload = get_info(token=forge_signature(token))


def test_malformed_token():
    with pytest.raises(GuardError):
        payload = get_info(token="this_is-an-invalid-token-for-testing")



# --------------- Async Test --------------------
async def async_get_user(username):
    return users_test.get(username)

async_handler = OAuthHandler(tm, async_get_user)

@gate.protected
async def async_get_info(payload=None):
    return payload


@pytest.mark.asyncio
async def test_valid_token_async():
    # if access tokens works, refresh tokens should
    tokens = await async_handler.async_login("Richard", "richard's-password")
    acess_token = tokens["access_token"]

    payload = await async_get_info(token=acess_token)
    assert isinstance(payload, dict)
    assert payload.get("user_id") == 1
    assert payload.get("type") == "access"


@pytest.mark.asyncio
async def test_missing_token_async():
    with pytest.raises(GuardError):
        payload = await async_get_info()


@pytest.mark.asyncio
async def test_expired_token_async():
    tz = TokenManager("this-should-be-at-least-32bytes-long-for-security", 0, 0)
    async_handler = OAuthHandler(tz, async_get_user)
    gate = GateVault(tz)

    @gate.protected
    async def async_get_info(payload=None):
        return payload
    
    tokens = await async_handler.async_login("Richard", "richard's-password")
    acess_token = tokens["access_token"]
    
    with pytest.raises(GuardError):
        payload = await async_get_info(token=acess_token)


@pytest.mark.asyncio
async def test_tampered_token_async():
    tokens = await async_handler.async_login("Richard", "richard's-password")
    acess_token = tokens["access_token"]

    with pytest.raises(UnauthorizedError):
        payload = await async_get_info(token=forge_signature(acess_token))


@pytest.mark.asyncio
async def test_malformed_token_async():
    with pytest.raises(GuardError):
        payload = await async_get_info(token="this_is-an-invalid-token-for-testing")
