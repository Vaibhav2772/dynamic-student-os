"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen,
  BrainCircuit,
  CalendarClock,
  Compass,
  GraduationCap,
  LayoutDashboard,
  Menu,
  Moon,
  ReceiptIndianRupee,
  Settings,
  Sun,
  X,
} from "lucide-react";
import { FocusTimerBar } from "@/components/timer/FocusTimerBar";
import { QuickLogIOUDrawer } from "@/components/ledger/QuickLogIOUDrawer";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/timetable", label: "Timetable & Routine", icon: CalendarClock },
  { href: "/subjects", label: "Subject Hub & Vault", icon: BookOpen },
  { href: "/calendar", label: "Exams & Calendar", icon: GraduationCap },
  { href: "/ml-insights", label: "ML Insights", icon: BrainCircuit },
  { href: "/ledger", label: "Hostel Ledger", icon: ReceiptIndianRupee },
  { href: "/hackathons", label: "Hackathon Radar", icon: Compass },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [darkMode, setDarkMode] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem("student_os_theme");
    const isDark = saved === "dark";
    setDarkMode(isDark);
    document.documentElement.classList.toggle("dark", isDark);

    // Production-only service worker registration guard (never cache Next.js dev HMR)
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        // SW populated in Phase 5 PWA build
      });
    }
  }, []);

  const toggleTheme = () => {
    const next = !darkMode;
    setDarkMode(next);
    localStorage.setItem("student_os_theme", next ? "dark" : "light");
    document.documentElement.classList.toggle("dark", next);
  };

  return (
    <div className="min-h-screen flex bg-canvas text-ink transition-colors duration-150">
      {/* Desktop Left Editorial Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 border-r border-line bg-paper">
        <div className="px-6 py-6 border-b border-line">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-[11px] font-mono uppercase tracking-[0.2em] text-accent font-semibold">
                Local-First Edition
              </p>
              <h1 className="font-serif text-xl font-bold tracking-tight mt-0.5">
                Student OS
              </h1>
            </div>
            <button
              onClick={toggleTheme}
              title="Toggle editorial dark mode"
              className="p-2 rounded-md border border-line bg-canvas hover:bg-subtle text-ink transition"
            >
              {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        <nav className="flex-1 px-3 py-5 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 px-3.5 py-2.5 rounded-md text-sm font-medium transition ${
                  active
                    ? "bg-accent text-white shadow-sm"
                    : "text-muted hover:text-ink hover:bg-subtle"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-4 border-t border-line text-xs text-muted">
          <div className="flex items-center justify-between font-mono">
            <span>SQLite WAL</span>
            <span className="inline-flex items-center gap-1.5 text-sage-text">
              <span className="w-2 h-2 rounded-full bg-current" />
              Local Vault
            </span>
          </div>
        </div>
      </aside>

      {/* Mobile Header & Drawer */}
      <div className="flex-1 flex flex-col lg:pl-64 min-w-0">
        <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 border-b border-line bg-paper">
          <button
            onClick={() => setMobileOpen(true)}
            className="p-2 rounded-md border border-line bg-canvas"
            aria-label="Open navigation"
          >
            <Menu className="w-5 h-5" />
          </button>
          <span className="font-serif text-lg font-bold">Dynamic Student OS</span>
          <button
            onClick={toggleTheme}
            className="p-2 rounded-md border border-line bg-canvas"
            aria-label="Toggle theme"
          >
            {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
        </header>

        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div
              className="fixed inset-0 bg-black/50"
              onClick={() => setMobileOpen(false)}
            />
            <div className="relative w-72 max-w-full bg-paper border-r border-line flex flex-col z-10">
              <div className="flex items-center justify-between px-5 py-4 border-b border-line">
                <span className="font-serif text-lg font-bold">Student OS</span>
                <button
                  onClick={() => setMobileOpen(false)}
                  className="p-1.5 rounded-md border border-line"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <nav className="flex-1 px-3 py-4 space-y-1">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  const active =
                    item.href === "/"
                      ? pathname === "/"
                      : pathname === item.href || pathname.startsWith(`${item.href}/`);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center gap-3 px-3.5 py-2.5 rounded-md text-sm font-medium ${
                        active
                          ? "bg-accent text-white"
                          : "text-muted hover:text-ink hover:bg-subtle"
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </nav>
            </div>
          </div>
        )}

        {/* Global Passive Focus / Pomodoro Timer Bar */}
        <FocusTimerBar />

        <main className="flex-1 px-4 sm:px-8 py-6 sm:py-8 max-w-7xl w-full mx-auto">
          {children}
        </main>

        {/* Global Floating + Quick Log IOU Drawer */}
        <QuickLogIOUDrawer />
      </div>
    </div>
  );
}
