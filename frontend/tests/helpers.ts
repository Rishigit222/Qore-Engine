import { expect, type Page } from "@playwright/test";
export const credentials = {
  username: "qx.tester",
  tenant_id: process.env.QX_TEST_TENANT!,
  password: process.env.QX_TEST_PASSWORD!,
};
export async function signIn(page: Page) {
  const res = await page.request.post("/api/v1/auth/login", {
    data: credentials,
    headers: { "X-QX-CSRF": "login" },
  });
  expect(res.status()).toBe(200);
}
export async function fill(page: Page) {
  await page.getByLabel("Tenant ID").fill(credentials.tenant_id);
  await page.getByLabel("Username").fill(credentials.username);
  await page.getByLabel("Password", { exact: true }).fill(credentials.password);
}
