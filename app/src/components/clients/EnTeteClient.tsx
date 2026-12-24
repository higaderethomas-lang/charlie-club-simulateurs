"use client";

import { ArrowLeft, Presentation } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const ONGLETS = [
  { nom: "Fiche", suite: "" },
  { nom: "Pistes", suite: "/pistes" },
  { nom: "Calculs", suite: "/ensemble" },
  { nom: "Frise de vie", suite: "/frise" },
  { nom: "Préparation", suite: "/preparation" },
  { nom: "Dossier PDF", suite: "/dossier" },
];

/** Le haut de tous les écrans d'un client : son nom, les vues, et le mode rendez-vous. */
export function EnTeteClient({ id, nom, sousTitre }: { id: string; nom: string | null; sousTitre?: React.ReactNode }) {
  const chemin = usePathname();
  const base = `/clients/${id}`;
  return (
    <div className="mb-8">
      <Link href="/clients" className="tap-32 mb-4 inline-flex items-center gap-1.5 rounded-sm text-body text-muted hover:text-ink">
        <ArrowLeft aria-hidden size={15} />
        Clients
      </Link>
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div className="min-w-0">
          {nom === null ? <div className="h-8 w-64 max-w-full animate-pulse rounded-lg bg-paper-3" /> : <h1 className="break-words text-display text-ink">{nom}</h1>}
          {sousTitre && <div className="mt-1 text-body text-muted">{sousTitre}</div>}
        </div>
        {chemin !== `${base}/rendez-vous` && (
          <Link href={`${base}/rendez-vous`} className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-ink px-4 py-2 text-body font-medium text-paper transition-colors hover:bg-ink-strong">
            <Presentation aria-hidden size={16} />
            Mode rendez-vous
          </Link>
        )}
      </header>
      <nav aria-label="Vues du client" className="relative mt-6 overflow-x-auto border-b border-line [scrollbar-width:none]">
        <ul className="flex w-max gap-1">
          {ONGLETS.map(({ nom: onglet, suite }) => {
            const actif = chemin === base + suite;
            return (
              <li key={suite}>
                <Link
                  href={base + suite}
                  // Sur un téléphone, les onglets défilent : celui de la page reste visible.
                  ref={(lien) => { if (actif && lien) lien.closest("nav")!.scrollLeft = lien.offsetLeft - 24; }}
                  aria-current={actif ? "page" : undefined}
                  className={`-mb-px flex min-h-10 items-center border-b-2 px-3 text-body-lg -outline-offset-2 ${actif ? "border-accent font-medium text-ink" : "border-transparent text-muted hover:text-ink"}`}
                >
                  {onglet}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}
