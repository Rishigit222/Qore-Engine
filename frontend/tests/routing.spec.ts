import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { signIn, credentials } from "./helpers";
import type { Decision, Draft, Stored } from "../src/lib/problems";
import type { Experiment } from "../src/lib/routing";

async function setup(page: Page, fixture = "classical-feasible") {
  await signIn(page);
  const draft = JSON.parse(
    readFileSync(
      new URL("../../backend/examples/" + fixture + ".json", import.meta.url),
      "utf8",
    ),
  ) as Draft;
  draft.metadata.title = "F5 routing fixture — " + fixture;
  const me = await page.request.get("/api/v1/auth/me");
  const response = await page.request.post("/api/v1/problems", {
    data: draft,
    headers: { "X-QX-CSRF": (await me.json()).csrf_token },
  });
  expect(response.status()).toBe(201);
  const doc = (await response.json()) as Stored;
  await page.goto("/problems/" + doc.problem_id);
  await page.getByLabel("I reviewed and accept the saved problem.").check();
  await page.getByRole("button", { name: "Confirm problem" }).click();
  await expect(
    page.getByText("Review confirmed", { exact: true }),
  ).toBeVisible();
  const routed = page.waitForResponse(
    (res) =>
      res.url().endsWith("/router/decide") && res.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Recommend solver" }).click();
  const decision = (await (await routed).json()) as Decision;
  const graph = page.getByRole("region", { name: "Routing graph" });
  await expect(graph).toBeVisible();
  await expect(graph.getByText("Loading backend classifications…")).toHaveCount(
    0,
  );
  return { graph, decision, doc };
}
async function capture(page: Page, label: string) {
  const graph = page.getByRole("region", { name: "Routing graph" });
  for (const mode of ["Light", "Dark"]) {
    await page.getByRole("radio", { name: mode, exact: true }).click();
    await expect(page.locator("html")).toHaveClass(mode.toLowerCase());
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(page.viewportSize()!.width);
    if (process.env.QX_F5_SCREENSHOTS)
      await (
        label === "problem-3d" ? page.getByTestId("routing-canvas") : graph
      ).screenshot({
        path: `${process.env.QX_F5_SCREENSHOTS}/${label}-${page.viewportSize()!.width}-${mode}.png`,
        animations: "disabled",
      });
  }
}
test("F5 live routing, accessible reasons, responsive themes and no WebGL fallback", async ({
  page,
}) => {
  test.setTimeout(90000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const { graph, decision } = await setup(page);
  await expect(
    graph.getByText(decision.decision_id, { exact: true }),
  ).toBeVisible();
  await expect(
    graph.getByRole("button", {
      name: /ortools-cp-sat.*Classical CPU.*Recommended/,
    }),
  ).toBeVisible();
  const excluded = Object.entries(decision.excluded)[0];
  expect(excluded).toBeDefined();
  const control = graph.getByRole("button", {
    name: new RegExp("^" + excluded[0] + " .*Excluded"),
  });
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toHaveCSS("clip-path", "inset(50%)");
  await skip.focus();
  await expect(skip).toHaveCSS("clip-path", "none");
  await control.focus();
  await page.keyboard.press("Enter");
  await expect(control).toHaveAttribute("aria-pressed", "true");
  await expect(
    graph.getByRole("region", { name: "Solver inspection" }),
  ).toContainText(excluded[1]);
  await graph.getByRole("button", { name: "List", exact: true }).click();
  await expect(
    graph.getByRole("button", { name: "List", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("routing-canvas")).toHaveCount(0);
  await graph.getByRole("button", { name: "2D", exact: true }).click();
  for (const width of [360, 768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    if (width === 360)
      await expect(
        graph.getByRole("button", { name: "3D", exact: true }),
      ).toBeDisabled();
    await capture(page, "problem-2d");
  }
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(
    graph.getByRole("button", { name: "3D", exact: true }),
  ).toBeDisabled();
  await page.emulateMedia({ reducedMotion: "no-preference" });
  // Explicit test-only simulation of a missing browser graphics capability.
  await page.evaluate(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
      configurable: true,
      value: function (this: HTMLCanvasElement, ...args: unknown[]) {
        return args[0] === "webgl2"
          ? null
          : Reflect.apply(original, this, args);
      },
    });
  });
  await graph.getByRole("button", { name: "3D", exact: true }).click();
  await expect(graph.getByText(/3D unavailable on this browser/)).toBeVisible();
  await expect(
    graph.getByRole("button", { name: "2D", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(
    graph.getByRole("region", { name: "Solver inspection" }),
  ).toContainText(excluded[1]);
});

test("F5 actual saved job decision replay, alternative solver, recoverable evidence and isolation", async ({
  page,
}) => {
  test.setTimeout(90000);
  const { graph, decision } = await setup(page);
  const solver = decision.alternatives.find(
    (candidate) => candidate.solver_id === "exact-enumeration",
  );
  expect(solver).toBeDefined();
  await page
    .getByLabel("Solver", { exact: true })
    .selectOption(solver!.solver_id);
  await page
    .getByLabel("I approve this solver, backend and execution limit.")
    .check();
  await page.getByRole("button", { name: "Queue job" }).click();
  const link = page.getByRole("link", { name: "Open job details" });
  await expect(link).toBeVisible();
  const href = (await link.getAttribute("href"))!;
  const endpoint = "/api/v1/experiments/" + decision.decision_id;
  await page.route("**" + endpoint, (route) => route.fulfill({ status: 503 }));
  await link.click();
  await expect(graph.getByRole("alert")).toContainText("unavailable");
  await page.unroute("**" + endpoint);
  await graph.getByRole("button", { name: "Retry routing evidence" }).click();
  await expect(
    graph.getByRole("button", {
      name: /exact-enumeration.*Alternative · Job solver/,
    }),
  ).toBeVisible();
  await expect(
    graph.getByRole("button", { name: /ortools-cp-sat.*Recommended/ }),
  ).toBeVisible();
  const memory = (await (
    await page.request.get(endpoint)
  ).json()) as Experiment;
  expect(memory.decision).toEqual(decision);
  await page.reload();
  await expect(
    graph.getByRole("button", { name: /exact-enumeration.*Job solver/ }),
  ).toBeVisible();
  for (const width of [360, 768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await capture(page, "job-2d");
  }
  const capable = await page.evaluate(() => {
    const gl = document.createElement("canvas").getContext("webgl2");
    if (!gl) return false;
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  });
  if (capable) {
    await graph.getByRole("button", { name: "3D", exact: true }).click();
    await expect(
      page.getByTestId("routing-canvas").locator(".routing-3d-label").first(),
    ).toBeVisible({ timeout: 25000 });
    await capture(page, "job-3d");
    await graph.getByRole("button", { name: "2D", exact: true }).click();
  } else {
    expect(process.env.QX_REQUIRE_WEBGL).not.toBe("1");
  }
  expect((await page.request.get("/api/v1/experiments")).status()).toBe(200);
  expect((await page.request.get("/api/v1/solvers?limit=1")).status()).toBe(
    422,
  );
  expect(
    (await page.request.post("/api/v1/quantum/devices", { data: {} })).status(),
  ).toBe(404);
  await page.request.post("/api/v1/auth/login", {
    data: {
      ...credentials,
      tenant_id: process.env.QX_TEST_OTHER_TENANT,
      username: "qx.other",
    },
    headers: { "X-QX-CSRF": "login" },
  });
  expect((await page.request.get(endpoint)).status()).toBe(404);
  await page.goto(href);
  await expect(page.getByRole("region", { name: "Routing graph" })).toHaveCount(
    0,
  );
});

test("F5 lazy real 3D canvas, rotate, zoom, reset, exclusions and reduced motion", async ({
  page,
}) => {
  test.setTimeout(90000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const { graph, decision } = await setup(page, "max-cut");
  await expect(
    graph.getByRole("button", { name: /pennylane-qaoa.*Quantum simulator/ }),
  ).toBeVisible();
  await expect(
    graph.getByRole("button", {
      name: /braket-mock.*Mock quantum adapter.*Excluded/,
    }),
  ).toBeVisible();
  await expect(page.getByTestId("routing-canvas")).toHaveCount(0);
  const capable = await page.evaluate(() => {
    const context = document.createElement("canvas").getContext("webgl2");
    if (!context) return false;
    context.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  });
  await graph.getByRole("button", { name: "3D", exact: true }).click();
  if (!capable) {
    await expect(
      graph.getByText(/3D unavailable on this browser/),
    ).toBeVisible();
    // CI machines without WebGL still test the fallback. The software-rendered
    // local verification sets QX_REQUIRE_WEBGL to require actual rendering.
    expect(process.env.QX_REQUIRE_WEBGL).not.toBe("1");
    return;
  }
  const canvas = page.getByTestId("routing-canvas").locator("canvas");
  await expect(canvas).toBeVisible({ timeout: 25000 });
  await expect(
    page.getByTestId("routing-canvas").locator(".routing-3d-label").first(),
  ).toBeVisible({ timeout: 25000 });
  const problemLabel = page
    .getByTestId("routing-canvas")
    .locator(".routing-3d-label")
    .filter({ hasText: /^Problem$/ });
  await expect(problemLabel).toBeVisible();
  await expect
    .poll(() =>
      problemLabel.evaluate((element) => {
        const label = element.getBoundingClientRect();
        const frame = element
          .closest("[data-testid=routing-canvas]")!
          .getBoundingClientRect();
        return (
          label.left >= frame.left + 4 &&
          label.right <= frame.right - 4 &&
          label.top >= frame.top + 4 &&
          label.bottom <= frame.bottom - 4
        );
      }),
    )
    .toBe(true);
  const excluded = Object.entries(decision.excluded)[0];
  // Chosen solid is directly above its projected label (0.57 scene units).
  // Click the actual WebGL canvas at that node, not the equivalent list.
  await canvas.scrollIntoViewIfNeeded();
  const label = page
    .getByTestId("routing-canvas")
    .locator(".routing-3d-label")
    .filter({ hasText: new RegExp("^" + excluded[0] + " · excluded$") });
  const nodeLabel = (await label.boundingBox())!;
  const canvasRect = (await canvas.boundingBox())!;
  const count =
    (decision.selected ? 1 : 0) +
    decision.alternatives.length +
    Object.keys(decision.excluded).length;
  const distance = Math.max(11.5, count * 2.6);
  await page.mouse.click(
    nodeLabel.x + nodeLabel.width / 2,
    nodeLabel.y +
      nodeLabel.height / 2 -
      (canvasRect.height * 0.57) / (2 * distance * Math.tan(Math.PI / 8)),
  );
  await expect(
    graph.getByRole("button", {
      name: new RegExp("^" + excluded[0] + " .*Excluded"),
    }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(
    graph.getByRole("region", { name: "Solver inspection" }),
  ).toContainText(excluded[1]);
  await canvas.scrollIntoViewIfNeeded();
  const box = (await canvas.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.35, box.y + box.height * 0.45);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.45, box.y + box.height * 0.52, {
    steps: 7,
  });
  await page.mouse.up();
  await page.mouse.wheel(0, -120);
  await graph.getByRole("button", { name: "Reset view" }).click();
  await expect(canvas).toBeVisible();
  await expect(
    page.getByTestId("routing-canvas").locator(".routing-3d-label").first(),
  ).toBeVisible();
  for (const width of [768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(
      graph.getByRole("button", { name: "3D", exact: true }),
    ).toHaveAttribute("aria-pressed", "true");
    await capture(page, "problem-3d");
    await expect(canvas).toBeVisible();
  }
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(canvas).toHaveCount(0);
  await expect(
    graph.getByRole("button", { name: "2D", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(
    graph.getByRole("region", { name: "Solver inspection" }),
  ).toContainText(excluded[1]);
});
