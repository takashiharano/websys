# Web Authentication and Authorization

A lightweight, file-based authentication and authorization system for web applications. It provides user accounts, group-based permissions, session management, and a browser-based administration interface without requiring a database server.

Designed for personal projects and small to medium-sized groups, it emphasizes simple deployment, minimal dependencies, and easy migration between servers.

## Features

- User login, logout, and password changes
- Session management, expiration, and session listing
- Bearer token authentication for API clients
- Browser-based token acquisition and inspection
- User account management, including profile information and account status
- Groups and individual privileges for application-level access control
- Browser-based administration of users, groups, and sessions
- Login attempt limits and account locking
- Activity and system logs
- Text-based storage with no database setup
- Python and JavaScript interfaces for integration with other web applications

## Requirements and dependencies

- Python 3
- A web server configured to execute Python CGI scripts (for example, Apache with CGI enabled)
- A writable data directory outside the web document root
- The following **separately supplied libraries**, placed in `public/libs/` by default:
  - `util.py` https://libutil.com/
  - `util.js` https://libutil.com/
  - `xb64.py` https://libutil.com/xb64/
  - `debug.js` https://debugjs.net/
  - `sha.js` https://github.com/caligatio/jsSHA

**The `libs/` directory is not included in this repository.** Its contents are shared, general-purpose dependencies, not application-specific modules. They must be installed separately. The repository includes `public/auth/` and `public/websys/`, along with `private/` containing the initial data files.

Download the latest version of each library from its respective source and place the files in the directory specified by `LIBS_DIR` (`public/libs/` by default). Any method of obtaining the files is acceptable.

## Deployment

### Directory layout

```text
server/
|
+- private/
|  |
|  +- websys/ [755]
|     |
|     +- users/ [755]
|     |  |
|     |  +- admin/ [755]
|     |     |
|     |     +- password.txt [666]
|     +- users.tsv [666]
|
+- public/
   |
   +- auth/ [755]
   |  |
   |  +- index.cgi [755]
   |  +- index_impl.py [644]
   |  +- revoke.cgi [755]
   |  +- revoke_impl.py [644]
   |  +- token.cgi [755]
   |  +- token.html [644]
   |  +- token_impl.py [644]
   |
   +- libs/ [755]
   |  |
   |  +- *.py [644]
   |  +- *.js [644]
   |
   +- websys/ [755]
      |
      +- admin/ [755]
      |  |
      |  +- api.cgi [755]
      |  +- api_impl.py [644]
      |  +- index.cgi [755]
      |  +- js.py [644]
      |  +- screen.py [644]
      |  +- style.css [644]
      |  +- sysmgr.js [644]
      |
      +- bin/ [755]
      |  |
      |  +- *.py [644]
      |
      +- api.cgi [755]
      +- api_impl.py [644]
      +- index.cgi [755]
      +- index_impl.py [644]
      +- js.cgi [755]
      +- js_impl.py [644]
      +- websys.js [644]
      +- websys.py [644]
      +- websysconf.py [644]
      +- websysenv.py [644]

```
Numbers in brackets indicate file permissions (octal notation). Appropriate permissions may vary depending on the server environment.

- `private/websys/` stores user data, passwords, sessions, and logs outside the web document root.
- `auth/` provides the login and password-change screens, the browser-based token acquisition and inspection interface, and the token issuance and revocation endpoints for API clients.
- `libs/` contains separately supplied shared libraries.
- `websys/` contains the authentication and authorization API, client-side integration code, and configuration.
- `websys/admin/` provides the browser-based administration interface.
- `websys/bin/` contains modules for user, group, session, and related management.

### Setup

Place the contents of the repository's `public/` directory under the web document root, and keep `private/` alongside it, outside the document root.

1. Copy `public/auth/` and `public/websys/` to the web document root.
2. Install the required shared libraries in `public/libs/`, or configure `LIBS_DIR` for a different location.
3. Configure the web server to execute `.cgi` files with Python 3, and set their executable permissions as needed.
4. Edit `CSRF_ALLOWED_ORIGIN` in `public/websys/websysenv.py` to match your site's origin. Other settings can generally be left at their defaults.
5. Copy the repository's `private/` directory alongside the web document root, and ensure the CGI process has the necessary permissions to create, modify, and delete files under `private/websys/`.
6. To use Bearer token authentication, configure the web server to pass the `Authorization` header to CGI scripts as `HTTP_AUTHORIZATION` (for example, `CGIPassAuth On` in Apache).

