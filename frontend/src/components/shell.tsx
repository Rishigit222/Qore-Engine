"use client";
import type { Account } from "@/lib/auth";
import { SessionActions, SessionWatcher } from "./session-actions";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Dialog } from "radix-ui";
import {
  Activity,
  Boxes,
  ChartNoAxesColumn,
  ChevronRight,
  Cpu,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Settings2,
  X,
  Database,
} from "lucide-react";
import { createContext, useContext, useState, type ReactNode } from "react";
import { Button } from "./ui/button";
import { ThemePicker } from "./theme-picker";

export function Brand() {
  return (
    <div className="brand">
      <svg
        width="32"
        height="32"
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeLinejoin="round"
        strokeLinecap="round"
        strokeWidth="2.5"
        aria-hidden="true"
      >
        <path d="M16 2L28 9V23L16 30L4 23V9Z M16 16L29 29" />
        <circle cx="16" cy="16" r="6" />
      </svg>
      Project QX
    </div>
  );
}
const groups = [
  {
    title: "Workspace",
    items: [
      ["Overview", LayoutDashboard, "/"],
      ["Problems", Boxes, "/problems"],
      ["Jobs", Activity, null],
    ],
  },
  {
    title: "Analysis",
    items: [
      ["Solvers", Cpu, null],
      ["Experiments", FlaskConical, null],
      ["Benchmarks", ChartNoAxesColumn, null],
    ],
  },
] as const;
function Navigation({
  account,
  close,
}: {
  account: Account;
  close?: () => void;
}) {
  const route = usePathname();
  return (
    <div className="navigation">
      <div className="flex items-center justify-between">
        <Brand />
        {close && (
          <Button variant="icon" aria-label="Close navigation" onClick={close}>
            <X />
          </Button>
        )}
      </div>
      <nav aria-label="Main">
        {groups.map((group) => (
          <div key={group.title} className="nav-group">
            <p className="caption">{group.title}</p>
            {group.items.map(([name, Icon, href]) =>
              href ? (
                <Link
                  prefetch={false}
                  key={name}
                  href={href}
                  aria-current={
                    route === href ||
                    (href === "/problems" && route.startsWith("/problems/"))
                      ? "page"
                      : undefined
                  }
                  onClick={close}
                >
                  <Icon />
                  {name}
                </Link>
              ) : (
                <span
                  key={name}
                  aria-disabled="true"
                  title="Unavailable in layout preview"
                >
                  <Icon />
                  {name}
                </span>
              ),
            )}
          </div>
        ))}
        <Link
          prefetch={false}
          href="/settings"
          onClick={close}
          aria-current={route === "/settings" ? "page" : undefined}
        >
          <Settings2 />
          Settings
        </Link>
      </nav>
      <SessionActions account={account} />
    </div>
  );
}
const AccountContext = createContext<Account | null>(null);
export function useAccount() {
  const account = useContext(AccountContext);
  if (!account) throw Error("Workspace account required");
  return account;
}
export function Shell({
  account,
  children,
}: {
  account: Account;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const route = usePathname();
  return (
    <AccountContext.Provider value={account}>
      <div className="shell">
        <SessionWatcher account={account} />
        <a className="skip" href="#main">
          Skip to content
        </a>
        <aside className="rail">
          <Navigation account={account} />
        </aside>
        <div className="workspace">
          <header className="topbar">
            <div className="bounds flex items-center justify-between gap-2">
              <Dialog.Root open={open} onOpenChange={setOpen}>
                <Dialog.Trigger asChild>
                  <Button
                    variant="icon"
                    className="hidden max-[1061px]:inline-flex"
                    aria-label="Open navigation"
                  >
                    <Menu />
                  </Button>
                </Dialog.Trigger>
                <Dialog.Portal>
                  <Dialog.Overlay className="scrim" />
                  <Dialog.Content
                    aria-describedby={undefined}
                    className="drawer"
                  >
                    <Dialog.Title className="sr-only">Navigation</Dialog.Title>
                    <Navigation
                      account={account}
                      close={() => setOpen(false)}
                    />
                  </Dialog.Content>
                </Dialog.Portal>
              </Dialog.Root>
              <div className="crumb flex items-center gap-3 max-[741px]:hidden">
                <span>Workspace</span>
                <ChevronRight size={16} />
                <strong>
                  {route === "/settings"
                    ? "Settings"
                    : route.startsWith("/problems")
                      ? "Problems"
                      : "Overview"}
                </strong>
              </div>
              <div className="flex items-center gap-4">
                {route === "/" && (
                  <span className="mock">
                    <Database size={16} />
                    Mock data
                  </span>
                )}
                <ThemePicker />
              </div>
            </div>
          </header>
          <main id="main" tabIndex={-1} className="bounds">
            {children}
          </main>
        </div>
      </div>
    </AccountContext.Provider>
  );
}
export function PageHeading({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="heading">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action}
    </div>
  );
}
