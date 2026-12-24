import type { NextRequest } from "next/server";
import { backendRequest } from "@/lib/session";
import { uuidPattern } from "@/lib/auth";

type Context = RouteContext<"/api/v1/[...resource]">;
const headers = {
  "Cache-Control": "private, no-store",
  "X-Content-Type-Options": "nosniff",
};
const maxBytes = 2 * 1024 * 1024;
const empty = (status: number) => new Response(null, { status, headers });

// Explicit F3–F6 endpoint allowlist. No generic upstream or direct compute proxy.
function allowed(parts: string[], method: "GET" | "POST") {
  const [group, id, action] = parts;
  if (method === "GET")
    return (
      ((group === "problems" || group === "jobs") &&
        (parts.length === 1 || (parts.length === 2 && uuidPattern.test(id)))) ||
      ((group === "executions" || group === "experiments") &&
        parts.length === 2 &&
        uuidPattern.test(id)) ||
      ((group === "solvers" || group === "experiments") &&
        parts.length === 1) ||
      (group === "analytics" &&
        parts.length === 2 &&
        ["routing", "benchmarks"].includes(id)) ||
      (group === "quantum" && parts.length === 2 && id === "devices")
    );
  return (
    (group === "problems" &&
      (parts.length === 1 ||
        (parts.length === 3 &&
          uuidPattern.test(id) &&
          action === "features"))) ||
    (group === "compiler" &&
      parts.length === 2 &&
      ["parse", "clarify", "validate", "confirm"].includes(id)) ||
    (group === "router" && parts.length === 2 && id === "decide") ||
    (group === "jobs" &&
      (parts.length === 1 ||
        (parts.length === 3 && uuidPattern.test(id) && action === "cancel"))) ||
    (group === "evaluations" && parts.length === 1)
  );
}
async function forward(response: Response) {
  if (!response.ok)
    return empty(
      [401, 403, 404, 409, 413, 422, 429, 502, 503].includes(response.status)
        ? response.status
        : 503,
    );
  if (!response.headers.get("content-type")?.startsWith("application/json"))
    return empty(503);
  return new Response(response.body, {
    status: response.status,
    headers: { ...headers, "Content-Type": "application/json" },
  });
}
export async function GET(req: NextRequest, ctx: Context) {
  const { resource } = await ctx.params;
  if (!allowed(resource, "GET")) return empty(404);
  const query = new URLSearchParams();
  for (const [name, value] of req.nextUrl.searchParams) {
    const group = resource[0];
    const listing =
      resource.length === 1 &&
      ["problems", "jobs", "experiments"].includes(group);
    const pagination =
      ["limit", "offset"].includes(name) && /^\d{1,10}$/.test(value);
    const experimentFilter =
      group === "experiments" &&
      ((name === "kind" &&
        ["decision", "job", "benchmark", "execution"].includes(value)) ||
        (name === "problem_id" && uuidPattern.test(value)));
    if (!listing || query.has(name) || !(pagination || experimentFilter))
      return empty(422);
    query.set(name, value);
  }
  return forward(
    await backendRequest(
      "/api/v1/" +
        resource.join("/") +
        (query.size ? "?" + query.toString() : ""),
      "GET",
    ),
  );
}
export async function POST(req: NextRequest, ctx: Context) {
  const { resource } = await ctx.params;
  if (!allowed(resource, "POST")) return empty(404);
  if (
    req.nextUrl.search ||
    req.headers.get("content-type")?.split(";")[0] !== "application/json"
  )
    return empty(422);
  const csrf = req.headers.get("X-QX-CSRF");
  const site = req.headers.get("Sec-Fetch-Site");
  const source = req.headers.get("Origin");
  if (
    !csrf ||
    (site && site !== "same-origin") ||
    (source && source !== req.nextUrl.protocol + "//" + req.headers.get("host"))
  )
    return empty(403);
  if (Number(req.headers.get("content-length")) > maxBytes) return empty(413);
  // Bound the actual streamed body, including requests without Content-Length.
  const reader = req.body?.getReader();
  if (!reader) return empty(422);
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let size = 0,
    body = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maxBytes) {
        await reader.cancel();
        return empty(413);
      }
      body += decoder.decode(value, { stream: true });
    }
    body += decoder.decode();
  } catch {
    return empty(422);
  }
  // F4 supports only local execution. Paid submissions require a separately
  // reviewed cost/consent flow, and cannot be smuggled through this gateway.
  let key: string | undefined;
  if (resource.length === 1 && resource[0] === "jobs") {
    key = req.headers.get("Idempotency-Key") ?? undefined;
    if (!key || !/^[a-zA-Z0-9._:-]{1,128}$/.test(key)) return empty(422);
    try {
      const input = JSON.parse(body);
      if (
        !input ||
        !["ortools-cp-sat", "exact-enumeration", "pennylane-qaoa"].includes(
          input.solver_id,
        ) ||
        input.options?.allow_paid === true ||
        input.options?.max_cost_usd != null ||
        typeof input.decision_id !== "string" ||
        !uuidPattern.test(input.decision_id)
      )
        return empty(422);
    } catch {
      return empty(422);
    }
  }
  const long =
    resource[0] === "compiler" && ["parse", "clarify"].includes(resource[1]);
  return forward(
    await backendRequest(
      "/api/v1/" + resource.join("/"),
      "POST",
      csrf,
      body,
      long ? 45000 : 20000,
      false,
      key,
    ),
  );
}
