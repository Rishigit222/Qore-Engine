import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { credentials, signIn } from "./helpers";
import type { Draft, Stored, Decision } from "../src/lib/problems";
import type { Job } from "../src/lib/jobs";
import { submission, active, executionKind } from "../src/lib/jobs";

const api = "/api/v1/";
test.use({ actionTimeout: 15000 });
function sample(name: string) {
  return JSON.parse(
    readFileSync(
      new URL("../../backend/examples/" + name + ".json", import.meta.url),
      "utf8",
    ),
  ) as Draft;
}
async function post(page: Page, path: string, data: unknown, key?: string) {
  const me = await page.request.get(api + "auth/me");
  expect(me.status()).toBe(200);
  return page.request.post(api + path, {
    data,
    headers: {
      "X-QX-CSRF": (await me.json()).csrf_token,
      ...(key ? { "Idempotency-Key": key } : {}),
    },
  });
}
async function setup(page: Page, name: string) {
  const draft = sample(name);
  draft.metadata.title = "F4 test — " + draft.metadata.title;
  const created = await post(page, "problems", draft);
  expect(created.status()).toBe(201);
  const doc = (await created.json()) as Stored;
  await page.goto("/problems/" + doc.problem_id);
  await page.getByLabel("I reviewed and accept the saved problem.").check();
  await page.getByRole("button", { name: "Confirm problem" }).click();
  await expect(
    page.getByText("Review confirmed", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Recommend solver" }).click();
  await expect(
    page.getByRole("heading", { name: "Queue execution" }),
  ).toBeVisible();
  return doc;
}
async function queue(page: Page, solver: string) {
  await page.getByLabel("Solver", { exact: true }).selectOption(solver);
  await expect(page.getByRole("button", { name: "Queue job" })).toBeDisabled();
  await page
    .getByLabel("I approve this solver, backend and execution limit.")
    .check();
  await page.getByRole("button", { name: "Queue job" }).click();
  await expect(
    page.getByRole("link", { name: "Open job details" }),
  ).toBeVisible();
  const href = (await page
    .getByRole("link", { name: "Open job details" })
    .getAttribute("href"))!;
  await page.getByRole("link", { name: "Open job details" }).click();
  return href;
}
async function screenshotThemes(page: Page, name: string) {
  for (const width of [360, 768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    for (const mode of ["Light", "Dark"]) {
      await page.getByRole("radio", { name: mode, exact: true }).click();
      await expect(page.locator("html")).toHaveClass(mode.toLowerCase());
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBe(width);
      if (process.env.QX_SCREENSHOTS)
        await page.screenshot({
          path:
            process.env.QX_SCREENSHOTS +
            "/" +
            name +
            "-" +
            width +
            "-" +
            mode +
            ".png",
          fullPage: true,
          animations: "disabled",
        });
    }
  }
}
test("F4 real CPU job submission, replay, results and independent verification", async ({
  page,
}) => {
  test.setTimeout(90000);
  await signIn(page);
  const doc = await setup(page, "classical-feasible");
  const href = await queue(page, "ortools-cp-sat");
  const jobId = href.split("/").at(-1)!;
  await expect(
    page.getByRole("heading", { name: "Execution outcome" }),
  ).toBeVisible({ timeout: 30000 });
  const job = (await (
    await page.request.get(api + "jobs/" + jobId)
  ).json()) as Job;
  expect(job.status).toBe("COMPLETED");
  const replay = await post(
    page,
    "jobs",
    {
      problem_id: doc.problem_id,
      decision_id: job.decision_id,
      solver_id: "ortools-cp-sat",
    },
    "qx-" + job.decision_id + "-ortools-cp-sat",
  );
  expect(replay.status()).toBe(202);
  expect((await replay.json()).job_id).toBe(jobId);
  await expect(page.getByText("Solver reports optimal")).toBeVisible();
  await expect(
    page.getByText("Recorded candidate validation passed"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Independently verify" }).click();
  await expect(page.getByText("Independent evaluation accepted")).toBeVisible();
  await expect(page.locator(".verdict-list")).toContainText("FeasibleYes");
  await expect(page.locator(".verdict-list")).toContainText(
    "Best found (evaluated batch)Yes",
  );
  await expect(page.locator(".verdict-list")).toContainText(
    "Proven optimalYes",
  );
  await expect(
    page.getByText("Recomputed objective", { exact: true }).locator(".."),
  ).toContainText("4");
  await screenshotThemes(page, "verified-job");
  await page.goto("/jobs");
  await expect(
    page.getByRole("link").filter({ hasText: jobId.slice(0, 8) }),
  ).toBeVisible();
  await screenshotThemes(page, "history");
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Job activity" }),
  ).toBeVisible();
  await expect(
    page.getByText("Validation passed", { exact: true }).first(),
  ).toBeVisible();
  await screenshotThemes(page, "overview");
});
test("F4 actual queued cancellation, no paid submissions and isolated job access", async ({
  page,
}) => {
  test.setTimeout(60000);
  await signIn(page);
  const doc = await setup(page, "classical-feasible");
  const forbidden = await post(
    page,
    "jobs",
    {
      problem_id: doc.problem_id,
      decision_id: doc.problem_id,
      solver_id: "braket",
      options: { allow_paid: true, max_cost_usd: 1 },
    },
    "test-paid",
  );
  expect(forbidden.status()).toBe(422);
  const href = await queue(page, "ortools-cp-sat");
  await page.getByLabel("Request cancellation of this job.").check();
  await page.getByRole("button", { name: "Cancel job" }).click();
  await expect(
    page.getByText("CANCELLED", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByText("No execution record is available for this job."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Cancel job" })).toHaveCount(0);
  for (const [username, tenant_id] of [
    ["qx.other", process.env.QX_TEST_OTHER_TENANT!],
    ["qx.viewer", credentials.tenant_id],
  ]) {
    expect(
      (
        await page.request.post(api + "auth/login", {
          data: { ...credentials, username, tenant_id },
          headers: { "X-QX-CSRF": "login" },
        })
      ).status(),
    ).toBe(200);
    expect((await page.request.get(api + href.slice(1))).status()).toBe(404);
    await page.goto(href);
    await expect(page.locator("main [role=alert]")).toContainText(
      "Unable to load job",
    );
    const denied = await post(page, href.slice(1) + "/cancel", null);
    expect([403, 404]).toContain(denied.status());
  }
});
test("F4 genuine PennyLane simulation and classical comparison", async ({
  page,
}) => {
  test.setTimeout(90000);
  await signIn(page);
  await setup(page, "max-cut");
  await queue(page, "pennylane-qaoa");
  await expect(
    page.getByRole("heading", {
      name: "Quantum provenance and classical baseline",
    }),
  ).toBeVisible({ timeout: 45000 });
  await expect(
    page.getByText("Quantum simulator", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByText("Baseline optimum", { exact: true }).locator(".."),
  ).toContainText("5");
  await expect(
    page.getByText("These records do not establish quantum advantage."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Independently verify" }).click();
  await expect(page.getByText("Independent evaluation accepted")).toBeVisible();
  await screenshotThemes(page, "simulator-job");
});
test("F4 guarded job deep links and recoverable read error", async ({
  page,
}) => {
  const id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  await page.goto("/jobs/" + id);
  await expect(page).toHaveURL(/login\?next=%2Fjobs%2F/);
  await signIn(page);
  await page.route("**/api/v1/jobs?*", (route) =>
    route.fulfill({ status: 503 }),
  );
  await page.goto("/jobs");
  await expect(page.locator("main [role=alert]")).toContainText("unavailable");
  await page.unroute("**/api/v1/jobs?*");
  await page.getByRole("button", { name: "Retry loading jobs" }).click();
  await expect(page.locator("main [role=alert]")).toHaveCount(0);
});
test("F4 submission and provenance logic", () => {
  const decision = {
    problem_id: "p",
    decision_id: "d",
    selected: { solver_id: "ortools-cp-sat", cost_usd: 0 },
    alternatives: [{ solver_id: "braket", cost_usd: 0 }],
  } as Decision;
  expect(submission(decision, "ortools-cp-sat")).toEqual({
    body: { problem_id: "p", decision_id: "d", solver_id: "ortools-cp-sat" },
    key: "qx-d-ortools-cp-sat",
  });
  expect(() => submission(decision, "braket")).toThrow();
  expect(active({ status: "QUEUED" } as Job)).toBe(true);
  expect(active({ status: "TIMEOUT" } as Job)).toBe(false);
  expect(executionKind({ quantum: { mode: "mock" } } as never)).toBe(
    "Mock quantum adapter",
  );
  expect(executionKind({ quantum: { mode: "simulator" } } as never)).toBe(
    "Quantum simulator",
  );
  expect(executionKind({ quantum: { mode: "qpu" } } as never)).toBe(
    "Physical QPU",
  );
});
