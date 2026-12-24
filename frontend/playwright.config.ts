import { defineConfig } from "@playwright/test";

import { randomBytes, randomUUID } from "node:crypto";

process.env.QX_TEST_TENANT ??= randomUUID();
process.env.QX_TEST_OTHER_TENANT ??= randomUUID();
process.env.QX_TEST_BENCH_TENANT ??= randomUUID();
process.env.QX_TEST_PASSWORD ??= randomBytes(32).toString("hex");
const python =
  process.platform === "win32"
    ? "..\\backend\\.venv\\Scripts\\python.exe"
    : "../backend/.venv/bin/python";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: {
    baseURL: "https://127.0.0.1:3100",
    ignoreHTTPSErrors: true,
    browserName: "chromium",
    launchOptions: {
      executablePath: process.env.QX_CHROME,
      args: process.env.QX_CHROME_ARGS?.split(" "),
    },
  },
  webServer: [
    {
      command: python + " scripts/test_backend.py",
      url: "http://127.0.0.1:8112/ready",
      timeout: 60000,
    },
    {
      env: { QX_API_ORIGIN: "http://127.0.0.1:8112" },
      command: "node scripts/test_https.mjs",
      url: "https://127.0.0.1:3100",
      ignoreHTTPSErrors: true,
      timeout: 60000,
    },
  ],
});