The default relative paths assume the layout shown above. No database server, package manager, or build process is required.

### Initial administrator setup

An initial `admin` account is included exclusively for setup.
This is a temporary bootstrap account and must be deleted once a separate administrator account has been created and verified.

1. Open `http(s)://SERVER/websys/admin/`.
2. Log in with the following credentials:
   - Username: `admin`
   - Password: `admin`
3. Complete the mandatory password change at first login.
4. Create a new administrator account for ongoing administration.
5. Log out, then log in as the new administrator and verify access to the administration interface.
6. Delete the initial `admin` account immediately after verification.

**Do not retain or reuse the bootstrap `admin` account for regular administration.**

### Password management

New user accounts are created with temporary passwords and mandatory password changes by default. Temporary passwords expire after the period configured by `TEMPORARY_PW_VALIDITY_SEC`.

The browser-based password change interface requires passwords to be at least `PASSWORD_MIN_LENGTH` characters long and contain no whitespace. The password change API also rejects passwords listed in `PASSWORD_BLACKLIST`.

Passwords are stored as salted, iterated hashes using the configured `HASH_ALGORITHM` and `PASSWORD_HASH_ITERATIONS`.

## Configuration

General settings are defined in `public/websys/websysconf.py`, while environment-specific settings are defined in `public/websys/websysenv.py`. They include:

| Setting | Purpose |
| --- | --- |
| `CSRF_ALLOWED_ORIGIN` | Allowed origin for non-safe requests without an `Authorization` header (`websysenv.py`) |
| `LIBS_DIR` | Shared libraries directory relative to `public/` |
| `LIBS_PATH` | Path to the shared Python libraries directory |
| `LIBS_URL_PATH` | URL path to the shared JavaScript libraries |
| `SCRAMBLE_KEY_1` | XB64 key for HTTP requests (browser to server) |
| `SCRAMBLE_KEY_2` | XB64 key for HTTP responses (server to browser) |
| `SCRAMBLE_KEY_3` | XB64 key for text-file viewing |
| `DATA_DIR` | Directory used for persistent data |
| `LOGIN_SCREEN_TYPE` | Login screen type (0: single input, 1: separate username and password inputs) |
| `SESSION_COOKIE_NAME` | Browser session cookie name (default: `sid`) |
| `SESSION_TIMEOUT_SEC` | Browser session inactivity timeout (default: 7 days) |
| `ACCESS_TOKEN_VALIDITY_SEC` | Access token validity period from issuance (default: 1 day) |
| `REFRESH_TOKEN_VALIDITY_SEC` | Refresh token validity period from issuance (default: 30 days) |
| `MAX_REFRESH_TOKEN_HISTORY` | Maximum refresh token history per token session, including the current token (default: 10) |
| `MAX_UI_SESSIONS_PER_USER` | Maximum UI sessions per account (default: 5) |
| `MAX_TOKEN_SESSIONS_PER_USER` | Maximum token sessions per account (default: 10) |
| `LOGIN_FAILURE_MAX` | Number of failed login attempts before locking (default: 10) |
| `LOGIN_LOCK_PERIOD_SEC` | Login lock duration (default: 180 seconds) |
| `ANONYMOUS_SESSION_PERIOD_SEC` | Lifetime of anonymous sessions (default: 365 days) |
| `TEMPORARY_PW_VALIDITY_SEC` | Temporary password validity period (default: 7 days) |
| `PASSWORD_MIN_LENGTH` | Minimum password length enforced by the browser-side password validation (default: 12) |
| `PASSWORD_BLACKLIST` | List of disallowed passwords |
| `HASH_ALGORITHM` | Hash algorithm used for password hashing (default: `SHA-256`) |
| `PASSWORD_HASH_ITERATIONS` | Number of hash iterations used when storing new passwords (default: 250000) |
| `PASSWORD_HASH_ITERATIONS_MAX` | Maximum accepted iteration count when verifying stored password hashes (default: 1000000) |
| `DEFAULT_HTTP_SCRAMBLE` | Whether XB64 scrambling is enabled by default for HTTP requests and responses (default: `True`) |
| `USE_HOSTNAME` | Whether to resolve client IP addresses to hostnames (default: `True`) |
| `LOG_FILE_PATH` | System log location |

If `LIBS_DIR` is changed, also update the `util.js` script path in `public/auth/token.html`.

`DEFAULT_HTTP_SCRAMBLE` controls the default use of XB64 scrambling for HTTP requests and responses. Bearer-authenticated requests and the token issuance and revocation endpoints do not use XB64 scrambling, regardless of this setting.

