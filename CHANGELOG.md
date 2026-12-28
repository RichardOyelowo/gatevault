# Changelog

All notable changes to gatevault are documented here.

## [1.1.1] - 2026-12-28

### Fixed

- The LICENSE file was committed as a dotfile, so it was missing from the wheel and GitHub could not detect the license. It is now `LICENSE` at the repository root and ships with the package.
- The tamper tests appended bytes to the signature, which newer PyJWT rejects as malformed base64 before verifying, so they raised `TokenDecodeError` instead of `InvalidTokenError`. They now swap in a signature produced under a different key, which is what a real forgery looks like.

### Changed

- CI tests on Python 3.9 through 3.13 and builds the wheel on every push. Python 3.13 is listed in the classifiers.
- README cut to the core API, quick start, security guide, and reference. The per-feature guide and the FastAPI, Flask, and Django integrations moved to `docs/`.

## [1.1.0] - 2026-07-27

### Added

- `OAuthHandler.async_refresh(refresh_token)` exchanges a valid refresh token for a new access and refresh token pair. It checks the token's `type` claim so an access token can never be used where a refresh token is expected, and it rotates the refresh token on every call, the one you passed in is never handed back out.
- `OAuthHandler` now takes an optional `get_user_by_id` at setup, used only by `async_refresh`. Pass it if you want a deleted or deactivated user rejected before a new token pair goes out. Leave it out and `async_refresh` trusts the `user_id` already signed into the token, no extra database call.
- Every token now carries a `jti` claim, a random UUID set at signing time. Two tokens issued in the same second for the same user used to come out byte identical since nothing in the payload varied at that resolution. `jti` fixes that and is also the field you'd use later if you build reuse detection on top of `async_refresh`.

### Docs

- Added a Refreshing Tokens section under Login Flow covering `async_refresh` and `get_user_by_id`.
- Updated the OAuthHandler API reference table for the new constructor param and method.
- Updated Known Limitations, the built-in rotation is no longer something you have to hand roll, only reuse detection and revocation still need a store of your own.

## [1.0.6]

Initial tracked release. JWT access and refresh token creation, bcrypt password hashing, the OAuth2 password credentials login flow through `OAuthHandler`, and route or function protection through `GateVault`. Full sync and async support throughout.
