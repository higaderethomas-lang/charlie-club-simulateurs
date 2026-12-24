import type { Metadata } from "next";
import { EcranRendezVous } from "@/components/clients/RendezVous";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Mode rendez-vous" };

export default async function PageDuClient({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Page large><EcranRendezVous key={id} id={id} /></Page>;
}