XB64 scrambling is a form of obfuscation, not encryption, and does not replace HTTPS.

User, session, and group information is maintained in text-based files under the configured data directory. Backups and migrations can be performed by copying the application files and private data, while preserving their directory layout and permissions.

## Usage

For regular administration, use an account with `is_admin` enabled or the `sysadmin` privilege.

After deployment, the main endpoints are:

| Path | Purpose |
| --- | --- |
| `/auth/` | Login and password-change interface |
| `/auth/token.html` | API token acquisition and inspection interface |
| `/auth/token.cgi` | API token issuance and refresh (POST) |
| `/auth/revoke.cgi` | API token revocation (POST) |
| `/websys/admin/` | Administration interface |
| `/websys/api.cgi` | Authentication and management API |
| `/websys/js.cgi` | JavaScript interface with configuration applied |

### Using cookie-based authentication in a Python CGI application

An application can obtain a request context and check authorization and permissions through `websys.py`:

```python
import websys

def main():
    context = websys.on_access()

    if not context.is_authorized():
        websys.redirect_auth_screen('../')
        return

    if not context.has_permission('<privilege-name>'):
        websys.send_response('FORBIDDEN', 'text/plain')
        return

    websys.send_response('Hello', 'text/plain')
```

The application's Python import path must include the deployed `websys/` directory. Replace `<privilege-name>` with a permission assigned to the user directly or through a group. Other context methods include `get_user_id()`, `is_member_of()`, and `has_privilege()`.

Browser-side applications can load `/websys/js.cgi` to access session information and interact with the API. This endpoint serves `websys.js` with the configured settings applied.

```html
<script src="/libs/util.js"></script>
<script src="/websys/js.cgi"></script>
<script>
websys.init('<app-id>', '/');
</script>
```

To use password-changing functions through the JavaScript interface, also load /libs/sha.js.

## Bearer authentication

API clients can authenticate using Bearer tokens instead of browser session cookies. This allows command-line tools, scripts, and other applications to access authenticated resources without using the browser-based login interface.

### Using the browser-based token interface

Open `https://SERVER/auth/token.html` to obtain or inspect API tokens.

The interface provides two tabs:

- **Get Token**: Enter a username and password to obtain an access token and a refresh token. Both tokens are displayed with their validity periods, remaining time, and copy buttons.
- **Token Info**: Inspect a token and view its decoded claims and validity information.

Click the Info button next to either issued token to open the Token Info tab and inspect that token directly.

Token inspection is performed locally in the browser without sending the token to the server. The displayed claims are unverified and do not indicate whether the token is currently accepted by the server.

### Obtaining an access token

Send an HTTP POST request to `/auth/token.cgi` with the username and password as URL-encoded form parameters (`application/x-www-form-urlencoded`).

```sh
curl -X POST 'https://SERVER/auth/token.cgi' \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'username=USERNAME' \
  --data-urlencode 'password=PASSWORD'
```

The password is supplied as-is, without client-side hashing. Use HTTPS to protect credentials and access tokens in transit.

For automated API clients, dedicated accounts with strong, randomly generated passwords of at least 16 characters are recommended.

On success (HTTP 200), the server returns a JSON response:

```json
{
  "access_token": "<access-token>",
  "token_type": "Bearer",
  "expires_in": 86400,
  "refresh_token": "<refresh-token>",
  "refresh_expires_in": 2592000
}
```

The `expires_in` and `refresh_expires_in` values indicate the access and refresh token validity periods in seconds, as configured by `ACCESS_TOKEN_VALIDITY_SEC` and `REFRESH_TOKEN_VALIDITY_SEC`, respectively. The `refresh_expires_in` field is an extension to the standard token response fields.

On failure, the server returns a JSON object containing an `error` field.

| HTTP status | Error |
| --- | --- |
| 400 | `invalid_request` |
| 400 | `invalid_grant` |
| 400 | `unsupported_grant_type` |
| 405 | `method_not_allowed` |
| 415 | `unsupported_media_type` |
| 500 | `internal_server_error` |
| 503 | `system_busy` |

The `invalid_grant` error indicates that the supplied credentials are invalid or that the user account is not eligible for token issuance.

Only POST is supported. Other HTTP methods return HTTP 405 with the `Allow: POST` header.

Users who are required to change their password must complete the password change before obtaining an access token.

### Refreshing tokens

Send an HTTP POST request to `/auth/token.cgi` with
`grant_type=refresh_token` and the current refresh token.

