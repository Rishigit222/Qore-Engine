# Project QX frontend · F3

Login, account details, problem creation, persistence, review, feature extraction and routing recommendations use FastAPI and PostgreSQL. The Overview statistics and jobs remain labeled examples. No solver runs from this UI.

## Start on Windows

Use PowerShell. Install Git and Node.js 24 LTS if missing. Skip installation if both commands already work.

```powershell
git --version
node --version
```

```powershell
winget install --id Git.Git -e
winget install --id OpenJS.NodeJS.LTS -e
```

Reopen PowerShell after installation. For a first checkout, run these from a folder where you keep projects.

```powershell
git clone https://github.com/Rishigit222/Qore-Engine.git
Set-Location .\Qore-Engine
```

For an existing Git checkout, open PowerShell in its root and update without merging divergent local changes.

```powershell
git switch main
git pull --ff-only origin main
```

Start Docker Desktop with Linux containers. On a fresh installation only, generate a local database password. Keep existing database credentials if you already have a database. Never commit .env.

```powershell
Set-Location .\backend
if (-not (Test-Path .env)) {
  @("QX_DB_NAME=qx","QX_DB_USER=qx_local","QX_DB_PASSWORD=$([guid]::NewGuid().ToString('N'))") | Set-Content -Encoding ascii .env
}
docker compose up -d --build --wait
Invoke-RestMethod http://127.0.0.1:8000/ready
```

If you have an account, skip provisioning. Otherwise save the printed tenant ID and enter a private 15–256 character password twice when prompted. For a deployment restricted to one tenant use its configured ID.

```powershell
$tenantId = (New-Guid).Guid
Write-Host $tenantId
docker compose exec backend python -m app.provision --tenant-id $tenantId --username rishi --role operator
```

Install the locked packages and start Next.js. Allow its local development certificate installation for HTTPS. Keep the terminal open.

```powershell
Set-Location ..\frontend
npm.cmd ci
npm.cmd run dev:https
```

Open https://localhost:3000/problems and sign in with the tenant ID, username and password. You should return to Problems. Sign out, then revisit Problems to verify the guard. Press Ctrl+C to stop Next.js and run `docker compose -f ../backend/docker-compose.yml stop` from frontend to stop local services.

## F3 — create and review a problem

1. Open Problems, then New problem.
2. Try the explicitly illustrative request `Minimize 4 workers`. Click Generate draft. The compiler should ask for missing input.
3. For this synthetic example, enter time limit `30`, budget `0`, currency `USD`, then provide these two additional clauses, one per line:

   ```text
   workers is an integer from 0 to 10
   workers must be at least 3
   ```

4. Submit clarification. Inspect the provider, assumptions and normalized QX-IR. Local compiler responses are labeled mock. The default provider is the backend's rule-based mock; configured Bedrock requests can incur charges outside the solving budget.
5. Edit the JSON (for example, change metadata.title). Validate JSON after an edit. The server checks the exact revised document. Validation alone does not certify feasibility.
6. Review the validated inputs and assumptions, tick the draft acknowledgement and click Save problem. PostgreSQL now contains a tenant-scoped problem. Inspect the server-returned snapshot. Tick the second review checkbox and click Confirm problem. The receipt binds your account to that exact snapshot.
7. Open problem details. Click Extract features and, after confirmation, Recommend solver. Both are real API responses. Some problem types have no compatible solver. For a structured synthetic placement that supports CP-SAT and exact enumeration, choose Enter QX-IR JSON and paste `backend/examples/classical-feasible.json` from your checkout. The route endpoint produces estimates and recommendations only, even when it selects a solver.

The library uses backend UUID ordering and paginates 20 problems at a time. Viewer accounts may read problems; operators and admins may write. Editing an existing saved problem is not supported by the backend: create a fresh reviewed document. There is no confirmation-status GET endpoint; a fresh page/session may require explicit reconfirmation of the displayed snapshot (idempotent server operation). The frontend does not infer review status. Feature and routing results are loaded on demand and reset on reload. Unsaved drafts live in browser memory only. Compiler assumptions are displayed during creation, and the exact normalized policy and values are in the saved document; the backend does not persist compiler assumptions separately. The JSON editor and browser responses reject unsafe integer values outside JavaScript's exact range. API writes are capped at 2 MiB at the frontend gateway. If a save times out, inspect the library before retrying.

## Themes and Overview preview

- Select sun, moon or monitor in the header. System follows your device. The chosen preference is the only application value in local storage. next-themes applies the class before paint.
- Open Settings for labeled options. Below 1061 px use the menu button. Escape closes a dialog and restores focus.
- Select Review in the job filter, then open Storage allocation to inspect an illustrative violation. Simulator jobs are explicitly labeled. The example panel has no paid actions.
- Try keyboard navigation. Use Tab between controls, arrow keys in the theme selector and Enter to open a job.

