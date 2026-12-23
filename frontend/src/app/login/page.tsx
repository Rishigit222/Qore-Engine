import { redirect } from "next/navigation";
import { session } from "@/lib/session";
import { destination } from "@/lib/auth";
import { LoginForm } from "./login-form";
import { Brand } from "@/components/shell";
import { ThemePicker } from "@/components/theme-picker";

export const metadata = { title: "Sign in" };
export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const next = destination((await searchParams).next);
  const result = await session();
  if (result.state === "authenticated") redirect(next);
  return (
    <main className="auth-wrap">
      <section className="panel auth-box">
        <header className="between">
          <Brand />
          <ThemePicker />
        </header>
        <h1>Sign in</h1>
        <p>Access your organization’s workspace.</p>
        <LoginForm next={next} />
      </section>
    </main>
  );
}
