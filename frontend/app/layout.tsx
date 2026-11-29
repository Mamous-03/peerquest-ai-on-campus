import type { Metadata, Viewport } from "next";
import { JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import { AppShell } from "@/components/AppShell";
import { PeerQuestProvider } from "@/lib/peerquest";
import "./globals.css";

const sans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-sans",
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "600"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PeerQuest · Escape the Glitch Vault",
  description:
    "Audit buggy code, prove failures with real Python tests, defend loop rules against Alex, and outrun the Glitch Hound.",
};

export const viewport: Viewport = {
  themeColor: "#0b0914",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body>
        <PeerQuestProvider>
          <AppShell>{children}</AppShell>
        </PeerQuestProvider>
      </body>
    </html>
  );
}