## Verify

Stop the development server first. From frontend, check formatting, lint rules and TypeScript. Build the production site, download Chromium once, then run tests. Playwright starts its own local server on port 3100.

```powershell
npm.cmd run format:check
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
npx.cmd playwright install chromium
uv sync --directory ..\backend --locked --python 3.12
if (-not (Get-Command openssl -ErrorAction SilentlyContinue)) {
  $env:QX_OPENSSL = "C:\Program Files\Git\usr\bin\openssl.exe"
}
$env:QX_TEST_DB_PASSWORD = [guid]::NewGuid().ToString("N")
docker run --rm -d --name qx-auth-test -p 127.0.0.1:55432:5432 -e POSTGRES_DB=qx_test -e POSTGRES_USER=tester -e "POSTGRES_PASSWORD=$env:QX_TEST_DB_PASSWORD" postgres:16
if ($LASTEXITCODE -ne 0) { throw "Could not start test database" }
try {
  do {
    Start-Sleep 1
    docker exec qx-auth-test pg_isready -h 127.0.0.1 -U tester -d qx_test
  } until ($LASTEXITCODE -eq 0)
  npm.cmd test
} finally {
  docker stop qx-auth-test
  Remove-Item Env:QX_TEST_DB_PASSWORD
}
```

Install uv with `winget install --id astral-sh.uv -e` if missing. Playwright uses a temporary HTTPS certificate on port 3100 and a real FastAPI instance on port 8112. The test queue and AI provider use explicit mocks. The disposable server has a higher login rate limit for the combined test suite; production enforcement is unchanged. Use a disposable database. To capture the login, overview and F3 pages set `$env:QX_SCREENSHOTS = "$HOME\Downloads\QX-F3"` before testing.

## How the app fits together

- src/app/layout.tsx loads IBM Plex locally. Providers configure next-themes and one TanStack Query client per app instance.
- Each protected page uses src/components/protected-workspace.tsx to verify the session before rendering. Add new protected paths to the return allowlist in src/lib/auth.ts. The login page is outside the shell.
- Next.js forwards login, logout, me and a narrow allowlist of F3 problem, compiler, feature and routing endpoints to FastAPI. It does not proxy execution, jobs or administrative APIs. Set server-only QX_API_ORIGIN for a different backend (HTTPS required off loopback). Preserve the original Host and HTTPS scheme behind a trusted proxy. Keep the session in the Secure HttpOnly cookie. Every write fetches a fresh CSRF token in memory. The browser never stores tokens in web storage. TanStack Query problem keys include account, tenant and session expiry.
- src/app/globals.css contains both palettes, the 12-column layout, breakpoint gutters, focus styles and reduced-motion rules. The content area is capped at 1280 px.
- src/components/ui/button.tsx is an adapted shadcn/ui primitive using Radix Slot. The drawer and dialogs use Radix. Recharts, Three.js, Fiber and Drei are installed for later phases and are not imported by the layout.
- src/lib/preview.ts holds the fictional records. src/generated/api.ts is the typed backend contract. The default API origin is http://127.0.0.1:8000.

The F3 implementation is under src/components/problems. Its UI uses the generated API types in src/lib/problems. The server gateway rejects unexpected routes, query parameters and cross-origin writes. The existing auth proxy remains separate. No backend model or database migration is required for F3.

## Refresh the API contract

Only do this after backend schema changes. Install uv if necessary, then from frontend prepare the Python environment and regenerate types. The export uses temporary test settings and makes no database connection.

```powershell
uv sync --directory ..\backend --locked --python 3.12
npm.cmd run api:types
npm.cmd run typecheck
```

## Dependency decisions and licenses

Use Node 24 with the checked-in package-lock.json. React, React DOM and react-is share a version. React 19 pairs with Fiber 9. TypeScript 5.9.3 satisfies the schema generator's 5.x peer requirement. ESLint uses the Next plugin directly alongside TypeScript and React Hooks. Local fonts remove reliance on a font service. See [the license inventory](licenses/README.md) for direct, development and transitive dependencies, including native platform options. Regenerate it with `npm.cmd run licenses` after changing packages. Keep the notices with any distribution.

Official references include [Next.js](https://nextjs.org/docs/app/getting-started/installation), [Tailwind](https://tailwindcss.com/docs/installation/framework-guides/nextjs), [shadcn/ui](https://ui.shadcn.com/docs/installation/manual), [next-themes](https://github.com/pacocoursey/next-themes), [TanStack Query](https://tanstack.com/query/latest/docs/framework/react/installation), [Recharts](https://recharts.github.io/en-US/guide/installation/), [Three.js](https://threejs.org/manual/en/installation.html), [React Three Fiber](https://r3f.docs.pmnd.rs/getting-started/installation) and [Drei](https://github.com/pmndrs/drei).
