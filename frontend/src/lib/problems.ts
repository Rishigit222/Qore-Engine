import type { components } from "@/generated/api";
import { authPath, signInPath, type Account, type Identity } from "./auth";

type Schemas = components["schemas"];
export type Draft = Schemas["ProblemCreate"] | Schemas["CloudCreate"];
export type Stored = Schemas["QXProblem"] | Schemas["CloudProblem"];
export type CompileResult = Schemas["Result"];
export type ParseRequest = Schemas["RequestText"];
export type Clarification = Schemas["Clarification"];
export type Receipt = Schemas["Receipt"];
export type Features = Schemas["Features"];
export type Decision = Schemas["Decision"];

export function withoutId(doc: Stored): Draft {
  const { problem_id: id, ...draft } = doc;
  void id;
  return draft;
}

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(
      (
        {
          401: "Session expired. Sign in again.",
          403: "Your account cannot perform this action.",
          404: "Problem not found or unavailable to your account.",
          409: "The reviewed problem differs or has not been confirmed. Reopen and review it.",
          413: "The document exceeds the 2 MiB limit.",
          422: "The backend rejected the input. Check required fields, bounds, variable names and constraint references.",
          429: "Too many requests. Wait before trying again.",
          502: "The model did not return a valid structured draft.",
          503: "The backend or configured model is unavailable. Try again.",
        } as Record<number, string>
      )[status] ?? "The request could not be completed.",
    );
  }
}
// JS cannot faithfully review integers outside its safe range. Refuse those rather than rounding them.
export function parseJson(text: string): unknown {
  return JSON.parse(text, (_key, value: unknown) => {
    if (
      typeof value === "number" &&
      (!Number.isFinite(value) ||
        (Number.isInteger(value) && !Number.isSafeInteger(value)))
    )
      throw Error("A number exceeds this browser's safe numerical range.");
    return value;
  });
}
async function responseJson<T>(res: Response): Promise<T> {
  if (res.status === 401)
    window.location.replace(signInPath(window.location.pathname));
  if (!res.ok) throw new ApiError(res.status);
  return parseJson(await res.text()) as T;
}

export async function write<T>(
  account: Account,
  path: string,
  body: unknown,
  idempotencyKey?: string,
): Promise<T> {
  // The token is kept in this call only. Reject a session switched by another tab.
  const me = await responseJson<Identity>(
    await fetch(authPath + "me", {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    }),
  );
  if (
    me.user_id !== account.user_id ||
    me.tenant_id !== account.tenant_id ||
    me.expires_at !== account.expires_at ||
    me.role !== account.role
  ) {
    window.location.reload();
    throw new ApiError(401);
  }
  const res = await fetch("/api/v1/" + path, {
    method: "POST",
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      "X-QX-CSRF": me.csrf_token,
      ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}),
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(55000),
  });
  return responseJson<T>(res);
}
export async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  return responseJson<T>(
    await fetch("/api/v1/" + path, {
      cache: "no-store",
      signal: signal
        ? AbortSignal.any([signal, AbortSignal.timeout(10000)])
        : AbortSignal.timeout(10000),
    }),
  );
}
export const problemsApi = {
  list: (offset: number, signal?: AbortSignal) =>
    read<Stored[]>(`problems?limit=20&offset=${offset}`, signal),
  get: (id: string, signal?: AbortSignal) =>
    read<Stored>("problems/" + id, signal),
  parse: (a: Account, body: ParseRequest) =>
    write<CompileResult>(a, "compiler/parse", body),
  clarify: (a: Account, body: Clarification) =>
    write<CompileResult>(a, "compiler/clarify", body),
  validate: (a: Account, body: unknown) =>
    write<Draft>(a, "compiler/validate", body),
  create: (a: Account, body: Draft) => write<Stored>(a, "problems", body),
  confirm: (a: Account, doc: Stored) =>
    write<Receipt>(a, "compiler/confirm", {
      problem_id: doc.problem_id,
      reviewed_problem: withoutId(doc),
      confirmed: true,
    } satisfies Schemas["Review"]),
  features: (a: Account, id: string) =>
    write<Features>(a, "problems/" + id + "/features", null),
  decide: (a: Account, id: string) =>
    write<Decision>(a, "router/decide", {
      problem_id: id,
    } satisfies Schemas["RouteRequest"]),
};
export function problemKey(a: Account) {
  return ["problems", a.tenant_id, a.user_id, a.expires_at] as const;
}
export function errorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "The request failed. Try again.";
}
