import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { session } from "@/lib/session";
import { signInPath, type WorkspacePath } from "@/lib/auth";
import { Shell } from "./shell";

export async function ProtectedWorkspace({
  path,
  children,
}: {
  path: WorkspacePath;
  children: ReactNode;
}) {
  const result = await session();
  if (result.state === "anonymous") redirect(signInPath(path));
  if (result.state !== "authenticated")
    return (
      <main className="auth-wrap">
        <section className="panel pad">
          <h1>Session check unavailable</h1>
          <p className="my-4">
            {result.state === "limited"
              ? "Too many requests. Wait a minute before retrying."
              : "The authentication service could not be reached."}
          </p>
          <a className="text-primary underline" href={path}>
            Try again
          </a>
        </section>
      </main>
    );
  return <Shell account={result.account}>{children}</Shell>;
}
