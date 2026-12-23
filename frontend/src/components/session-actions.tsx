"use client";
import { LogOut } from "lucide-react";
import { useEffect, useState } from "react";
import { authPath, signInPath, type Account, type Identity } from "@/lib/auth";
import { Button } from "./ui/button";

let leavingAfterLogout = false;
function leave() {
  window.location.replace(signInPath(window.location.pathname));
}
async function current() {
  const res = await fetch(authPath + "me", {
    cache: "no-store",
    signal: AbortSignal.timeout(10000),
  });
  if (res.status === 401) return null;
  if (!res.ok) throw Error("Session check failed");
  return (await res.json()) as Identity;
}
function sameAccount(a: Account, b: Account) {
  return (
    a.user_id === b.user_id &&
    a.tenant_id === b.tenant_id &&
    a.expires_at === b.expires_at &&
    a.role === b.role
  );
}
export function SessionWatcher({ account }: { account: Account }) {
  useEffect(() => {
    let disposed = false;
    async function check() {
      try {
        const identity = await current();
        if (disposed || leavingAfterLogout) return;
        if (!identity) leave();
        else if (!sameAccount(account, identity)) window.location.reload();
      } catch {
        if (!disposed && !leavingAfterLogout) window.location.reload();
      }
    }
    function visible() {
      if (!document.hidden) void check();
    }
    function restored(event: PageTransitionEvent) {
      if (event.persisted) {
        leavingAfterLogout = false;
        void check();
      }
    }
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("pageshow", restored);
    const channel =
      typeof BroadcastChannel === "function"
        ? new BroadcastChannel("qx-session")
        : null;
    if (channel) channel.onmessage = check;
    const timeout = setTimeout(
      () => void check(),
      Math.max(1000, Date.parse(account.expires_at) - Date.now() + 1000),
    );
    return () => {
      disposed = true;
      clearTimeout(timeout);
      channel?.close();
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("pageshow", restored);
    };
  }, [account]);
  return null;
}
export function notifySessionChange() {
  if (typeof BroadcastChannel === "function") {
    const channel = new BroadcastChannel("qx-session");
    channel.postMessage("change");
    channel.close();
  }
}
export function SessionActions({ account }: { account: Account }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function logout() {
    setBusy(true);
    setError(false);
    try {
      const identity = await current();
      if (!identity) {
        leave();
        return;
      }
      if (!sameAccount(account, identity)) {
        window.location.reload();
        return;
      }
      const res = await fetch(authPath + "logout", {
        method: "POST",
        headers: { "X-QX-CSRF": identity.csrf_token },
        signal: AbortSignal.timeout(10000),
      });
      if (!res.ok && res.status !== 401) throw Error("Logout failed");
      leavingAfterLogout = true;
      notifySessionChange();
      window.location.replace("/login");
    } catch {
      setError(true);
      setBusy(false);
    }
  }
  return (
    <div className="account-actions">
      <div className="profile">
        <div className="avatar" aria-hidden="true">
          {account.username.slice(0, 2).toUpperCase()}
        </div>
        <div className="min-w-0">
          <strong className="block truncate" title={account.username}>
            {account.username}
          </strong>
          <p className="capitalize">{account.role}</p>
        </div>
      </div>
      <Button
        variant="ghost"
        className="w-full mt-3 justify-start"
        disabled={busy}
        onClick={logout}
      >
        <LogOut size={16} />
        {busy ? "Signing out…" : "Sign out"}
      </Button>
      {error && (
        <p role="alert" className="auth-error">
          Sign-out could not be confirmed. Try again.
        </p>
      )}
    </div>
  );
}
