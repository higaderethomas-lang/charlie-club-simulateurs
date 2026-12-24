"use client";

import { Calculator, Settings, Users } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const ONGLETS = [
  { href: "/", nom: "Calculateurs", Icone: Calculator, racine: "/calculateurs" },
  { href: "/clients", nom: "Clients", Icone: Users, racine: "/clients" },
  { href: "/reglages", nom: "Réglages", Icone: Settings, racine: "/reglages" },
];

/** Les trois onglets : une colonne d'icônes à gauche, une barre en bas sur téléphone. */
export function Navigation() {
  const chemin = usePathname();
  return (
    <nav
      aria-label="Navigation"
      className="fixed inset-x-0 bottom-0 z-40 flex border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] md:inset-x-auto md:inset-y-0 md:left-0 md:w-[60px] md:flex-col md:items-center md:gap-1 md:border-r md:border-t-0 md:pt-[70px]"
    >
      {ONGLETS.map(({ href, nom, Icone, racine }) => {
        const actif = chemin === href || chemin.startsWith(racine);
        return (
          <Link
            key={href}
            href={href}
            aria-current={actif ? "page" : undefined}
            className={`group relative flex h-14 flex-1 flex-col items-center justify-center gap-1 transition-colors md:size-11 md:flex-none md:rounded-lg ${
              actif ? "text-accent md:bg-accent md:text-paper" : "text-muted md:hover:bg-accent-soft md:hover:text-accent-ink"
            }`}
          >
            <Icone aria-hidden size={19} strokeWidth={actif ? 2 : 1.7} />
            <span className="text-label leading-none md:pointer-events-none md:absolute md:left-[52px] md:top-1/2 md:-translate-y-1/2 md:whitespace-nowrap md:rounded-md md:bg-ink md:px-2 md:py-1.5 md:font-medium md:text-paper md:opacity-0 md:transition-opacity md:group-hover:opacity-100 md:group-focus-visible:opacity-100">
              {nom}
            </span>
          </Link>
        );
      })}
    </nav>
  );
}
