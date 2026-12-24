import type { Metadata } from "next";
import { EcranPistes } from "@/components/clients/Pistes";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Pistes à étudier" };

export default async function PageDuClient({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Page large><EcranPistes key={id} id={id} /></Page>;
}
