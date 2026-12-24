import { signIn } from "./helpers";
test.beforeEach(async ({ page }) => {
  await signIn(page);
});
import { test, expect, type Page } from "@playwright/test";

async function ready(page: Page) {
  await expect(
    page
      .getByRole("radiogroup", { name: "Color theme" })
      .first()
      .locator('[data-state="on"]'),
  ).toHaveCount(1);
  await page.evaluate(() => document.fonts.ready);
}
test("responsive layout and theme previews", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await page.goto("/");
  await ready(page);
  await expect(
    page.getByRole("heading", { name: "Job activity" }),
  ).toBeVisible();
  for (const width of [1440, 1280, 768, 360]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(
      page.getByRole("button", { name: "Open navigation" }),
    ).toHaveCount(width <= 1060 ? 1 : 0);
    for (const mode of ["Dark", "Light"]) {
      await page.getByRole("radio", { name: mode, exact: true }).click();
      await expect(page.locator("html")).toHaveClass(mode.toLowerCase());
      await expect(page.locator("body")).toHaveCSS(
        "background-color",
        mode === "Dark" ? "rgb(16, 24, 38)" : "rgb(247, 249, 252)",
      );
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBe(width);
      const starts = await page
        .locator("h1,.running,.recent")
        .evaluateAll((items) =>
          items.map((i) => i.getBoundingClientRect().left),
        );
      expect(new Set(starts).size).toBe(1);
      if (width === 360) expect(starts[0]).toBe(16);
      if (width === 768) expect(starts[0]).toBe(24);
      if (process.env.QX_SCREENSHOTS)
        await page.screenshot({
          path: process.env.QX_SCREENSHOTS + "/" + width + "-" + mode + ".png",
          fullPage: true,
          animations: "disabled",
        });
    }
  }
  expect(errors).toEqual([]);
});
test("follows system, saves explicit choice and exposes the theme at first paint", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.addInitScript(() =>
    requestAnimationFrame(() => {
      document.documentElement.dataset.first =
        document.documentElement.className;
    }),
  );
  await page.goto("/");
  await ready(page);
  await expect(page.locator("html")).toHaveClass("dark");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveClass("light");
  await page.getByRole("radio", { name: "Dark", exact: true }).click();
  await page.reload();
  await ready(page);
  await expect(page.locator("html")).toHaveAttribute("data-first", "dark");
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([
    "qx-theme",
  ]);
});
test("keyboard drawer, settings and live job history", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 820 });
  await page.goto("/");
  await ready(page);
  const menu = page.getByRole("button", { name: "Open navigation" });
  await menu.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  await menu.click();
  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await page
    .getByRole("main")
    .getByRole("radio", { name: "Light", exact: true })
    .click();
  await expect(page.locator("html")).toHaveClass("light");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
  await menu.click();
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await menu.click();
  await page.getByRole("link", { name: "Jobs", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Jobs", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Filter current page").selectOption("CANCELLED");
  await expect(page.getByLabel("Filter current page")).toHaveValue("CANCELLED");
});
