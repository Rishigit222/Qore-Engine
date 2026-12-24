import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { credentials, fill, signIn } from "./helpers";
import type { Draft, Stored } from "../src/lib/problems";

const api = "/api/v1/";
const sample = JSON.parse(
  readFileSync(
    new URL("../../backend/examples/classical-feasible.json", import.meta.url),
    "utf8",
  ),
) as Draft;
async function token(page: Page) {
  const me = await page.request.get(api + "auth/me");
  expect(me.status()).toBe(200);
  return (await me.json()).csrf_token as string;
}
async function post(page: Page, path: string, data: unknown) {
  return page.request.post(api + path, {
    data,
    headers: { "X-QX-CSRF": await token(page) },
  });
}
async function createSample(page: Page) {
  const res = await post(page, "problems", sample);
  expect(res.status()).toBe(201);
  return (await res.json()) as Stored;
}
async function loginAs(
  page: Page,
  username: string,
  tenant_id = credentials.tenant_id,
) {
  expect(
    (
      await page.request.post(api + "auth/login", {
        data: { ...credentials, username, tenant_id },
        headers: { "X-QX-CSRF": "login" },
      })
    ).status(),
  ).toBe(200);
}
async function checkBothThemes(page: Page, name: string) {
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
          path: `${process.env.QX_SCREENSHOTS}/${name}-${width}-${mode}.png`,
          fullPage: true,
          animations: "disabled",
        });
    }
  }
}
test("F3 compiler clarification, edited schema validation, explicit confirmation and saved list", async ({
  page,
}) => {
  await page.goto("/problems/new");
  await expect(page).toHaveURL(/\/login\?next=%2Fproblems%2Fnew$/);
  await fill(page);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/problems\/new$/);
  await page.getByLabel("Problem description").fill("Minimize 4 workers");
  await page.getByRole("button", { name: "Generate draft" }).click();
  await expect(
    page.getByRole("heading", { name: "More information needed" }),
  ).toBeVisible();
  await expect(
    page.getByText("Provider: mock (local mock)", { exact: false }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Save problem" })).toHaveCount(
    0,
  );
  await page.getByLabel("Time limit (seconds)").fill("30");
  await page.getByLabel("Budget", { exact: true }).fill("0");
  await page.getByLabel("Currency").fill("USD");
  await page
    .getByLabel("Additional clauses (one per line)")
    .fill("workers is an integer from 0 to 10\nworkers must be at least 3");
  await page.getByRole("button", { name: "Submit clarification" }).click();
  await expect(page.getByText("Schema validated")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Compiler assumptions" }),
  ).toBeVisible();
  const editor = page.getByLabel("QX-IR JSON");
  const draft = JSON.parse(await editor.inputValue()) as Draft;
  expect(draft.policy.budget).toBe(0);
  expect(draft.variables?.[0]).toMatchObject({
    name: "workers",
    lower: 0,
    upper: 10,
  });
  draft.metadata.title = "Reviewed worker capacity";
  const original = draft.constraints!;
  draft.constraints = [
    { name: "invalid", operator: ">=", rhs: 3, coefficients: { missing: 1 } },
  ];
  await editor.fill(JSON.stringify(draft));
  await expect(
    page.getByRole("button", { name: "Save problem" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Validate JSON" }).click();
  await expect(page.locator("main [role=alert]")).toContainText(
    "backend rejected",
  );
  draft.constraints = original;
  await editor.fill(JSON.stringify(draft));
  await page.getByRole("button", { name: "Validate JSON" }).click();
  await expect(page.getByText("Schema validated")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Save problem" }),
  ).toBeDisabled();
  await page
    .getByLabel("I reviewed the normalized draft and any assumptions.")
    .check();
  await page.getByRole("button", { name: "Save problem" }).click();
  await expect(page.getByText("Problem saved", { exact: true })).toBeVisible();
  const href = await page
    .getByRole("link", { name: "Open problem details" })
    .getAttribute("href");
  const id = href!.split("/").at(-1)!;
  expect((await post(page, "router/decide", { problem_id: id })).status()).toBe(
    409,
  );
  await expect(
    page.getByRole("button", { name: "Recommend solver" }),
  ).toBeDisabled();
  await page.getByLabel("I reviewed and accept the saved problem.").check();
  await page.getByRole("button", { name: "Confirm problem" }).click();
  await expect(
    page.getByText("Review confirmed", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Open problem details" }).click();
  await expect(page).toHaveURL(new RegExp("/problems/" + id + "$"));
  await expect(
    page.getByRole("heading", { name: "Reviewed worker capacity" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "All problems" }).click();
  await expect(
    page.getByRole("link", { name: "Reviewed worker capacity" }),
  ).toHaveAttribute("href", href!);
});
test("F3 structured cloud problem review, extract features, route, responsive evidence", async ({
  page,
}) => {
  test.setTimeout(90000);
  await signIn(page);
  await page.goto("/problems/new");
  await checkBothThemes(page, "describe");
  await page.getByRole("button", { name: "Enter QX-IR JSON" }).click();
  await page.getByLabel("QX-IR JSON").fill(JSON.stringify(sample, null, 2));
  await page.getByRole("button", { name: "Validate JSON" }).click();
  await expect(page.getByText("Schema validated")).toBeVisible();
  await checkBothThemes(page, "review");
  await page
    .getByLabel("I reviewed the normalized draft and any assumptions.")
    .check();
  await page.getByRole("button", { name: "Save problem" }).click();
  await expect(page.getByText("Problem saved", { exact: true })).toBeVisible();
  await page.getByLabel("I reviewed and accept the saved problem.").check();
  await page.getByRole("button", { name: "Confirm problem" }).click();
  await expect(
    page.getByText("Review confirmed", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Open problem details" }).click();
  await expect(
    page.getByRole("heading", { name: "Problem details", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Extract features" }).click();
  await expect(
    page.getByText("Formulation units", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Recommend solver" }).click();
  await expect(page.getByText(/rule based · rules/)).toBeVisible();
  await expect(
    page.getByText("Selected solver", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Cloud inventory" }),
  ).toBeVisible();
  await checkBothThemes(page, "detail");
  await page.getByRole("link", { name: "All problems" }).click();
  await expect(
    page.getByRole("link", { name: sample.metadata.title, exact: true }),
  ).toBeVisible();
  await checkBothThemes(page, "library");
});
test("F3 isolated tenants, viewer permissions, proxy allowlist and errors", async ({
  page,
}) => {
  await signIn(page);
  const doc = await createSample(page);
  expect(
    (await page.request.post(api + "problems", { data: sample })).status(),
  ).toBe(403);
  const csrf = await token(page);
  expect(
    (
      await page.request.post(api + "compiler/confirm", {
        data: {},
        headers: { "X-QX-CSRF": csrf, Origin: "https://outside.invalid" },
      })
    ).status(),
  ).toBe(403);
  expect((await post(page, "jobs", {})).status()).toBe(422);
  expect((await post(page, "compute/classical", {})).status()).toBe(404);
  expect(
    (
      await page.request.get(
        api + "problems?tenant_id=" + process.env.QX_TEST_OTHER_TENANT,
      )
    ).status(),
  ).toBe(422);
  expect(
    (
      await post(page, "compiler/confirm", {
        problem_id: doc.problem_id,
        reviewed_problem: { ...sample, metadata: { title: "Different" } },
        confirmed: true,
      })
    ).status(),
  ).toBe(409);
  await loginAs(page, "qx.other", process.env.QX_TEST_OTHER_TENANT!);
  expect(
    (await page.request.get(api + "problems/" + doc.problem_id)).status(),
  ).toBe(404);
  await page.goto("/problems");
  await expect(page.getByText("No problems yet")).toBeVisible();
  await page.goto("/problems/" + doc.problem_id);
  await expect(page.locator("main [role=alert]")).toContainText(
    "Problem not found",
  );
  await loginAs(page, "qx.viewer");
  await page.goto("/problems");
  await expect(page.getByRole("link", { name: "New problem" })).toHaveCount(0);
  await page.goto("/problems/" + doc.problem_id);
  await expect(page.getByText("Viewer access is read-only.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Confirm problem" }),
  ).toHaveCount(0);
  expect((await post(page, "problems", sample)).status()).toBe(403);
});
test("F3 temporary provider failure retains source and creates nothing", async ({
  page,
}) => {
  await signIn(page);
  await page.goto("/problems");
  const before = (
    (await (await page.request.get(api + "problems")).json()) as Stored[]
  ).length;
  await page.goto("/problems/new");
  await page.getByLabel("Problem description").fill("Minimize 4 workers");
  // Explicitly simulated browser-facing gateway failure; real backend for all other requests.
  await page.route("**/api/v1/compiler/parse", (route) =>
    route.fulfill({ status: 503 }),
  );
  await page.getByRole("button", { name: "Generate draft" }).click();
  await expect(page.locator("main [role=alert]")).toContainText("unavailable");
  await expect(page.getByLabel("Problem description")).toHaveValue(
    "Minimize 4 workers",
  );
  expect(
    ((await (await page.request.get(api + "problems")).json()) as Stored[])
      .length,
  ).toBe(before);
});
