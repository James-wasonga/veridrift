import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/AppShell";
import { WorkspaceProvider } from "@/components/WorkspaceProvider";
import { CitationProvider } from "@/components/Citations";
import { PREFS_SCRIPT } from "@/lib/prefs-script";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Veridrift — Markets move. Evidence leads.",
  description:
    "Evidence-driven research and calibrated forecasting on an anonymised, frozen market dataset. Paper simulation only; not investment advice.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning className={`${geistSans.variable} ${geistMono.variable} antialiased`}>
      <head>
        {/* Applies the saved theme (default dark) and sidebar state before first paint: no flash. */}
        <script dangerouslySetInnerHTML={{ __html: PREFS_SCRIPT }} />
      </head>
      <body>
        <WorkspaceProvider>
          <CitationProvider>
            <AppShell>{children}</AppShell>
          </CitationProvider>
        </WorkspaceProvider>
      </body>
    </html>
  );
}
