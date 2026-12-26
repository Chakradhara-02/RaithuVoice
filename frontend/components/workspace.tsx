"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
import { Boxes, ChartNoAxesCombined, FileText, House, Languages, Menu, Mic, ReceiptIndianRupee, Sprout, UserRound, Wallet } from "lucide-react";
import { FarmDataProvider, useFarmData } from "./farm-data";


const language = createContext<{ locale: string; setLocale: (locale: "te" | "en") => void; t: (en: string, te: string) => string }>({
  locale: "te", setLocale: () => {}, t: (en, te) => te || en,
});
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
  { href: "/expenses", en: "Expense notebook", te: "ఖర్చుల పుస్తకం", short: "Expenses", icon: Wallet },
  { href: "/income", en: "Income & sales", te: "ఆదాయం, అమ్మకాలు", short: "Income", icon: ReceiptIndianRupee },
  { href: "/profitability", en: "Profit & loss", te: "లాభనష్టాలు", short: "Profit", icon: ChartNoAxesCombined },
  { href: "/crop-assessment", en: "Crop symptom assessment", te: "పంట లక్షణాలు", short: "Symptoms", icon: Sprout },
  { href: "/farms", en: "Farms & crops", te: "పొలాలు, పంటలు", short: "Farm", icon: Sprout },
  { href: "/inventory", en: "Inventory", te: "నిల్వలు", short: "Stock", icon: Boxes },
  { href: "/reports", en: "Reports", te: "నివేదికలు", short: "Reports", icon: FileText },
  { href: "/budget", en: "Budgets", te: "బడ్జెట్లు", short: "Budget", icon: ChartNoAxesCombined },
  { href: "/receipts", en: "Scan receipts", te: "రసీదులు స్కాన్", short: "Receipts", icon: ReceiptIndianRupee },
  { href: "/profile", en: "Profile & settings", te: "వివరాలు, సెట్టింగ్‌లు", short: "Profile", icon: UserRound },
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

  return <language.Provider value={{ locale, setLocale, t }}>
    <div className="shell">
      <a className="skip-link" href="#main-content">{t("Skip to content", "విషయానికి వెళ్లండి")}</a>
      <aside className="sidebar">
        <Link href="/" className="brand"><span className="brand-icon"><Sprout size={23} /></span><span>RaithuVoice<small>{t("FARM COPILOT", "వ్యవసాయ సహాయకుడు")}</small></span></Link>
        <nav aria-label={t("Main navigation", "ప్రధాన మెనూ")} className="nav-list">
          {navigation.map(({ href, en, te, icon: Icon }, index) =>
            <div key={href}>{[0,2,6].includes(index) && <div className="nav-group">{index === 0 ? t("Workspace", "కార్యస్థలం") : index === 2 ? t("Farm management", "పొలం నిర్వహణ") : t("Tools & settings", "సాధనాలు, సెట్టింగ్‌లు")}</div>}
            <Link className="nav-link" href={href} aria-current={pathname === href ? "page" : undefined}><Icon size={18} /><span>{t(en, te)}</span></Link></div>)}
        </nav>
        <Link className="sidebar-profile" href="/profile"><span className="avatar"><UserRound size={18} /></span><span><strong>{profile?.name || t("My farm", "నా పొలం")}</strong><small>{profile?.district || t("Farm profile", "పొలం వివరాలు")}</small></span></Link>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <Link href="/" className="brand mobile-brand"><span className="brand-icon"><Sprout size={19} /></span>RaithuVoice</Link>
          <div className="breadcrumb">{t("My farm", "నా పొలం")} <span>/</span> <strong>{current ? t(current.en, current.te) : "RaithuVoice"}</strong></div>
          <div className="language-toggle" aria-label={t("Interface language", "యాప్ భాష")}><Languages size={16} aria-hidden="true" /><button type="button" lang="te" aria-pressed={locale === "te"} onClick={() => setLocale("te")}>తెలుగు</button><button type="button" lang="en" aria-pressed={locale === "en"} onClick={() => setLocale("en")}>EN</button></div>
        </header>
        <main id="main-content" tabIndex={-1} className="content">{children}</main>
      </div>
      <nav className="mobile-nav" aria-label={t("Main navigation", "ప్రధాన మెనూ")}>
        {navigation.slice(0, 4).map(({ href, te, short, icon: Icon }) =>
          <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}><Icon size={20} /><span>{t(short, te)}</span></Link>)}
        <details className="mobile-more" key={pathname}>
          <summary><Menu size={20} /><span>{t("More", "మరిన్ని")}</span></summary>
          <div>{navigation.slice(4).map(({ href, en, te, icon: Icon }) =>
            <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}><Icon size={18} />{t(en, te)}</Link>)}</div>
        </details>
      </nav>
    </div>
  </language.Provider>;
}
