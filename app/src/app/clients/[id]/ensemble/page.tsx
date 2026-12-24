import type { Metadata } from "next";
import { VueEnsemble } from "@/components/clients/VueEnsemble";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Calculs du client" };

export default async function PageEnsemble({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Page large><VueEnsemble key={id} id={id} /></Page>;
}
