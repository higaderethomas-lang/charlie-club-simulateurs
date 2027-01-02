import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { FournisseurCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import { DepotEgare } from "@/components/chrome/DepotEgare";
import { Navigation } from "@/components/chrome/Navigation";
import { Topbar } from "@/components/chrome/Topbar";
import "./globals.css";

// La police est dans le dépôt : l'application s'affiche sans internet.
const inter = localFont({ src: "./polices/inter-latin.woff2", weight: "100 900", variable: "--police-inter" });

export const metadata: Metadata = {
  title: { default: "Calculateurs du Club", template: "%s | Calculateurs du Club" },
  description: "Calculateurs de gestion de patrimoine.",
};

export const viewport: Viewport = { viewportFit: "cover" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" className={inter.variable}>
      <body>
        <a href="#contenu" className="fixed left-4 top-2.5 z-50 -translate-y-20 rounded-lg bg-ink px-4 py-2 text-body font-medium text-paper focus:translate-y-0">
          Aller au contenu
        </a>
        <DepotEgare />
        <Topbar />
        <Navigation />
        <main id="contenu" tabIndex={-1} className="outline-none pb-14 pt-14 md:pb-0 md:pl-[88px]">
          <FournisseurCatalogue>{children}</FournisseurCatalogue>
        </main>
      </body>
    </html>
  );
}
