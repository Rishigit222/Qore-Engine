# Project QX · F0 wireframes

Open QX-F0.html in a browser. This is an offline review file, separate from the future Next.js application. On Windows after downloading the file to Downloads, run this in PowerShell.

```powershell
Start-Process "$HOME\Downloads\QX-F0.html"
```

Use the top strip to change page or theme. It belongs to the review tool. The production login page will have no sidebar or review strip. All inputs are read-only. No credentials are needed.

- **Login** – Choose Sign in, use the sample tenant ID, and select Sign in again. An invalid field gets an inline explanation. In F2 carry the requested internal page through login and reject external redirect URLs.
- **Overview** – Open View job for the running state, or Batch cost minimization for the completed state. Recent activity uses job timestamps because the problem API currently sorts by ID. Verification totals must be based on evaluation evidence. A completed job alone cannot count as verified.
- **Job** – Switch between sample states, cancel a sample job, expand View assignment or inspect the rejected simulator. The timeline uses job timestamps. Independent evaluation has its own evidence section. Best found refers only to the evaluated comparison set. Proven optimal requires independent proof. The 2D path sketches the later F5 view. No solver is called. Any paid QPU submission will require a separate cost review before submission.

All names, IDs, charts, solver decisions, objectives and times are fictional examples. Inactive navigation labels show placement only. Loading, failure, empty and live states, real authentication, generated types, dependencies and deployment belong to later phases.

## Review checks

Screenshots are named by CSS viewport width, theme and state (0 login, 1 overview, 2 completed job, 3 running job). Checked 360, 768, 1280 and 1440 px at 900 px viewport height in Chromium. The captured full-page images include content below the fold. The smallest calculated text contrast for the supplied text and semantic colors against surface and background was 4.67:1 in light mode and 6.67:1 in dark mode. These checks do not certify full accessibility.

## Licenses

IBM Plex Sans Regular and Bold and IBM Plex Mono Regular are embedded unmodified under the SIL Open Font License 1.1. The full license appears in the file footer. See https://github.com/IBM/plex. The icons and routing illustration are original inline SVG. This file has no third-party JavaScript or network dependencies. The application stack and license inventory start in F1.
