import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/AppShell";
import { WorkspaceProvider } from "@/components/WorkspaceProvider";
import { CitationProvider } from "@/components/Citations";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Veridrift — Evidence-driven market research desk",
  description:
    "Evidence-driven research and calibrated forecasting on an anonymised, frozen market dataset. Paper simulation only; not investment advice.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} antialiased`}>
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
