# Project QX frontend · F6

Login, account details, problem creation, persistence, review, feature extraction and routing recommendations use FastAPI and PostgreSQL. Job submission, live job status, cancellation, execution outcomes and independent verification use the existing backend as well. Overview uses real bounded API data. The F5 graph visualizes real routing decisions and their recorded job links in 2D, 3D or text.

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

## F4 — run and independently check a job

The Compose stack already runs the backend, Redis and a worker. Inspect their state with `docker compose ps` in backend. The browser never runs a solver itself.

1. Use the synthetic `backend/examples/classical-feasible.json` example. Open Problems → New problem → Enter QX-IR JSON, paste the file, validate, review, save and confirm.
2. Click Recommend solver. Inspect the rule/model evidence. Select an eligible solver in Queue execution (CP-SAT, exact enumeration or PennyLane QAOA where compatible). Check the displayed backend, estimated provider fee and time limit, then tick the explicit run approval. The recommendation alone never queues a job.
3. Click Queue job once. This uses POST /api/v1/jobs with a stable idempotency key derived from the decision and solver. If the response fails, the same button retries the same request with the same key. Check Jobs before issuing a fresh recommendation. Job creation is not an execution result.
4. Open job details. Status refreshes every two seconds while queued or running. Job history refreshes every four seconds, with 20 records per page and a current-page status filter. Open the reviewed problem from the job. The timeline shows only server timestamps, including gaps and attempt count. Cancel requires explicit confirmation; already-running local computation may continue until the native limit. No completion percentage is guessed.
5. On completion, inspect the solver status, assignment, objective, actual runtime, limits, backend and solver version. A solver claiming OPTIMAL is separate from proof. Use Independently verify to POST the stored execution ID to the backend evaluator. It recalculates feasibility, the objective and an independent bound. Feasible, best found (within this submitted batch), and proven optimal are distinct verdicts. The evaluator receipt is cached for the active browser session only: there is no GET evaluation receipt endpoint. After reload the check can be repeated. An absent candidate is never presented as verified.
6. To test genuine simulation instead, repeat with `backend/examples/max-cut.json` and choose PennyLane QAOA. Inspect the actual simulator mode, qubits, shots, exact classical baseline and gap. Simulation is not QPU execution; the gap is not evidence of quantum advantage.

The F4 gateway accepts only local CPU and simulator job submissions with a confirmed decision and idempotency key. Braket, mock execution submissions and paid options are intentionally blocked. No physical QPU runs or AWS resource deployments are performed. Existing quantum execution records are identified by the actual recorded mode (simulator, mock or QPU). Provider fees omit infrastructure operating costs. The router uses default quantum options normalized by the backend, including the problem seed. No migrations or solver changes were needed.

Overview shows the first 20 most recent jobs, six recent job rows, verification of executions among those six, and the first five saved problems (API order, not creation order). Missing and pending evidence is explicit. Counts are scoped to those API result windows rather than global counts.

## F5 — explore a recorded routing decision

1. Open a saved, reviewed problem. Select **Recommend solver** and follow
   **Explore routing graph** to the shared graph. The starting view is 2D.
   Choose a solver-shaped button to inspect its exact reason, backend,
   version (if offered), fee estimate and time limit. A bold blue path
   identifies the router's recommendation; dashed branches and the word
   Excluded identify rejected candidates. These are not verification results.
2. On a desktop with WebGL2, choose **3D**. Drag to rotate, scroll over the
   scene to zoom, click a solver solid to inspect it, and use **Reset view**
   to restore the original camera. The scene loads only on demand and stops
   drawing when idle. Cubes represent classical, octahedra quantum,
   dodecahedra hybrid and spheres unclassified solver backends. The
   text labels distinguish simulator, mock and physical QPU capabilities.
   A QPU candidate is not evidence of a QPU run. No 3D runs start computation.
3. The same solver buttons remain available below the scene for keyboard and
   screen-reader users. Choose **List** for a text-only layout, or **2D** to
   return to the flat graph. On screens up to 740 px, with reduced motion,
   without WebGL2, or after graphics failure, use the 2D/list evidence.
   Resizing or changing motion preference while in 3D returns to 2D.
4. On a job detail page select **Explore recorded routing graph**. The
   job's decision ID loads its saved experiment record, not a new
   recommendation. A separate Job solver label identifies the request,
   even if it was an alternative. Mismatched identities, missing historical
   decisions and failed retrievals are reported, never guessed. Result
   provenance and independent verification remain separate in F4.
5. Backend classification reads GET /api/v1/solvers and
   GET /api/v1/quantum/devices. These are current capability metadata,
   not historical execution measurements. Unknown or changed backend
   identifiers are not guessed. If those reads fail, the decision can
   still be inspected, and classification can be retried.

Tests cover all three modes, keyboard selection, real stored decisions,
tenant isolation, missing graphics capability, reduced motion and responsive
themes. The real 3D test requires a working WebGL2 implementation (software
rendering is valid for visualization, not quantum computation). Set
`QX_REQUIRE_WEBGL=1` in a WebGL-capable test environment to fail rather
than take the no-WebGL fallback branch. To capture F5 screenshot panels
set `$env:QX_F5_SCREENSHOTS = "$HOME\Downloads\QX-F5"`.
No APIs, migrations, paid execution permissions or dependency versions changed.

