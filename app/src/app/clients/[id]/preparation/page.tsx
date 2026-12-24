import type { Metadata } from "next";
import { EcranPreparation } from "@/components/clients/Preparation";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Préparation du rendez-vous" };

export default async function PageDuClient({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Page large><EcranPreparation key={id} id={id} /></Page>;
}
