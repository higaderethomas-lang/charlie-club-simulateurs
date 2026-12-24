import type { Metadata } from "next";
import { EcranDossier } from "@/components/clients/Dossier";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Dossier PDF" };

export default async function PageDuClient({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Page large><EcranDossier key={id} id={id} /></Page>;
}