References: [Next.js lazy loading](https://nextjs.org/docs/app/guides/lazy-loading),
[React Three Fiber Canvas](https://r3f.docs.pmnd.rs/api/canvas),
[on-demand rendering](https://r3f.docs.pmnd.rs/advanced/scaling-performance),
and [Three.js OrbitControls](https://threejs.org/docs/#examples/en/controls/OrbitControls).

## F6 — solver catalog, experiments and benchmarks

- **Solvers** reads the registered available/unavailable entries and quantum
  device modes. Filter by solver ID and availability. Expand a supported
  solver's capabilities to see its version, supported formulations and
  variable types, hardware, limits, verification needs and input schema.
  An unavailable entry never implies that an implementation can run.
- **Experiments** loads account-owned records newest first, 25 per page.
  The record-type and full problem UUID filters are applied by the backend.
  Select a record ID to inspect the recorded decision, execution or offline
  benchmark evidence. Open the original problem or live job using the links.
  A prediction/runtime chart is displayed only when an actual completed job
  has a recorded runtime prediction for the same problem digest, solver,
  version and backend. Missing estimates remain missing, rather than zero.
- **Benchmarks** shows the actual aggregate observation count, verification
  count, errors, timeouts and mean measured runtime grouped by solver,
  version and backend. The routing table shows decision counts, linked
  jobs, selected jobs, outcomes and runtime mean absolute error only for
  matched predictions. The solver filter applies to the fetched groups;
  charts display the first eight matching groups in API order, not a
  ranking. Phones show the full textual values instead of loading charts.
  No improvement or quantum advantage is claimed.

These are read-only views. The proxy adds GET /api/v1/experiments (kind,
problem_id, limit, offset) and GET /api/v1/analytics/{routing,benchmarks};
all queries remain account-scoped. Benchmarks are collected by the
[explicit offline runner](../docs/routing.md), never automatically by page
visits. Empty histories and missing predictions are expected until records
exist. Displayed runtime values are rounded to at most six decimal places;
the full experiment JSON contains the original values.

The browser integration tests use a dedicated disposable third tenant
whose benchmark data is created by the actual offline runner on the
synthetic classical feasibility example. No synthetic runtime values are
inserted into a production database. Capture F6 pages by setting
`$env:QX_F6_SCREENSHOTS = "$HOME\Downloads\QX-F6"`.
Recharts uses a responsive, lazy-loaded plot beside the corresponding table,
with animation disabled. See [Recharts ResponsiveContainer](https://recharts.github.io/en-US/api/ResponsiveContainer/).
No backend migration or new dependency was needed.

## Themes and live Overview

- Select sun, moon or monitor in the header. System follows your device. The chosen preference is the only application value in local storage. next-themes applies the class before paint.
- Open Settings for labeled options. Below 1061 px use the menu button. Escape closes a dialog and restores focus.
- Use Jobs to filter recorded statuses and open a real job. New accounts show an empty state rather than example data.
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

Install uv with `winget install --id astral-sh.uv -e` if missing. Playwright uses a temporary HTTPS certificate on port 3100 and a real FastAPI instance on port 8112. The AI provider and delayed in-process queue transport use explicit mocks. The worker executes the production job-processing function, actual installed solvers, real PostgreSQL persistence and independent evaluator. Backend integration tests separately exercise Redis. The disposable server has a higher login rate limit for the combined test suite; production enforcement is unchanged. Use a disposable database. To capture the login, overview and F3 pages set `$env:QX_SCREENSHOTS = "$HOME\Downloads\QX-F4"` before testing.

## How the app fits together

- src/app/layout.tsx loads IBM Plex locally. Providers configure next-themes and one TanStack Query client per app instance.
- Each protected page uses src/components/protected-workspace.tsx to verify the session before rendering. Add new protected paths to the return allowlist in src/lib/auth.ts. The login page is outside the shell.
- Next.js forwards login, logout, me and a narrow allowlist of problem, compiler, feature, routing, jobs, execution-record and evaluation endpoints to FastAPI. Direct compute, paid submission and administrative APIs are blocked. Set server-only QX_API_ORIGIN for a different backend (HTTPS required off loopback). Preserve the original Host and HTTPS scheme behind a trusted proxy. Keep the session in the Secure HttpOnly cookie. Every write fetches a fresh CSRF token in memory. The browser never stores tokens in web storage. TanStack Query problem and job keys include account, tenant and session expiry.
- src/app/globals.css contains both palettes, the 12-column layout, breakpoint gutters, focus styles and reduced-motion rules. The content area is capped at 1280 px.
- src/components/ui/button.tsx is an adapted shadcn/ui primitive using Radix Slot. The drawer and dialogs use Radix. Three.js, Fiber and Drei are imported only in the lazy F5 scene; Recharts is lazy-loaded by F6 charts only when their evidence is present. The layout imports none of them.
- The original F1 wireframe fixtures remain unused by the live application. src/generated/api.ts is the typed backend contract. The default API origin is http://127.0.0.1:8000.

The F3 implementation is under src/components/problems. Its UI uses the generated API types in src/lib/problems. The server gateway rejects unexpected routes, query parameters and cross-origin writes. The existing auth proxy remains separate. F4 components live in src/components/jobs and use src/lib/jobs.ts. F5 components live in src/components/routing and their typed graph projection in src/lib/routing.ts. The proxy adds only three read routes (catalog, devices, experiment detail). F6 adds the analysis pages in src/components/analysis and src/lib/analysis.ts with a narrow read-only gateway. No backend model or database migration is required for F3–F6.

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
