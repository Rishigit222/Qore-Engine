import { authRequest } from "@/lib/session";
import type { NextRequest } from "next/server";

type Context = RouteContext<"/api/v1/auth/[action]">;
const privateHeaders = {
  "Cache-Control": "private, no-store",
  "X-Content-Type-Options": "nosniff",
};
function empty(status: number) {
  return new Response(null, { status, headers: privateHeaders });
}

async function forward(response: Response) {
  if (!response.ok)
    return empty(
      [401, 403, 422, 429].includes(response.status) ? response.status : 503,
    );
  const headers = new Headers(privateHeaders);
  for (const cookie of response.headers.getSetCookie()) {
    if (cookie.startsWith("__Host-qx_session="))
      headers.append("Set-Cookie", cookie);
  }
  if (response.status === 204)
    return new Response(null, { status: 204, headers });
  if (!response.headers.get("content-type")?.startsWith("application/json"))
    return empty(503);
  headers.set("Content-Type", "application/json");
  return new Response(response.body, { status: response.status, headers });
}

export async function GET(_req: NextRequest, ctx: Context) {
  if ((await ctx.params).action !== "me") return empty(404);
  return forward(await authRequest("me"));
}

export async function POST(req: NextRequest, ctx: Context) {
  const { action } = await ctx.params;
  if (action !== "login" && action !== "logout") return empty(404);
  const csrf = req.headers.get("X-QX-CSRF");
  const site = req.headers.get("Sec-Fetch-Site");
  const source = req.headers.get("Origin");
  if (
    !csrf ||
    (site && site !== "same-origin") ||
    (source && source !== req.nextUrl.protocol + "//" + req.headers.get("host"))
  )
    return empty(403);
  if (action === "logout") return forward(await authRequest("logout", csrf));
  if (
    csrf !== "login" ||
    req.headers.get("content-type")?.split(";")[0] !== "application/json"
  )
    return empty(403);
  if (Number(req.headers.get("content-length")) > 8192) return empty(413);
  const body = await req.text();
  if (body.length > 8192) return empty(413);
  return forward(await authRequest("login", csrf, body));
}
