"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ThemeToggle } from "./ThemeToggle";
import { clearSessionToken, loadSessionToken } from "@/lib/auth";
import { apiFetch } from "@/lib/api";

const links = [
  { href: "/intake", label: "Assess" },
  { href: "/persona-selection", label: "Synthetic demos" },
  { href: "/what-if", label: "What-if" },
  { href: "/methodology", label: "Methodology" }
];

export function AppHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const [hasSession, setHasSession] = useState(false);

  // Read after mount, because the server cannot see the browser's session.
  useEffect(() => {
    setHasSession(Boolean(loadSessionToken()));
  }, [pathname]);

  const signOut = async () => {
    const token = loadSessionToken();
    try {
      await apiFetch("/auth/logout", {
        method: "POST",
        timeoutMs: 4000,
        headers: token ? { Authorization: `Bearer ${token}` } : undefined
      });
    } catch {
      // The browser session is cleared even if an expired API session cannot be reached.
    }
    clearSessionToken();
    setHasSession(false);
    router.push("/");
    router.refresh();
  };

  return (
    <header className="app-header">
      <div className="app-header-inner">
        <Link href="/" className="headline shrink-0 text-xl font-extrabold text-indigo-200">Cred-ible</Link>
        <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
          {links.map((link) => {
            const active = pathname === link.href || pathname.startsWith(`${link.href}/`);
            return <Link key={link.href} href={link.href} className={`rounded-xl px-3 py-2 text-sm transition-colors ${active ? "bg-indigo-500/15 text-indigo-200" : "text-slate-400 hover:bg-white/5 hover:text-slate-100"}`}>{link.label}</Link>;
          })}
        </nav>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          {hasSession ? <button type="button" onClick={signOut} className="btn-ghost px-3 py-2 text-xs">Sign out</button> : <Link href="/login" className="btn-ghost px-3 py-2 text-xs">Partner login</Link>}
        </div>
      </div>
      <nav aria-label="Mobile primary" className="flex gap-1 overflow-x-auto px-5 pb-3 md:hidden">
        {links.map((link) => <Link key={link.href} href={link.href} className={`shrink-0 rounded-lg px-2.5 py-1.5 text-xs ${pathname === link.href ? "bg-indigo-500/15 text-indigo-200" : "text-slate-400"}`}>{link.label}</Link>)}
      </nav>
    </header>
  );
}
