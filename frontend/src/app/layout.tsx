import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";
import { Navbar } from "@/components/navbar";
import { Providers } from "@/components/providers";
import { Spinner } from "@/components/ui";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "QuickCompare - grocery price comparison & marketplace",
  description: "Compare Blinkit, Zepto and Instamart prices, and shop from local vendors.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <Providers>
          {/* Navbar reads the URL (usePathname), so it needs its own Suspense boundary. */}
          <Suspense fallback={<div className="h-14 border-b border-slate-200 bg-white" />}>
            <Navbar />
          </Suspense>
          <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
            <Suspense fallback={<Spinner />}>{children}</Suspense>
          </main>
          <footer className="border-t border-slate-200 py-4 text-center text-xs text-slate-400">
            Price data shown for demonstration; see README for data sources.
          </footer>
        </Providers>
      </body>
    </html>
  );
}
