import { test, expect } from "@playwright/test";
import { credentials, fill, signIn } from "./helpers";
const api = "/api/v1/auth/";
const name = "__Host-qx_session";
test("sign-in returns to settings, shows real identity and revokes on logout", async ({
  page,
  context,
}) => {
  await page.goto("/settings");
  await expect(page).toHaveURL(/\/login\?next=%2Fsettings/);
  await expect(page.locator(".rail")).toHaveCount(0);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("form").getByRole("alert")).toHaveCount(3);
  await expect(page.getByLabel("Tenant ID")).toBeFocused();
  await fill(page);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByText(credentials.username)).toBeVisible();
  await expect(page.getByText("operator", { exact: true })).toBeVisible();
  const cookie = (await context.cookies()).find((c) => c.name === name)!;
  expect(cookie).toMatchObject({
    httpOnly: true,
    secure: true,
    sameSite: "Strict",
    path: "/",
  });
  expect(await page.evaluate(() => document.cookie)).not.toContain(name);
  expect(
    await page.evaluate(() => [
      ...Object.keys(localStorage),
      ...Object.keys(sessionStorage),
    ]),
  ).toEqual([]);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect((await context.cookies()).some((c) => c.name === name)).toBe(false);
  await context.addCookies([cookie]);
  await page.goto("/");
  await expect(page).toHaveURL(/\/login\?next=%2F$/);
  await expect(page.getByText("Running job")).toHaveCount(0);
});
test("rejects forged sessions, external redirects and invalid credentials", async ({
  page,
  context,
}) => {
  await context.addCookies([
    {
      name,
      value: "a".repeat(32) + "." + "a".repeat(43),
      url: "https://127.0.0.1/",
      secure: true,
    },
  ]);
  await page.goto("/");
  await expect(page).toHaveURL(/\/login/);
  await page.goto("/login?next=%2F%2Foutside.invalid");
  await fill(page);
  await page
    .getByLabel("Password", { exact: true })
    .fill(credentials.password + "wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("form").getByRole("alert")).toContainText(
    "Check your tenant",
  );
  await fill(page);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("https://127.0.0.1:3100/");
  await page.goto("/login");
  await expect(page).toHaveURL("https://127.0.0.1:3100/");
});
test("CSRF, cross-origin and non-auth paths fail closed", async ({ page }) => {
  const post = async (path: string, headers: Record<string, string>) =>
    (
      await page.request.post(api + path, { headers, data: credentials })
    ).status();
  expect(await post("login", {})).toBe(403);
  expect(
    await post("login", {
      "X-QX-CSRF": "login",
      Origin: "https://outside.invalid",
    }),
  ).toBe(403);
  expect(
    await post("login", {
      "X-QX-CSRF": "login",
      "Sec-Fetch-Site": "same-site",
    }),
  ).toBe(403);
  expect(await post("jobs", {})).toBe(404);
  await signIn(page);
  expect(await post("logout", { "X-QX-CSRF": "invalid" })).toBe(403);
  const me = await page.request.get(api + "me");
  expect(me.status()).toBe(200);
  expect(me.headers()["cache-control"]).toContain("no-store");
  const html = await (await page.request.get("/")).text();
  expect(html).not.toContain((await me.json()).csrf_token);
});
test("login fits both themes at all widths", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("radio", { name: "System" })).toBeChecked();
  for (const width of [360, 768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    for (const mode of ["Dark", "Light"]) {
      await page.getByRole("radio", { name: mode }).click();
      await expect(page.locator("html")).toHaveClass(mode.toLowerCase());
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBe(width);
      if (process.env.QX_SCREENSHOTS)
        await page.screenshot({
          path:
            process.env.QX_SCREENSHOTS +
            "/login-" +
            width +
            "-" +
            mode +
            ".png",
          fullPage: true,
        });
    }
  }
});