```sh
curl -X POST 'https://SERVER/auth/token.cgi' \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=refresh_token' \
  --data-urlencode 'refresh_token=<refresh-token>'
```

On success, a new access token and refresh token are returned.
The response has the same fields as the initial token issuance response.
The previous tokens are invalidated.
Both validity periods are renewed from the time of issuance, while the existing token session and its session ID are retained.

Clients must replace both tokens with the newly issued values.
Reuse of a refresh token retained in the token history
invalidates the entire token session.

### Making authenticated requests

Include the access token in the `Authorization` header of each request:

```http
Authorization: Bearer <access-token>
```

For example, to check authentication:

```sh
curl 'https://SERVER/websys/api.cgi?cmd=auth' \
  -H 'Authorization: Bearer <access-token>'
```

To retrieve the authenticated user's information:

```sh
curl 'https://SERVER/websys/api.cgi?cmd=user' \
  -H 'Authorization: Bearer <access-token>'
```

Bearer-authenticated requests use ordinary request parameters and responses without XB64 scrambling. Session cookies are not required, and the cookie-based origin check does not apply.

The `Authorization` header takes precedence over session cookies. Browser session IDs and API tokens are not interchangeable.

### Token lifetime and management

- Access tokens are valid for a fixed period from issuance (default: 24 hours).
- Subsequent requests do not extend the token's expiration time.
- Refresh tokens are valid for a fixed period from each issuance (default: 30 days).
- Multiple token sessions can be created for the same user.
- Each token session has one current access token and one current refresh token.
- The maximum number of token sessions per user is controlled by `MAX_TOKEN_SESSIONS_PER_USER` (default: 10), independently of UI sessions.
- When the limit is exceeded, the least recently accessed token sessions are removed.
- Token sessions can be managed through the session management interface in `/websys/admin/`.
- Session details include the issuance time, expiration time, and remaining time of both the current access and refresh tokens.
- Logging out a token session through the administration interface invalidates both tokens.
- When the access token expires, obtain new tokens using the refresh token.
- When both tokens have expired, authenticate again.
- Token revocation invalidates the associated token session.
- Password changes invalidate all token sessions belonging to the user.
- Refresh token history is limited by `MAX_REFRESH_TOKEN_HISTORY`.

Access and refresh tokens are server-managed credentials associated with token sessions. They contain Base64-encoded JSON claims but are not JWTs. Tokens are validated against server-side token hashes rather than by trusting their embedded claims.

API clients should treat tokens as opaque credentials. The embedded claims are available for inspection and diagnostic purposes.

### Revoking tokens

Send an HTTP POST request to `/auth/revoke.cgi` with a valid access or refresh token as a URL-encoded form parameter (`application/x-www-form-urlencoded`).

```sh
curl -X POST 'https://SERVER/auth/revoke.cgi' \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'token=<access-token>'
```

The associated token session is removed from the server-side session store, invalidating both tokens.

On success (HTTP 200), the server returns a JSON response:

```json
{
  "status": "OK"
}
```

The same response is returned if the token has already been revoked, has expired, has been replaced by token rotation, or does not exist. In these cases, no session is removed.

The optional `token_type_hint` parameter is ignored. An `Authorization` header is not required.

On failure, the server returns a JSON object containing an `error` field.

| HTTP status | Error |
| --- | --- |
| 400 | `invalid_request` |
| 405 | `method_not_allowed` |
| 415 | `unsupported_media_type` |
| 500 | `internal_server_error` |
| 503 | `system_busy` |

Only POST is supported. Other HTTP methods return HTTP 405 with the `Allow: POST` header.

The revocation endpoint does not affect browser login sessions.

### Using Bearer authentication in a Python CGI application

The same `websys.on_access()` function and request context used for browser sessions also support Bearer authentication.

```python
import websys

def main():
    context = websys.on_access()

    if not context.is_authorized():
        websys.send_response('UNAUTHORIZED', 'text/plain', status=401)
        return

    if not context.has_permission('<privilege-name>'):
        websys.send_response('FORBIDDEN', 'text/plain', status=403)
        return

    websys.send_response('Hello', 'text/plain')
```

Authentication and permission checks work in the same way for both browser sessions and API tokens. Applications can use `context.get_auth_type()` to distinguish between the two authentication methods (`cookie` or `bearer`).

For API clients, return an appropriate HTTP error response instead of redirecting to the browser-based login screen.

## License

[MIT License](LICENSE)
