import type { Metadata } from "next";
import { EcranFrise } from "@/components/clients/Frise";
import { Page } from "@/components/ui/Page";

// Sans le nom du client : le titre reste dans l'historique du navigateur.
export const metadata: Metadata = { title: "Frise de vie" };

export default async function PageDuClient({ params, searchParams }: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ plan?: string }>;
}) {
  const { id } = await params;
  const plan = Number((await searchParams).plan);
  return <Page large><EcranFrise key={id} id={id} plan={[1, 2, 3].includes(plan) ? plan : null} /></Page>;
}
