# Project QX frontend · F1

This is the workspace layout preview. Open / for Overview or /settings for Appearance. The Mock data label applies to every account, timestamp, count and job. Static examples exercise the layout without contacting any provider. Filtering and opening a summary affect only the page. Gray navigation labels show where later phases will go. Authentication, live resources, job actions, charts backed by the API and 3D routing are outside F1.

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

Install exactly the versions in the lockfile, then start the development server. The .cmd commands avoid PowerShell script execution policy issues.

```powershell
Set-Location .\frontend
npm.cmd ci
npm.cmd run dev
```

Open http://localhost:3000 in your browser. Keep the terminal running. Press Ctrl+C to stop. macOS and Linux can use npm instead of npm.cmd.

## Try the preview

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
npm.cmd test
```

To save the eight overview captures, run the following after building.

```powershell
$env:QX_SCREENSHOTS = "$HOME\Downloads\QX-F1"
npm.cmd test -- -g responsive
Remove-Item Env:QX_SCREENSHOTS
```

## How the app fits together

- src/app/layout.tsx loads IBM Plex locally. Providers configure next-themes and one TanStack Query client per app instance.
- src/app/(workspace)/layout.tsx wraps workspace pages in the same shell. A future login route can live outside the group.
- src/app/globals.css contains both palettes, the 12-column layout, breakpoint gutters, focus styles and reduced-motion rules. The content area is capped at 1280 px.
- src/components/ui/button.tsx is an adapted shadcn/ui primitive using Radix Slot. The drawer and dialogs use Radix. Recharts, Three.js, Fiber and Drei are installed for later phases and are not imported by the layout.
- src/lib/preview.ts holds the fictional records. src/generated/api.ts is the typed backend contract. No server secrets or API URL are required to run the preview.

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
