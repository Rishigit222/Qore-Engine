import type { components } from "@/generated/api";

export type Identity = components["schemas"]["Identity"];
export type Account = Omit<Identity, "csrf_token">;
export type Login = components["schemas"]["Login"];

// Only existing internal workspace pages are valid return destinations.
export function destination(value: unknown): "/" | "/settings" {
  return value === "/settings" ? value : "/";
}
export function signInPath(path: string) {
  return "/login?next=" + encodeURIComponent(destination(path));
}
export const authPath = "/api/v1/auth/";
