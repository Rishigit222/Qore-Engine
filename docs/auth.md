# Authentication and tenant identity

## Deployment

Back up PostgreSQL. Stop earlier instances before upgrading. With QX_DB_*
variables exported in backend, run:

```sh
uv sync --locked
uv run alembic upgrade head
uv run python -m app.provision --tenant-id "$TENANT_ID" --username "$USERNAME" --role operator
```

TENANT_ID must be the intended organization's UUID. Use a fresh UUID for
a new organization. Preserve an existing UUID to access its existing data.
With the developer Compose stack running, the equivalent provisioning command
is `docker compose exec backend python -m app.provision --tenant-id "$TENANT_ID" --username "$USERNAME" --role operator`.
Enter the password twice at the hidden prompts. No default users or public
signup exist. Usernames are case-sensitive, 1–128 letters or digits (ASCII),
periods, underscores, hyphens or @. Passwords are 15–256 characters.
The CLI prints the new user UUID. Restrict database and operator access.

Migration 0005_auth adds qx_accounts and qx_sessions. Downgrading to
0004_tenants drops those tables, including all credentials and sessions.
Never serve a downgraded unauthenticated instance on a shared network.
The migration leaves problem and feature data unchanged.

QX_TENANT_ID optionally pins the deployment to one UUID. Empty or unset
permits multiple tenants. The pin never grants access. The all-zero UUID
is the prior legacy scope. Review ownership before provisioning any account
there. Everyone in a tenant can access all its problems.
No accounts are derived from old problems or existing settings.

Serve frontend and API on the same HTTPS origin. Terminate TLS at a trusted
proxy, restrict direct backend access and do not enable cross-origin credential
sharing. Developer Compose exposes HTTP locally and does not terminate TLS.
For local HTTPS use a trusted local certificate with Uvicorn from backend:

```sh
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8443 \\
  --ssl-keyfile "$TLS_KEY" --ssl-certfile "$TLS_CERT"
```

## Browser contract

Health, readiness and system information remain public. All compute, execution, problem, feature, solver discovery
and compiler routes require a valid session. OpenAPI exposes QXSession as
cookie authentication and X-QX-CSRF as a required header on writes.

1. POST /api/v1/auth/login with application/json fields tenant_id, username
   and password. Set X-QX-CSRF to the literal login. The custom header prevents
   ordinary cross-site form posts. Cross-site and sibling-site Fetch Metadata
   requests are rejected. Do not allow untrusted origins via CORS.
2. HTTP 200 sets a Secure, HttpOnly, SameSite=Strict, host-only cookie named
   __Host-qx_session with Path=/ and an eight-hour absolute lifetime. The
   response includes user_id, tenant_id, username, expires_at and csrf_token.
   Keep csrf_token in memory. GET /api/v1/auth/me returns the same fields
   after a page reload. Never log passwords, CSRF values or session cookies.
3. Send X-QX-CSRF with that session's csrf_token on every authenticated POST.
   Use POST /api/v1/auth/logout to revoke the current session and clear its
   cookie (204). Other devices keep their own sessions.

Example for a same-origin frontend receiving credentials from its login form:

```js
async function signIn(tenant_id, username, password) {
  const response = await fetch("/api/v1/auth/login", {
    method: "POST", credentials: "same-origin",
    headers: {"Content-Type": "application/json", "X-QX-CSRF": "login"},
    body: JSON.stringify({tenant_id, username, password})
  })
  if (!response.ok) throw new Error("Login failed")
  return response.json()
}
```

The curl examples in other guides assume BASE_URL is an HTTPS origin,
COOKIE_JAR is a private temporary cookie file populated at login and CSRF is
the matching response token. Remove the file after logout.

Invalid credentials, expired or revoked sessions and disabled accounts return
401. A mismatched token or disallowed Fetch Metadata returns 403. Invalid input
or missing required headers return 422. An unknown or other-tenant problem
returns 404. Database outages or exhausted password-check slots return 503.

Passwords use pwdlib with Argon2. Sessions use high-entropy random values
with only a digest stored. The tenant prefix is a lookup hint validated by
the full digest and active account join. Authorization uses the account's
tenant, never an X-Tenant-ID header. Expired rows are pruned at the next
successful login for that account. Authentication checks account status on
each request, including the current role. The provisioning CLI defaults to
viewer. Use --role operator for normal computation or --role admin for
tenant audit, usage and paid jobs. See [production](production.md) before rollout.
