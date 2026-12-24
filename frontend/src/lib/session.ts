import { cookies } from "next/headers";
import { cache } from "react";
import type { Account, Identity } from "./auth";
import { authPath } from "./auth";

const cookieName = "__Host-qx_session";
function origin() {
  const url = new URL(process.env.QX_API_ORIGIN ?? "http://127.0.0.1:8000");
  if (
    url.href !== url.origin + "/" ||
    !(
      url.protocol === "https:" ||
      (url.protocol === "http:" &&
        ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))
    )
  )
    throw Error("Invalid QX_API_ORIGIN");
  return url.origin;
}

// Never forward browser-controlled hosts, arbitrary headers or unrelated cookies.
export async function backendRequest(
  path: string,
  method: "GET" | "POST",
  csrf?: string,
  body?: string,
  timeout = 8000,
  anonymous = false,
  idempotencyKey?: string,
) {
  const headers = new Headers();
  if (!anonymous) {
    const value = (await cookies()).get(cookieName)?.value;
    if (!value || !/^[0-9a-f]{32}\.[A-Za-z0-9_-]{43}$/.test(value))
      return new Response(null, { status: 401 });
    headers.set("cookie", cookieName + "=" + value);
  }
  if (idempotencyKey) headers.set("Idempotency-Key", idempotencyKey);
  if (csrf) headers.set("X-QX-CSRF", csrf);
  if (body !== undefined) headers.set("Content-Type", "application/json");
  try {
    return await fetch(origin() + path, {
      method,
      headers,
      body,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(timeout),
    });
  } catch {
    return new Response(null, { status: 503 });
  }
}

export function authRequest(
  action: "login" | "logout" | "me",
  csrf?: string,
  body?: string,
) {
  return backendRequest(
    authPath + action,
    action === "me" ? "GET" : "POST",
    csrf,
    body,
    8000,
    action === "login",
  );
}

type Session =
  | { state: "authenticated"; account: Account }
  | { state: "anonymous" | "unavailable" | "limited" };
export const session = cache(async (): Promise<Session> => {
  const response = await authRequest("me");
  if (response.status === 401) return { state: "anonymous" };
  if (response.status === 429) return { state: "limited" };
  if (response.ok) {
    try {
      const { username, user_id, tenant_id, role, expires_at } =
        (await response.json()) as Identity;
      if (
        username &&
        user_id &&
        tenant_id &&
        ["viewer", "operator", "admin"].includes(role) &&
        Date.parse(expires_at) > Date.now()
      )
        return {
          state: "authenticated",
          account: { username, user_id, tenant_id, role, expires_at },
        };
    } catch {
      // Fail closed if the backend returns an unreadable session.
    }
  }
  return { state: "unavailable" };
});
