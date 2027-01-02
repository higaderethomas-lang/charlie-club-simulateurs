"use client";

import { Calculator, ListChecks, Settings, Users } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const ONGLETS = [
  { href: "/", nom: "Calculateurs", Icone: Calculator, racine: "/calculateurs" },
  { href: "/clients", nom: "Clients", Icone: Users, racine: "/clients" },
  { href: "/a-faire", nom: "À faire", Icone: ListChecks, racine: "/a-faire" },
  { href: "/reglages", nom: "Réglages", Icone: Settings, racine: "/reglages" },
];

/** Les onglets : une colonne à gauche, une barre en bas sur téléphone. */
export function Navigation() {
  const chemin = usePathname();
  return (
    <nav
      aria-label="Navigation"
      className="fixed inset-x-0 bottom-0 z-40 flex border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] md:inset-x-auto md:inset-y-0 md:left-0 md:w-[88px] md:flex-col md:items-center md:gap-1 md:border-r md:border-t-0 md:pt-[70px]"
    >
      {ONGLETS.map(({ href, nom, Icone, racine }) => {
        const actif = chemin === href || chemin.startsWith(racine);
        return (
          <Link
            key={href}
            href={href}
            aria-current={actif ? "page" : undefined}
            className={`flex h-14 flex-1 cursor-pointer flex-col items-center justify-center gap-1.5 -outline-offset-2 transition-colors duration-150 md:h-[60px] md:w-[78px] md:flex-none md:rounded-lg ${
              actif ? "text-accent-ink md:bg-accent-soft" : "text-muted hover:text-ink md:hover:bg-paper-2"
            }`}
          >
            <Icone aria-hidden size={20} strokeWidth={actif ? 2 : 1.7} />
            <span className={`text-meta leading-none ${actif ? "font-medium" : ""}`}>{nom}</span>
          </Link>
        );
      })}
    </nav>
  );
}
