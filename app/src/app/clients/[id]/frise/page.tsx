import type { Metadata } from "next";
import { EcranFrise } from "@/components/clients/Frise";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Frise de vie" };

export default async function PageDuClient({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Page large><EcranFrise key={id} id={id} /></Page>;
}
