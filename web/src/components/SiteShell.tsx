"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { getMe, logout, UserProfile } from "@/lib/api";
import { Badge, Button, ErrorState } from "./ui";

const destinations = [["/internships", "Internships"], ["/tracker", "Tracker"], ["/resumes", "Resumes"]];
export function SiteShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [open, setOpen] = useState(false);
  const [profile, setProfile] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const menu = useRef<HTMLButtonElement>(null);
  const account = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    let active = true;
    getMe().then(u => { if (active) setUser(u); }).catch(() => { if (active) setUser(null); });
    return () => { active = false; };
  }, [path]);
  async function signOut() {
    setPending(true);
    setError("");
    try { await logout(); setUser(null); setOpen(false); setProfile(false); router.push("/login"); }
    catch { setError("We couldn’t sign you out. Please try again."); }
    finally { setPending(false); }
  }
  function close() { setOpen(false); setProfile(false); }
  return <div className="site" onKeyDown={e => {
    if (e.key === "Escape") {
      if (profile) { setProfile(false); account.current?.focus(); }
      else if (open) { setOpen(false); menu.current?.focus(); }
    }
  }}>
    <a className="skip-link" href="#main-content">Skip to main content</a>
    <header className="site-header">
      <div className="nav-row">
        <Link href={user ? "/app" : "/"} className="wordmark" onClick={close}>Job<span>Copilot</span></Link>
        <Button ref={menu} className="menu-toggle" aria-expanded={open} aria-controls="primary-navigation" onClick={() => setOpen(!open)}>{open ? "Close" : "Menu"}</Button>
        <nav id="primary-navigation" aria-label="Primary" className={open ? "primary open" : "primary"}>
          {destinations.map(([href, label]) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined} onClick={close}>{label}</Link>)}
          {user ? <div className="profile">
            <Button ref={account} aria-expanded={profile} aria-controls="profile-links" onClick={() => setProfile(!profile)} aria-label="Your account" className="avatar">{user.name?.trim().slice(0, 1).toUpperCase() || "A"}</Button>
            {profile && <div id="profile-links" className="profile-links">
              <span className="account-email">{user.email}</span>
              <Link href="/settings" aria-current={path === "/settings" ? "page" : undefined} onClick={close}>Settings</Link>
              <Button disabled={pending} onClick={signOut}>{pending ? "Signing out…" : "Sign out"}</Button>
            </div>}
          </div> : <div className="auth-links"><Link href="/login" onClick={close}>Log in</Link><Link href="/signup" className="signup-link" onClick={close}>Sign up</Link></div>}
        </nav>
      </div>
    </header>
    {error && <div className="shell-error"><ErrorState message={error} onRetry={signOut} /></div>}
    <div className="page-content">{children}</div>
    <footer className="site-footer">
      <Link href={user ? "/app" : "/"} className="wordmark">Job<span>Copilot</span></Link>
      <p>Find your next step. Make it yours.</p>
      <Badge>Internships · You decide and apply</Badge>
      <Link href="/privacy">Privacy</Link>
    </footer>
  </div>;
}
