import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { credentials, signIn } from "./helpers";
import type { Draft, Stored, Decision } from "../src/lib/problems";
import type { Job } from "../src/lib/jobs";
import type { BenchmarkMetrics, Summary } from "../src/lib/analysis";
import type { CatalogEntry } from "../src/lib/routing";

const api = "/api/v1/";
test.use({ actionTimeout: 15000 });
async function login(page: Page, username: string, tenant_id: string) {
  expect(
    (
      await page.request.post(api + "auth/login", {
        data: { ...credentials, username, tenant_id },
        headers: { "X-QX-CSRF": "login" },
      })
    ).status(),
  ).toBe(200);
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
async function capture(page: Page, label: string) {
  for (const width of [360, 768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    for (const theme of ["Light", "Dark"]) {
      await page.getByRole("radio", { name: theme, exact: true }).click();
      await expect(page.locator("html")).toHaveClass(theme.toLowerCase());
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBe(width);
      if (process.env.QX_F6_SCREENSHOTS)
        await page.screenshot({
          path: `${process.env.QX_F6_SCREENSHOTS}/${label}-${width}-${theme}.png`,
          fullPage: true,
          animations: "disabled",
        });
    }
  }
}

test("F6 authentic catalog, available and unavailable devices, capability filters and recovery", async ({
  page,
}) => {
  test.setTimeout(90000);
  await page.goto("/solvers");
  await expect(page).toHaveURL(/login\?next=%2Fsolvers/);
  await signIn(page);
  await page.goto("/solvers");
  const section = page.getByRole("region", { name: "Solver registry" });
  await expect(section.getByRole("table")).toBeVisible();
  await expect(
    section.getByText("Quantum simulator", { exact: true }),
  ).toBeVisible();
  await expect(
    section.getByText("Mock quantum adapter", { exact: true }),
  ).toBeVisible();
  const entries = (await (
    await page.request.get(api + "solvers")
  ).json()) as CatalogEntry[];
  expect(await section.locator("tbody tr").count()).toBe(entries.length);
  await page
    .getByLabel("Availability", { exact: true })
    .selectOption("unavailable");
  expect(await section.locator("tbody tr").count()).toBe(
    entries.filter((e) => !("backend" in e)).length,
  );
  await page.getByLabel("Search solver ID").fill("braket");
  await expect(
    section.getByText("Physical QPU", { exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Availability", { exact: true })
    .selectOption("available");
  await page.getByLabel("Search solver ID").fill("ortools");
  const row = section.locator("tbody tr").filter({ hasText: "ortools-cp-sat" });
  await row.locator("summary").first().click();
  await expect(row.getByText("Hardware", { exact: true })).toBeVisible();
  await page.getByLabel("Search solver ID").fill("");
  await page.getByLabel("Availability", { exact: true }).selectOption("all");
  await capture(page, "solvers");
  await page.route("**/api/v1/solvers", (route) =>
    route.fulfill({ status: 503 }),
  );
  await page.reload();
  await expect(section.getByRole("alert")).toContainText("unavailable");
  await page.unroute("**/api/v1/solvers");
  await section.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(section.getByRole("table")).toBeVisible();
});

test("F6 stored routed job evidence, server filters, absent prediction and tenant isolation", async ({
  page,
}) => {
  test.setTimeout(90000);
  await signIn(page);
  const draft = JSON.parse(
    readFileSync(
      new URL(
        "../../backend/examples/classical-feasible.json",
        import.meta.url,
      ),
      "utf8",
    ),
  ) as Draft;
  draft.metadata.title = "F6 experiment fixture";
  const created = await post(page, "problems", draft);
  expect(created.status()).toBe(201);
  const doc = (await created.json()) as Stored;
  const { problem_id, ...reviewed_problem } = doc;
  expect(
    (
      await post(page, "compiler/confirm", {
        problem_id,
        reviewed_problem,
        confirmed: true,
      })
    ).status(),
  ).toBe(200);
  const response = await post(page, "router/decide", { problem_id });
  expect(response.status()).toBe(200);
  const decision = (await response.json()) as Decision;
  const submitted = await post(
    page,
    "jobs",
    {
      problem_id,
      decision_id: decision.decision_id,
      solver_id: "ortools-cp-sat",
    },
    "f6-" + decision.decision_id,
  );
  expect(submitted.status()).toBe(202);
  const job = (await submitted.json()) as Job;
  await expect
    .poll(
      async () =>
        (await (await page.request.get(api + "jobs/" + job.job_id)).json())
          .status,
      { timeout: 35000 },
    )
    .toBe("COMPLETED");
  await page.goto("/experiments");
  const section = page.getByRole("region", { name: "Experiment history" });
  await expect(section.getByRole("table")).toBeVisible();
  await page.getByLabel("Problem ID (optional)").fill("not-a-uuid");
  await page.getByRole("button", { name: "Apply filter" }).click();
  await expect(section.getByRole("alert")).toContainText(
    "valid full problem UUID",
  );
  await page.getByLabel("Problem ID (optional)").fill(problem_id);
  await page.getByRole("button", { name: "Apply filter" }).click();
  await page.getByLabel("Record type").selectOption("job");
  const selected = section.getByRole("button", {
    name: "Inspect experiment " + job.job_id,
  });
  await expect(selected).toBeVisible();
  await expect(section.locator("tbody tr")).toHaveCount(1);
  await selected.focus();
  await page.keyboard.press("Enter");
  const evidence = page.getByRole("region", { name: "Experiment evidence" });
  await expect(
    evidence.getByRole("heading", { name: "Recorded execution" }),
  ).toBeVisible();
  await expect(
    evidence.getByText("Classical CPU", { exact: true }),
  ).toBeVisible();
  await expect(
    evidence.getByText(/No matching recorded prediction/),
  ).toBeVisible();
  await expect(
    evidence.getByRole("link", { name: "Open live job" }),
  ).toHaveAttribute("href", "/jobs/" + job.job_id);
  await capture(page, "experiments");
  expect(
    (await page.request.get(api + "experiments?kind=invalid")).status(),
  ).toBe(422);
  expect(
    (await page.request.get(api + "experiments?problem_id=invalid")).status(),
  ).toBe(422);
  expect(
    (
      await page.request.get(api + "experiments?kind=job&kind=decision")
    ).status(),
  ).toBe(422);
  expect(
    (await page.request.post(api + "experiments", { data: {} })).status(),
  ).toBe(404);
  await login(page, "qx.other", process.env.QX_TEST_OTHER_TENANT!);
  expect(
    (await page.request.get(api + "experiments/" + job.job_id)).status(),
  ).toBe(404);
  expect(await (await page.request.get(api + "experiments")).json()).toEqual(
    [],
  );
  await page.goto("/experiments");
  await expect(section.getByText(/No experiment records match/)).toBeVisible();
});

test("F6 actual offline benchmarks, runtime chart, filters, empty states and account scope", async ({
  page,
}) => {
  test.setTimeout(90000);
  await login(page, "qx.bench", process.env.QX_TEST_BENCH_TENANT!);
  await page.goto("/benchmarks");
  const section = page.getByRole("region", { name: "Benchmark observations" });
  await expect(section.getByRole("table")).toBeVisible();
  const rows = (await (
    await page.request.get(api + "analytics/benchmarks")
  ).json()) as BenchmarkMetrics[];
  expect(rows.length).toBeGreaterThanOrEqual(2);
  expect(
    rows.every((r) => r.observations === 1 && r.mean_runtime_seconds >= 0),
  ).toBe(true);
  await expect(section.locator("tbody tr")).toHaveCount(rows.length);
  await expect(section.locator(".recharts-wrapper")).toBeVisible();
  await expect(
    page.getByText(/No recorded routing decisions match/),
  ).toBeVisible();
  await page.getByLabel("Filter solver ID").fill("no-such-solver");
  await expect(
    section.getByText(/No recorded benchmark observations match/),
  ).toBeVisible();
  await page.getByLabel("Filter solver ID").fill("");
  await expect(section.getByRole("table")).toBeVisible();
  await capture(page, "benchmarks");
  const history = (await (
    await page.request.get(api + "experiments?kind=benchmark")
  ).json()) as Summary[];
  expect(history.length).toBeGreaterThanOrEqual(2);
  await page.goto("/experiments");
  await page.getByLabel("Record type").selectOption("benchmark");
  await page
    .getByRole("button", {
      name: "Inspect experiment " + history[0].experiment_id,
    })
    .click();
  await expect(
    page.getByRole("heading", { name: "Offline benchmark observation" }),
  ).toBeVisible();
  await login(page, "qx.other", process.env.QX_TEST_OTHER_TENANT!);
  expect(
    await (await page.request.get(api + "analytics/benchmarks")).json(),
  ).toEqual([]);
  await page.goto("/benchmarks");
  await expect(
    section.getByText(/No recorded benchmark observations match/),
  ).toBeVisible();
});
