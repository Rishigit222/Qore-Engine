// Playwright-only HTTPS origin. Keep the backend's Secure, __Host- cookie intact.
import next from "next";
import { createServer } from "node:https";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";

const directory = mkdtempSync(join(tmpdir(), "qx-test-"));
const key = join(directory, "localhost.key");
const cert = join(directory, "localhost.pem");
const hostname = "127.0.0.1";
const port = 3100;
const app = next({ dev: false, hostname, port });
await app.prepare();
const handler = app.getRequestHandler();
try {
  execFileSync(
    process.env.QX_OPENSSL ?? "openssl",
    [
      "req",
      "-x509",
      "-newkey",
      "rsa:2048",
      "-nodes",
      "-days",
      "1",
      "-subj",
      "/CN=localhost",
      "-addext",
      "subjectAltName=IP:127.0.0.1,DNS:localhost",
      "-keyout",
      key,
      "-out",
      cert,
    ],
    { stdio: "pipe" },
  );
  createServer(
    { key: readFileSync(key), cert: readFileSync(cert) },
    (req, res) => {
      req.headers["x-forwarded-proto"] = "https";
      void handler(req, res);
    },
  ).listen(port, hostname);
} finally {
  rmSync(directory, { recursive: true, force: true });
}
