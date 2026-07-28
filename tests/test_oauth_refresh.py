from gatevault import TokenManager, OAuthHandler, InvalidTokenError
import pytest

@pytest.mark.asyncio
async def test_refresh_rejects_access_token():
    tm = TokenManager("a" * 32, access_expiry_minutes=15, refresh_expiry_days=7)
    handler = OAuthHandler(token_manager=tm, get_user=lambda u: None)
    access_token = tm.create_access_token(user_id=1)
    with pytest.raises(InvalidTokenError):
        await handler.async_refresh(access_token)

@pytest.mark.asyncio
async def test_refresh_returns_new_pair():
    tm = TokenManager("a" * 32, access_expiry_minutes=15, refresh_expiry_days=7)
    handler = OAuthHandler(token_manager=tm, get_user=lambda u: None)
    refresh_token = tm.create_refresh_token(user_id=1)
    tokens = await handler.async_refresh(refresh_token)
    assert tokens["access_token"] != refresh_token
    assert tokens["refresh_token"] != refresh_token
    payload = tm.decode_token(tokens["access_token"])
    assert payload["type"] == "access"
    assert payload["user_id"] == 1
