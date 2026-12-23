"use client";
import { ArrowRight, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { authPath, destination, type Login } from "@/lib/auth";
import { notifySessionChange } from "@/components/session-actions";

const fields = [
  ["tenant_id", "Tenant ID", "off"],
  ["username", "Username", "username"],
  ["password", "Password", "current-password"],
] as const;
type Errors = Partial<Record<keyof Login, string>>;
function validate(body: Login) {
  const errors: Errors = {};
  if (
    !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(
      body.tenant_id,
    )
  )
    errors.tenant_id = "Enter the full tenant UUID from your administrator.";
  if (!/^[a-zA-Z0-9_.@-]{1,128}$/.test(body.username))
    errors.username = "Use 1–128 letters, numbers or . _ @ -";
  if ([...body.password].length < 15 || [...body.password].length > 256)
    errors.password = "Enter your password of 15–256 characters.";
  return errors;
}
function failure(status: number) {
  switch (status) {
    case 401:
      return "Check your tenant ID, username and password.";
    case 403:
      return "Sign-in was blocked. Reload this page and try again.";
    case 422:
      return "Check the format of your sign-in details.";
    case 429:
      return "Too many attempts. Wait a minute and try again.";
    default:
      return "The sign-in service is unavailable. Try again shortly.";
  }
}
export function LoginForm({ next }: { next: string }) {
  const [errors, setErrors] = useState<Errors>({});
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [shown, setShown] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const body: Login = {
      tenant_id: String(data.get("tenant_id")).trim(),
      username: String(data.get("username")).trim(),
      password: String(data.get("password")),
    };
    const invalid = validate(body);
    setErrors(invalid);
    setMessage("");
    const first = Object.keys(invalid)[0];
    if (first) {
      document.getElementById(first)?.focus();
      return;
    }
    setBusy(true);
    try {
      const res = await fetch(authPath + "login", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-QX-CSRF": "login" },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(10000),
      });
      if (res.ok) {
        const me = await fetch(authPath + "me", {
          cache: "no-store",
          signal: AbortSignal.timeout(10000),
        });
        if (me.ok) {
          notifySessionChange();
          window.location.replace(destination(next));
          return;
        }
        setMessage(
          me.status === 401
            ? "The browser did not retain the session. Use HTTPS or localhost and enable cookies."
            : failure(me.status),
        );
      } else setMessage(failure(res.status));
    } catch {
      setMessage(failure(503));
    }
    setBusy(false);
  }
  return (
    <form onSubmit={submit} method="post" noValidate aria-busy={busy}>
      {fields.map(([name, label, autocomplete]) => {
        const password = name === "password";
        return (
          <div key={name} className="field">
            <label htmlFor={name}>{label}</label>
            <div className="relative">
              <input
                id={name}
                name={name}
                required
                autoComplete={autocomplete}
                autoCapitalize="none"
                spellCheck={false}
                readOnly={busy}
                type={password && !shown ? "password" : "text"}
                aria-invalid={!!errors[name]}
                aria-describedby={errors[name] ? name + "-error" : undefined}
                onChange={() => {
                  setErrors({ ...errors, [name]: undefined });
                  setMessage("");
                }}
              />
              {password && (
                <Button
                  type="button"
                  variant="icon"
                  className="absolute right-1 top-1"
                  aria-label={shown ? "Hide password" : "Show password"}
                  onClick={() => setShown(!shown)}
                >
                  {shown ? <EyeOff size={20} /> : <Eye size={20} />}
                </Button>
              )}
            </div>
            {errors[name] && (
              <p role="alert" className="auth-error" id={name + "-error"}>
                {errors[name]}
              </p>
            )}
          </div>
        );
      })}
      {message && (
        <p className="auth-error mt-3" role="alert">
          {message}
        </p>
      )}
      <Button className="w-full mt-6 min-h-12" disabled={busy} type="submit">
        {busy ? "Signing in…" : "Sign in"}
        <ArrowRight size={16} />
      </Button>
      <p className="flex items-center gap-2 mt-6">
        <LockKeyhole size={16} />
        Access is managed by your administrator.
      </p>
    </form>
  );
}
