import type { Metadata } from "next";
import { EcranClient } from "@/components/clients/Fiche";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Fiche client" };

export default async function PageDuClient({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Page large><EcranClient key={id} id={id} /></Page>;
}
