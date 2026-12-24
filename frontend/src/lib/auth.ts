import type { components } from "@/generated/api";

export type Identity = components["schemas"]["Identity"];
export type Account = Omit<Identity, "csrf_token">;
export type Login = components["schemas"]["Login"];

// Only existing internal workspace pages are valid return destinations.
export const uuidPattern =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export type WorkspacePath =
  | "/"
  | "/settings"
  | "/problems"
  | "/problems/new"
  | `/problems/${string}`
  | "/solvers"
  | "/experiments"
  | "/benchmarks"
  | "/jobs"
  | `/jobs/${string}`;
export function destination(value: unknown): WorkspacePath {
  if (
    value === "/settings" ||
    value === "/problems" ||
    value === "/problems/new" ||
    value === "/jobs" ||
    value === "/solvers" ||
    value === "/experiments" ||
    value === "/benchmarks"
  )
    return value;
  if (
    typeof value === "string" &&
    ((value.startsWith("/problems/") && uuidPattern.test(value.slice(10))) ||
      (value.startsWith("/jobs/") && uuidPattern.test(value.slice(6))))
  )
    return value as WorkspacePath;
  return "/";
}
export function signInPath(path: string) {
  return "/login?next=" + encodeURIComponent(destination(path));
}
export const authPath = "/api/v1/auth/";
