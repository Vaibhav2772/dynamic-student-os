import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";

export const metadata: Metadata = {
  title: "Dynamic Student OS — Local-First Academic Core",
  description:
    "Local-first college operating system: smart elective timetable, dynamic wake-up engine, subject hub & vault, online ML habit engine, hostel IOU ledger, and hackathon radar.",
  manifest: "/manifest.json",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="font-sans">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
