import Link from "next/link";
import { ListeCalculateurs } from "@/components/catalogue/ListeCalculateurs";
import { ChoixClient } from "@/components/clients/ChoixClient";
import { Page } from "@/components/ui/Page";

export default function Accueil() {
  return (
    <Page>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <h1 className="text-display text-ink">Calculateurs</h1>
        <div className="w-full sm:w-80"><ChoixClient avecEnsemble /></div>
      </div>
      <ListeCalculateurs />
      <p className="mt-12 text-body text-muted">
        Les calculateurs sont comparés aux exemples chiffrés de l&apos;administration.{" "}
        <Link href="/verifications" className="tap-32 font-medium text-accent hover:text-accent-ink">Voir les vérifications</Link>
      </p>
    </Page>
  );
}
