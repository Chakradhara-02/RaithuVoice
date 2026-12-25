"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
import { ChartNoAxesCombined, House, Languages, Mic, Sprout, UserRound, Wallet } from "lucide-react";
import { FarmDataProvider, useFarmData } from "./farm-data";


const language = createContext({ locale: "te", t: (en: string, te: string) => te || en });
export const useLanguage = () => useContext(language);

function listen(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener("raithuvoice-storage", callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener("raithuvoice-storage", callback);
  };
}

export function useStored<T>(key: string, fallback: T): [T, (value: T) => void] {
  const raw = useSyncExternalStore(listen, () => localStorage.getItem(key), () => null);
  const value = useMemo(() => {
    if (raw === null) return fallback;
    try { return JSON.parse(raw) as T; }
    catch { return fallback; }
  }, [raw, fallback]);
  return [value, (next) => {
    localStorage.setItem(key, JSON.stringify(next));
    window.dispatchEvent(new Event("raithuvoice-storage"));
  }];
}

export const navigation = [
  { href: "/", en: "Dashboard", te: "డ్యాష్‌బోర్డ్", short: "Home", icon: House },
  { href: "/voice", en: "Voice assistant", te: "వాయిస్ సహాయకుడు", short: "Voice", icon: Mic },
  { href: "/expenses", en: "Farm expenses", te: "వ్యవసాయ ఖర్చులు", short: "Expenses", icon: Wallet },
  { href: "/profitability", en: "Crop profitability", te: "పంట లాభాలు", short: "Profit", icon: ChartNoAxesCombined },
  { href: "/profile", en: "Farm profile", te: "పొలం వివరాలు", short: "Profile", icon: UserRound },
] as const;

export function Workspace({ children }: { children: React.ReactNode }) {
  return <FarmDataProvider><WorkspaceShell>{children}</WorkspaceShell></FarmDataProvider>;
}

function WorkspaceShell({ children }: { children: React.ReactNode }) {
  const [locale, setLocale] = useStored("rv-language", "te");
  const { data } = useFarmData();
  const profile = data?.profile;
  const pathname = usePathname();
  const t = (en: string, te: string) => locale === "en" ? en : te;
  const current = navigation.find((item) => item.href === pathname);
  useEffect(() => { document.documentElement.lang = locale; }, [locale]);

  return <language.Provider value={{ locale, t }}>
    <div className="shell">
      <aside className="sidebar">
        <Link href="/" className="brand"><span className="brand-icon"><Sprout size={23} /></span><span>RaithuVoice<small>{t("FARM COPILOT", "వ్యవసాయ సహాయకుడు")}</small></span></Link>
        <nav aria-label={t("Main navigation", "ప్రధాన మెనూ")} className="nav-list">
          {navigation.map(({ href, en, te, icon: Icon }) =>
            <Link className="nav-link" key={href} href={href} aria-current={pathname === href ? "page" : undefined}><Icon size={19} /><span>{t(en, te)}</span></Link>)}
        </nav>
        <Link className="sidebar-profile" href="/profile"><span className="avatar"><UserRound size={18} /></span><span><strong>{profile?.name || t("My farm", "నా పొలం")}</strong><small>{profile?.district || t("Farm profile", "పొలం వివరాలు")}</small></span></Link>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <Link href="/" className="brand mobile-brand"><span className="brand-icon"><Sprout size={19} /></span>RaithuVoice</Link>
          <div className="breadcrumb">{t("My farm", "నా పొలం")} <span>/</span> <strong>{current ? t(current.en, current.te) : "RaithuVoice"}</strong></div>
          <div className="language-toggle" aria-label={t("Interface language", "యాప్ భాష")}><Languages size={16} aria-hidden="true" /><button type="button" lang="te" aria-pressed={locale === "te"} onClick={() => setLocale("te")}>తెలుగు</button><button type="button" lang="en" aria-pressed={locale === "en"} onClick={() => setLocale("en")}>EN</button></div>
        </header>
        <main id="main-content" className="content">{children}</main>
      </div>
      <nav className="mobile-nav" aria-label={t("Main navigation", "ప్రధాన మెనూ")}>
        {navigation.map(({ href, te, short, icon: Icon }) =>
          <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}><Icon size={20} /><span>{t(short, te)}</span></Link>)}
      </nav>
    </div>
  </language.Provider>;
}
